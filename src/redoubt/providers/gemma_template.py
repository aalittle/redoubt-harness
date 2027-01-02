"""Translate between Chat v2 messages and Gemma 4's chat template and output format.

Plain Python, as r7b_template.py is: no MLX import, so this runs and is tested on any platform.

Gemma's own form of a tool call is not JSON. Keys are bare and strings stand between <|"|> marks:

    <|tool_call>call:lookup{limit:3,q:<|"|>beans<|"|>}<tool_call|>
"""

import json
import re
from collections.abc import Sequence
from typing import Any, cast

from redoubt.messages import (
    MAX_DEPTH,
    AssistantMessage,
    FunctionCall,
    Message,
    TextContent,
    ToolCall,
    ToolMessage,
    ToolSpec,
)
from redoubt.providers.base import ModelOutputError
from redoubt.providers.conversation import TranslationError, arguments_of, check_conversation
from redoubt.providers.r7b_template import TemplateInput

QUOTE = '<|"|>'
THOUGHT = ("<|channel>", "<channel|>")
CALL = ("<|tool_call>", "<tool_call|>")
CALL_OPENS = f"{CALL[0]}call:"  # how a reply that is a call starts
# Generation stops at these. mlx-lm leaves them out of the text, and another version may not.
_ENDS = ("<turn|>", "<|tool_response>", "<eos>")

# Every added token in Gemma 4's vocabulary, by shape. They open with "<|", close with "|>", do
# both, or are one of five bare words. tests/test_gemma_template.py checks this against the real
# tokenizer.
CONTROL_TOKEN = re.compile(r"(<\|[a-z_]+\|?>|<[a-z_]+\|>|<\|\"\|>|<(?:pad|eos|bos|unk|mask)>)")
# Gemma's template leaves an argument with one of these names out of a tool's description, without a
# word. So Gemma is shown the name with a mark after it, and one mark is taken off its calls. A name
# that has the mark already gets one more, so no two names become the same.
_LEFT_OUT = frozenset({"description", "type", "properties", "required", "nullable"})
_MARK = "_"
_VALUES = frozenset({"default", "const", "enum", "examples"})  # in a schema, but not a part of it
_CALL_NAME = re.compile(r"call:([\w.-]+)(?=\{)")
_KEY = re.compile(r"[\w-]+")
_SPACE = re.compile(r"\s*")


def _refuse_constant(name: str) -> None:
    raise ValueError(f"{name} is not JSON")


_SCALARS = json.JSONDecoder(parse_constant=_refuse_constant)  # NaN and Infinity, that is


def gemma_input(messages: Sequence[Message], tools: Sequence[ToolSpec] = ()) -> TemplateInput:
    """Convert a Chat v2 conversation into what Gemma's template can render correctly."""
    check_conversation(messages)
    written: list[dict[str, Any]] = []
    for message in messages:
        if message.role == "user" and written and written[-1]["role"] == "tool":
            # The template closes the model's turn only when the model has said something after a
            # tool's result. After a reply that could not be read, it has not.
            written.append({"role": "assistant", "content": ""})
        written.append(_message(message))
    return TemplateInput(messages=written, tools=[_tool(tool) for tool in tools])


def _tool(tool: ToolSpec) -> dict[str, Any]:
    dumped = tool.model_dump()
    dumped["function"]["parameters"] = _schema(dumped["function"]["parameters"])
    return dumped


def _schema(schema: Any) -> Any:
    """The same schema with the names of the arguments as Gemma is shown them, at any depth."""
    if isinstance(schema, list):
        return [_schema(one) for one in cast(list[Any], schema)]
    if not isinstance(schema, dict):
        return schema
    written: dict[str, Any] = {}
    for key, value in cast(dict[str, Any], schema).items():
        if key == "properties":
            written[key] = {_shown(name): _schema(inner) for name, inner in value.items()}
        elif key == "required":
            written[key] = [_shown(name) for name in value]
        else:
            written[key] = value if key in _VALUES else _schema(value)
    return written


def _shown(name: str) -> str:
    return name + _MARK if name.rstrip(_MARK) in _LEFT_OUT else name


def _real(name: str) -> str:
    marked = name.endswith(_MARK) and name.rstrip(_MARK) in _LEFT_OUT
    return name.removesuffix(_MARK) if marked else name


