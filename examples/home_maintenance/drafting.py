"""A job that repeats, drafted by code from words: the model's advice, or what a person typed.

A draft fills in a form, and nothing more. The person can change all of it, and the job is in the
log only once an owner approves it. Words such as "every fall" say how often. What is at risk is a
guess from a few words, and so is the part of the house. So the form says that it is a draft.
"""

import re
from collections.abc import Sequence
from dataclasses import replace

from home_maintenance.log import JOB, job_fields
from home_maintenance.often import gaps, in_words, often, seasons
from redoubt.app.screens import Adding

ADDS = "add:"  # what opens the draft of a job that a person typed
LONGEST = 80  # letters in a job's name
# What is at risk, by the words. The first that is found counts, and with none it is damage.
RISKS = (
    ("danger", r"fire|gas|monoxide|smoke|alarm|shock|electric|wiring|gfci|radon|chimney|dryer"),
    ("damage", r"water|leak|rot|rust|roof|gutter|foundation|pipe|sump|drain|mou?ld|freez|pest"),
    ("cost", r"efficien|bill|filter|coil|fridge|refrigerat|insulat|draft"),
    ("comfort", r"squeak|hinge|noise|smell|paint|lawn"),
)
_VERBS = (
    r"(?:add|check|inspect|test|clean|clear|flush|service|replace|change|oil|lubricate|drain|seal"
    r"|sweep|look at|look for|have|get|trim|vacuum|wash|empty|examine|review|schedule)"
)
# Words that say that something is done to the house. "Pipes freeze every winter" has none.
_DONE = re.compile(
    r"\b(?:check|inspect|test|clean|clear|flush|servic|replac|chang|oil|lubricat|drain|seal|reseal"
    r"|sweep|swept|look|trim|vacuum|wash|empty|empti|examin|review|tun(?:e|ing)|caulk|paint|bleed"
    r"|tighten|mow|prun|treat|pump|prim|rins|descal|sharpen|insulat|cover|run|open|turn|walk)"
    r"(?:s|es|ed|e|ing|ion|ions|ings|-?ups?)?\b",
    re.IGNORECASE,
)
# Something else that can be added, or a question.
_OTHER = re.compile(
    r"\?|^(?:(?:an?|the|my|our) )?(?:\w+ )?(?:note|repair|reminder|cost|total|bill)s?\b|^together\b"
    r"|^up\b",
    re.IGNORECASE,
)
_MY_LIST = re.compile(
    r"(?:^| )(?:on)?to (?:my|the|our) (?:list|log)\b:?|(?:,? please)$", re.IGNORECASE
)
_WORK = r"(?:check|inspection|cleaning|service|servicing|test|testing|flush|sweep|replacement)"
_AFTER = re.compile(
    rf"\b(?:{_VERBS}|the|your|all) (?:the |your |all |each |a |an )?", re.IGNORECASE
)
# A part of the house ends before one of these.
_ENDS = re.compile(
    r"[^\w\s'-]|\b(?:\w+ed|\w+ing|and|or|for|to|by|from|with|in|on|at|of|near|around|under|over|above|behind|along|is|are|if|that|which"
    r"|because|so|as|before|after|when|while|every|each|once|twice|regularly|yearly|annually"
    r"|monthly|weekly|quarterly|daily|semi|swept|done|it|them)\b",
    re.IGNORECASE,
)


def _thing(text: str, items: Sequence[str]) -> str:
    """The part of the house, or nothing. One that the log has comes first."""
    said = text.lower()
    for item in sorted(items, key=len, reverse=True):
        if re.search(rf"\b{re.escape(item.lower().removesuffix('s'))}s?\b", said):
            return item
    if short := re.fullmatch(rf"(?:an? |the )?([\w' -]+?) {_WORK}", text.strip(), re.IGNORECASE):
        return _first_up(short[1])
    for found in _AFTER.finditer(text):
        words = _ENDS.split(text[found.end() :], maxsplit=1)[0].split()
        if 0 < len(words) <= 3 and not re.fullmatch(_VERBS, words[0], re.IGNORECASE):
            return _first_up(" ".join(words))
    return ""


def _first_up(text: str) -> str:
    text = text.strip()
    return text[:1].upper() + text[1:]


def draft(text: str, items: Sequence[str], *, repeats: bool = False) -> Adding | None:
    """The form, filled in. None: nothing in the words says that this is work that repeats, and
    `repeats` doesn't either. Words that say two things about how often leave that field empty."""
    if not repeats and not (gaps(text) and _DONE.search(text)):
        return None
    days, rest = often(text) or (None, text)
    said = " ".join(rest.split())
    said = re.split(r"(?<=[a-z)])[.;]\s|, (?:which|because|so|as|and)\b", said, maxsplit=1)[0]
    said = re.sub(r"^(an?|the) ", "", said, flags=re.IGNORECASE)
    said = re.sub(r"\s*\([JFR]\d+\)", "", said)
    name = _first_up(re.sub(r"\s+([,.])", r"\1", said).strip(" ,.;:-"))
    name = re.sub(r" at least$", "", name)
    if days is not None and (when := seasons(text)):
        name += f" in {when}"  # the interval alone would lose it
    if len(name) > LONGEST:
        name = name[:LONGEST].rsplit(" ", 1)[0].strip(" ,.;:-")
    risk = next((risk for risk, words in RISKS if re.search(words, text, re.IGNORECASE)), "damage")
    filled = {
        "item": _thing(name, items),
        "name": name,
        "every": "" if days is None else in_words(days),
        "risk": risk,
    }
    return Adding(
        "Add to my list",
        JOB,
        [replace(one, default=filled.get(one.name, one.default)) for one in job_fields()],
        "Add the job",
        "Code drafted this from the words above, and it can be wrong. Check how often, and what is"
        " at risk. It waits in Review until you approve it.",
    )


def said_of(drafted: Adding | None) -> str:
    """What the trace keeps of a draft, to tell later whose guess a wrong one was."""
    if drafted is None:
        return "no draft"
    filled = {one.name: one.default for one in drafted.fields}
    return f"drafted, not saved: {filled['every'] or 'how often is not said'}, {filled['risk']}"


def asked_to_add(text: str) -> str | None:
    """What a person wants on the list, such as "a yearly chimney check". None: it is no such ask,
    or it doesn't say how often, which can be anything else that begins with "add"."""
    said = " ".join(text.split()).strip(" .!")
    if (found := re.fullmatch(r"(?:please )?add (.+)", said, re.IGNORECASE)) is None:
        return None
    asked = _MY_LIST.sub("", _MY_LIST.sub("", found[1])).strip(" :,")
    if _OTHER.search(asked) or not gaps(asked) or not _DONE.search(asked):
        return None
    return asked
