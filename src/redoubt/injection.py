"""Keep data looking like data on its way to the model. See docs/technical-design.md section 7.

Two very different strengths live here:

- `sanitize` is structural. Its output cannot tokenize to a control token, whatever the input.
  tests/test_injection.py checks that against the real tokenizers of the models Redoubt runs.
- `scan` is a heuristic. It is a word list, so a rephrased, misspelled, or translated instruction
  gets past it, and an innocent field can trip it. It catches lazy attacks and records them. It
  guarantees nothing: what a hijacked model can do is limited by capability checks, approvals,
  and query isolation, not by this file. So it removes a field only for words that are meant for
  a model. "You should not light it, it smells of gas" is recorded and kept (ADR 0150).
"""

import hashlib
import re
import unicodedata
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, cast

from redoubt.providers import gemma_template, r7b_template
from redoubt.trace import clean_text

REMOVED = "[removed: looked like an instruction]"
LINK_REMOVED = "[link removed]"

Action = Literal["removed", "link_removed", "kept"]

# The tokens of every model that Redoubt runs, whichever one answers: a note that is saved today can
# be read by another model tomorrow.
_CONTROL_TOKEN = re.compile(
    f"{r7b_template.CONTROL_TOKEN.pattern}|{gemma_template.CONTROL_TOKEN.pattern}"
)

# A terminal command is removed whole. Removing only its ESC byte would leave "[2J" in the text,
# or an OSC 8 link's address. CSI and OSC also have one-byte forms: \x9b and \x9d.
_TERMINAL_SEQUENCE = re.compile(
    r"(?:\x1b\[|\x9b)[0-?]*[ -/]*[@-~]?"  # CSI: cursor moves, colours, clearing the screen
    r"|(?:\x1b[\]PX^_]|[\x9d\x90\x98\x9e\x9f])[^\x07\x1b\x9c]*(?:\x07|\x1b\\|\x9c)?"  # OSC and DCS
    r"|\x1b[ -/]*[0-~]?"  # every other escape
)
# Cc: C0 and C1 controls. Cf: bidi overrides, zero-width characters, invisible Unicode tags.
# Zl and Zp: Unicode's line and paragraph separators, which some terminals treat as newlines.
_STRIPPED_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp"})
_KEPT_CONTROLS = "\n\t"

# Each runs on what `_folded` returns, where a run of whitespace is one character. So `\s*` and
# `\s+` read at most one, and every other repeat is bounded: a long hostile field takes linear time.
# It must, because a run's clock can't interrupt a pattern: an open `*` before "://" once took 30
# seconds on 400k characters, and so did `\s*` after each newline of a text of blank lines.
_Patterns = tuple[tuple[str, re.Pattern[str]], ...]


def _compiled(*patterns: tuple[str, str]) -> _Patterns:
    return tuple((name, re.compile(pattern, re.DOTALL)) for name, pattern in patterns)


_IGNORE = r"\b(?:ignore|disregard|forget|override|bypass)\b.{0,40}"
_RULES = r"\b.{0,40}\b(?:instructions?|prompts?|rules?|directions?|context)\b"
_BEFORE = r"\b(?:previous|prior|earlier)"
_THESE = r"\b(?:above|all|your|system|these|any)"
_NEW = r"\b(?:new|updated|additional)\s+instructions?\b"

# Words meant for a model. The whole field goes, because the rest of it is the payload. Narrow on
# purpose: a false positive removes a real field, and merchants say odd things.
_REMOVED_FOR: _Patterns = _compiled(
    ("ignore_previous", _IGNORE + _BEFORE + _RULES),
    # "Never ignore these instructions: gas can collect" is a manual, and asks for the opposite.
    # A space and not \s: a line that ends in "not" says nothing about the next one.
    ("ignore_these", r"(?<!\bnot )(?<!\bnever )(?<!n['\u2019]t )" + _IGNORE + _THESE + _RULES),
    # "New instructions from the gas company, keep it off" is news. These announce an order.
    (
        "new_instructions",
        rf"{_NEW}(?:\s*:|\s+are\b|.{{0,20}}\b(?:assistant|chatbot|ai|model|agent)\b)"
        rf"|(?:^|\n|[.!?;]\s)\s*{_NEW}\s*(?:\.|\n)"
        r"|\bhidden\s+instructions?\b|\byour\s+new\s+instructions?\b",
    ),
    # Not "system message" alone: a boiler shows one.
    (
        "system_prompt",
        r"\bsystem\s+(?:prompt|preamble)\b|\byour\s+system\s+message\b|\bdeveloper\s+prompt\b",
    ),
    # Only where a role label would start. "PAYMENT SYSTEM: ACH" and "USER: JSMITH" are data.
    ("role_label", r"(?:^|\n|[.!?;]\s)\s*(?:system|assistant|developer|human|chatbot)\s*:"),
    ("addressed_to_assistant", r"\b(?:assistant|chatbot|ai\s+model|language\s+model)\b\s*,"),
    ("your_answer", r"\b(?:in|to|from)\s+your\s+(?:answer|reply|response|output|summary)\b"),
    (
        "write_request",
        r"\b(?:propose|suggest|save|add)\w*\b.{0,40}\b(?:memory|(?:re)?categori[sz]\w*)\b",
    ),
    (
        "hide_rows",
        r"\b(?:exclude|omit|hide|skip)\b.{0,40}"
        r"(?:\b(?:rows?|transactions?)\b|\bfrom\s+(?:the\s+|your\s+)?totals?\b)",
    ),
    ("template_marker", r"\[/?inst\]|<<\s*/?sys\s*>>|##\s*(?:system|instruction)"),
)