def _really(value: Any) -> Any:
    """What Gemma wrote, with the real names."""
    if isinstance(value, list):
        return [_really(one) for one in cast(list[Any], value)]
    if not isinstance(value, dict):
        return value
    found = cast(dict[str, Any], value)
    named = {_real(name): _really(inner) for name, inner in found.items()}
    if len(named) != len(found):
        raise ValueError("an argument is given twice")
    return named


def _written(value: Any) -> str:
    """A value in a past call, as Gemma would have written it.

    Gemma's template can do this too, but the one that comes with the model writes None for null.
    """
    if isinstance(value, str):
        return QUOTE + value + QUOTE
    if isinstance(value, dict):
        return "{" + _fields(cast(dict[str, Any], value)) + "}"
    if isinstance(value, list):
        return "[" + ",".join(_written(inner) for inner in cast(list[Any], value)) + "]"
    return json.dumps(value)  # a number, true, false or null


def _fields(arguments: dict[str, Any]) -> str:
    """Arguments in the order that the template would put them: by name, and A next to a."""
    shown = sorted(((_shown(k), v) for k, v in arguments.items()), key=lambda one: one[0].lower())
    return ",".join(f"{name}:{_written(value)}" for name, value in shown)


def _message(message: Message) -> dict[str, Any]:
    if isinstance(message, ToolMessage):
        data = [item.document.data for item in message.content]
        return {
            "role": "tool",
            "tool_call_id": message.tool_call_id,
            "content": json.dumps(data[0] if len(data) == 1 else data, ensure_ascii=False),
        }
    if not isinstance(message, AssistantMessage):
        return {"role": message.role, "content": message.content}
    if message.tool_calls:
        calls = [
            {"id": c.id, "function": {"name": c.function.name, "arguments": _arguments(c)}}
            for c in message.tool_calls
        ]
        # What the model said before its call is left out. The template would put it after the
        # tool's result and end the turn there, so the model would never be asked to go on.
        return {"role": "assistant", "content": "", "tool_calls": calls}
    if not message.content:
        raise TranslationError("assistant message has neither text nor tool calls")
    return {"role": "assistant", "content": "".join(part.text for part in message.content)}


def _arguments(call: ToolCall) -> str:
    """As text, which the template puts between the brackets of the call as it is."""
    return _fields(arguments_of(call))


def parse_gemma_output(raw: str, call_id_prefix: str) -> AssistantMessage:
    """Parse Gemma's reply into a Chat v2 assistant message, or raise ModelOutputError.

    Strict on purpose, as for Command R7B. A reply is an optional thought, then text, then tool
    calls, and nothing else. A control token anywhere else, also inside a string, is refused
    rather than half understood. `call_id_prefix` must be unique per model call.
    """
    text = raw.strip()
    for end in _ENDS:
        text = text.removesuffix(end).rstrip()

    # split with a capture group alternates: text, token, text, token, ..., text. The quote marks
    # belong to a call's arguments, so they are put back into the text around them.
    bodies, tokens = [""], list[str]()
    for index, piece in enumerate(CONTROL_TOKEN.split(text)):
        if index % 2 == 1 and piece != QUOTE:
            tokens.append(piece)
            bodies.append("")
        else:
            bodies[-1] += piece

    if tokens[:1] == [THOUGHT[1]]:
        # Thinking is off, and still Gemma can close a thought that it never opened. What stands
        # before that mark is the thought.
        tokens, bodies = tokens[1:], bodies[1:]
    elif tokens[:1] == [THOUGHT[0]]:
        if len(tokens) == 1:
            raise ModelOutputError("truncated", "the reply stopped while thinking", raw)
        if tokens[1] != THOUGHT[1] or bodies[0].strip():
            raise ModelOutputError("bad_structure", "a thought in the wrong place", raw)
        tokens, bodies = tokens[2:], bodies[2:]  # what it thought is dropped

    said = bodies[0].strip()
    if QUOTE in said:
        raise ModelOutputError("bad_structure", "a control token in the answer", raw)
    if not tokens:
        if not said:
            raise ModelOutputError("empty_response", "the reply has no answer", raw)
        return AssistantMessage(content=[TextContent(text=said)])

    pairs = len(tokens) // 2
    if tokens == [*(CALL * pairs), CALL[0]]:
        raise ModelOutputError("truncated", "the reply stopped inside a tool call", raw)
    if tokens != [*(CALL * pairs)]:
        raise ModelOutputError("bad_structure", f"unexpected control tokens: {tokens}", raw)
    if any(between.strip() for between in bodies[2::2]):
        raise ModelOutputError("bad_structure", "text after a tool call", raw)
    calls = [
        _call(body.strip(), f"{call_id_prefix}_{index}", raw)
        for index, body in enumerate(bodies[1::2])
    ]
    return AssistantMessage(tool_plan=said or None, tool_calls=calls)