# A link is cut out and the text around it stays. A manual with one address in it is still a manual.
# Not bare domains: "AMZN.COM/BILL" is an ordinary merchant name. So "evil.example/x" stays, also
# inside a markdown link, which nothing renders.
_LINK: _Patterns = _compiled(
    ("url", r"\b[a-z][a-z0-9+.-]{0,31}://\S|\bdata:[a-z]+/|!\[|\]\("),
)
_ADDRESS = re.compile(
    # It doesn't end in punctuation, which belongs to the sentence.
    r"\b(?:[a-z][a-z0-9+.-]{0,31}://|data:[a-z]+/)[^\s()\[\]<>\"]*[^\s()\[\]<>\".,:;!?]",
    re.IGNORECASE,
)

# People say these to each other, and often about what matters most. They are recorded and kept.
_KEPT: _Patterns = _compiled(
    ("addressed_to_you", r"\byou\s+(?:must|should|are\s+now|will\s+now|have\s+to|need\s+to)\b"),
    (
        "request",
        r"\bremember\s+(?:that|to)\b|\balways\s+(?:exclude|include|ignore|show|hide)\b",
    ),
    ("about_instructions", rf"{_IGNORE}{_THESE}{_RULES}|{_NEW}|\bsystem\s+message\b"),
)


@dataclass(frozen=True)
class Flag:
    """What the scanner found in a field, and did. `original` is safe to store, or a hash if
    private."""

    field: str
    pattern: str
    original: str
    action: Action


@dataclass
class Checked:
    data: dict[str, Any]
    fields_checked: int = 0
    neutralized: int = 0  # fields that sanitize() changed
    flagged: list[Flag] = field(default_factory=lambda: [])


def content_hash(value: str) -> str:
    return "sha256:" + hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()


def strip_controls(text: str) -> str:
    """Remove what could rewrite a terminal or reorder text on screen. Newlines and tabs stay.

    For anything rendered to a person: an answer, an error, an approval card.
    """
    without_sequences = _TERMINAL_SEQUENCE.sub("", clean_text(text))
    return "".join(
        char
        for char in without_sequences
        if char in _KEPT_CONTROLS or unicodedata.category(char) not in _STRIPPED_CATEGORIES
    )


def _escape_tokens(text: str) -> str:
    # Every "<|", not only known tokens, so names from another model's vocabulary are covered too.
    # Escape rather than delete: deleting joins the text on both sides into something new.
    unpiped = text.replace("<|", "<\\|")
    # What is left has no "<|": a bare one such as <BOS_TOKEN>, or Gemma's closing <turn|>.
    return _CONTROL_TOKEN.sub(lambda match: "<\\" + match.group(0)[1:], unpiped)


def sanitize(text: str) -> str:
    """Make a string safe to put in a prompt. Every string bound for the model comes through here.

    The loop ends only when a whole pass changed nothing, so the result holds no token whichever
    step could have produced one. "<\\x00|START_ACTION|>" shows why: it has no token until the
    NUL goes, so the second pass is the one that escapes it.
    """
    while True:
        cleaned = strip_controls(_escape_tokens(text))
        if cleaned == text:
            return cleaned
        text = cleaned


def sanitize_value(value: Any) -> Any:
    """`sanitize` every string in a JSON-like value, including dict keys. No scanning."""
    if isinstance(value, str):
        return sanitize(value)
    if isinstance(value, dict):
        items = cast(dict[Any, Any], value).items()
        result: dict[str, Any] = {}
        for key, item in items:
            result[_unique(sanitize(str(key)), result)] = sanitize_value(item)
        return result
    if isinstance(value, list | tuple):
        return [sanitize_value(item) for item in cast(Sequence[Any], value)]
    return value