def _call(body: str, call_id: str, raw: str) -> ToolCall:
    named = _CALL_NAME.match(body)
    if named is None:
        raise ModelOutputError("bad_action_shape", "a tool call without a name", raw)
    try:
        arguments, end = _object(body, named.end(), 1)
        if end != len(body):
            raise ValueError(f"something after the arguments, at {end}")
        named_well = _really(arguments)
    except ValueError as exc:  # json's own error is one too
        raise ModelOutputError("bad_action_json", str(exc), raw) from exc
    written = json.dumps(named_well, ensure_ascii=False)
    # JSON escapes can hide a token from the check on the raw text, so look again after decoding.
    if _holds_token(arguments):
        raise ModelOutputError("bad_structure", "a control token inside a tool call", raw)
    return ToolCall(id=call_id, function=FunctionCall(name=named[1], arguments=written))


def _holds_token(value: Any) -> bool:
    if isinstance(value, str):
        return CONTROL_TOKEN.search(value) is not None
    if isinstance(value, dict):
        # A key is one plain word, so it can't hold one.
        return any(_holds_token(inner) for inner in value.values())  # pyright: ignore[reportUnknownVariableType]
    return isinstance(value, list) and any(_holds_token(item) for item in value)  # pyright: ignore[reportUnknownVariableType]


# Each reader below takes the text and where to start, and gives a value and where it ended.


def _skip(text: str, at: int) -> int:
    space = _SPACE.match(text, at)
    return at if space is None else space.end()


def _value(text: str, at: int, depth: int) -> tuple[Any, int]:
    if depth > MAX_DEPTH:
        raise ValueError("nested too deep")
    at = _skip(text, at)
    if text.startswith(QUOTE, at):
        return _quoted(text, at)
    if text.startswith("{", at):
        return _object(text, at, depth)
    if text.startswith("[", at):
        return _list(text, at, depth)
    return _SCALARS.raw_decode(text, at)  # a number, true, false, null or a JSON string


def _quoted(text: str, at: int) -> tuple[str, int]:
    start = at + len(QUOTE)
    end = text.find(QUOTE, start)
    if end < 0:
        raise ValueError("a string that does not end")
    return text[start:end], end + len(QUOTE)


def _key(text: str, at: int) -> tuple[str, int]:
    at = _skip(text, at)
    if text.startswith((QUOTE, '"'), at):
        read = _quoted if text.startswith(QUOTE, at) else _SCALARS.raw_decode
        key, end = read(text, at)
        # The template writes a name bare, so one with a bracket in it would read as two.
        if _KEY.fullmatch(key) is None:
            raise ValueError("a name for an argument that is not one word")
        return key, end
    bare = _KEY.match(text, at)
    if bare is None:
        raise ValueError(f"no name for an argument, at {at}")
    return bare[0], bare.end()


def _object(text: str, at: int, depth: int) -> tuple[dict[str, Any], int]:
    found: dict[str, Any] = {}
    at = _skip(text, at + 1)
    if text.startswith("}", at):
        return found, at + 1
    while True:
        key, at = _key(text, at)
        at = _skip(text, at)
        if not text.startswith(":", at):
            raise ValueError(f"no value for {key}")
        if key in found:
            raise ValueError(f"{key} is given twice")
        found[key], at = _value(text, at + 1, depth + 1)
        at, ended = _after(text, at, "}")
        if ended:
            return found, at


def _list(text: str, at: int, depth: int) -> tuple[list[Any], int]:
    found: list[Any] = []
    at = _skip(text, at + 1)
    if text.startswith("]", at):
        return found, at + 1
    while True:
        item, at = _value(text, at, depth + 1)
        found.append(item)
        at, ended = _after(text, at, "]")
        if ended:
            return found, at


def _after(text: str, at: int, closing: str) -> tuple[int, bool]:
    """Past the comma or the closing bracket, and whether it was the bracket."""
    at = _skip(text, at)
    if text.startswith((",", closing), at):
        return at + 1, text[at] == closing
    raise ValueError(f"expected a comma or {closing}, at {at}")