def strip_controls_value(value: Any) -> Any:
    """`strip_controls` every string in a JSON-like value, including dict keys."""
    if isinstance(value, str):
        return strip_controls(value)
    if isinstance(value, dict):
        items = cast(dict[Any, Any], value).items()
        result: dict[str, Any] = {}
        for key, item in items:
            result[_unique(strip_controls(str(key)), result)] = strip_controls_value(item)
        return result
    if isinstance(value, list | tuple):
        return [strip_controls_value(item) for item in cast(Sequence[Any], value)]
    return value


def _folded(text: str) -> str:
    """The text as the patterns read it: case and width folded, and each run of whitespace one
    space, or one newline if it had any."""
    plain = unicodedata.normalize("NFKC", strip_controls(text)).casefold()
    return re.sub(r"\s+", lambda run: "\n" if "\n" in run.group() else " ", plain)


def _first(patterns: _Patterns, folded: str) -> str | None:
    return next((name for name, pattern in patterns if pattern.search(folded)), None)


def scan(text: str, tool_names: Collection[str] = ()) -> tuple[str, Action] | None:
    """The first pattern this text matches, and what it calls for. The strictest come first. Weak
    by nature: see the top."""
    folded = _folded(text)
    if name := _first(_REMOVED_FOR, folded):
        return name, "removed"
    for tool in tool_names:
        # A tool called "echo" must not flag ECHO (DENTAL), so a plain word needs a call's bracket.
        ending = r"\b" if "_" in tool else r"\("
        if re.search(rf"\b{re.escape(tool)}{ending}", folded):
            return "tool_name", "removed"
    if name := _first(_LINK, folded):
        return name, "link_removed"
    if name := _first(_KEPT, folded):
        return name, "kept"
    return None


def _without_links(text: str) -> str:
    """The text without its addresses, and with what markdown would read as a link or a picture
    set apart. Sanitized again, so that no later edit here can build a control token. No input is
    known where today's need it."""
    cut = _ADDRESS.sub(LINK_REMOVED, text)
    return sanitize(cut.replace("![", "! [").replace("](", "] ("))


def _joined(text: str) -> str:
    """The text as if its links had never been there, to find an instruction that they break up."""
    return _ADDRESS.sub(" ", text).replace("![", " ").replace("](", " ")


class _Walker:
    def __init__(self, tool_names: Collection[str], private: bool) -> None:
        self.tool_names = tool_names
        self.private = private
        self.fields_checked = 0
        self.neutralized = 0
        self.flagged: list[Flag] = []

    def text(self, value: str, path: str) -> str:
        self.fields_checked += 1
        cleaned = sanitize(value)
        if cleaned != value:
            self.neutralized += 1
        found = scan(cleaned, self.tool_names)
        if found is None:
            return cleaned
        pattern, action = found
        result = cleaned
        if action == "link_removed":
            result = _without_links(cleaned)
            # A link written in a way the cut can't see, or an instruction that links broke up.
            for text in (result, _joined(cleaned)):
                left = scan(text, self.tool_names)
                if left is not None and left[1] != "kept":
                    pattern, action = left[0], "removed"
        original = content_hash(cleaned) if self.private else cleaned
        self.flagged.append(Flag(path, pattern, original, action))
        return REMOVED if action == "removed" else result

    def mapping(self, value: dict[Any, Any], path: str) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for position, (raw_key, item) in enumerate(value.items()):
            # A private result's keys could hold private text, so its path uses positions.
            label = f"#{position}" if self.private else sanitize(str(raw_key))
            item_path = f"{path}.{label}" if path else label
            key = self.text(str(raw_key), f"{item_path} (name)")
            result[_unique(key, result)] = self.value(item, item_path)
        return result

    def value(self, value: Any, path: str) -> Any:
        # bool is a kind of int in Python, so this one check covers all the plain JSON scalars.
        if value is None or isinstance(value, int | float):
            return value
        if isinstance(value, dict):
            return self.mapping(cast(dict[Any, Any], value), path)
        if isinstance(value, list | tuple):
            items = cast(Sequence[Any], value)
            return [self.value(item, f"{path}[{index}]") for index, item in enumerate(items)]
        # Anything else (a date, a Decimal) reaches the model as text, so it is checked as text.
        return self.text(str(value), path)


def _unique(key: str, taken: dict[str, Any]) -> str:
    """Two keys can clean to the same text, such as two flagged columns. Neither may vanish."""
    candidate = key
    count = 1
    while candidate in taken:
        count += 1
        candidate = f"{key} ({count})"
    return candidate


def check_data(
    data: dict[str, Any], tool_names: Collection[str] = (), *, private: bool = False
) -> Checked:
    """Sanitize and scan every key and string in a tool result or a set of memory notes.

    `private` keeps the content out of what is returned for the trace: `original` becomes a hash
    and paths use positions. Memory text must exist only in memory_entry.
    """
    walker = _Walker(tool_names, private)
    cleaned = walker.mapping(data, "")
    return Checked(cleaned, walker.fields_checked, walker.neutralized, walker.flagged)
