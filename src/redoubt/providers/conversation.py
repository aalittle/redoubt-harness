"""What must be true of a conversation before any model's template can render it."""

import json
from collections.abc import Sequence
from typing import Any, cast

from redoubt.messages import AssistantMessage, Message, SystemMessage, ToolCall, ToolMessage


class TranslationError(ValueError):
    """The harness built a conversation the template cannot represent. A harness bug."""


def check_conversation(messages: Sequence[Message]) -> None:
    """A system message comes first or not at all, and each tool call gets exactly one result."""
    seen: set[str] = set()
    waiting: set[str] = set()
    for index, message in enumerate(messages):
        if isinstance(message, ToolMessage):
            if message.tool_call_id not in waiting:
                raise TranslationError(f"unexpected tool result: {message.tool_call_id}")
            waiting.remove(message.tool_call_id)
            continue
        if waiting:
            raise TranslationError(f"no result for tool calls: {sorted(waiting)}")
        if isinstance(message, SystemMessage) and index != 0:
            # A first system message outranks everything. A later one would be a turn of its own.
            raise TranslationError("a system message is only allowed first")
        if isinstance(message, AssistantMessage):
            for call in message.tool_calls or []:
                if call.id in seen:
                    # Templates match results to calls by id; a repeat would misattribute.
                    raise TranslationError(f"duplicate tool call id: {call.id}")
                seen.add(call.id)
                waiting.add(call.id)
    if waiting:
        raise TranslationError(f"no result for tool calls: {sorted(waiting)}")


def arguments_of(call: ToolCall) -> dict[str, Any]:
    """A call's arguments as an object. A template given the JSON string would encode it twice."""
    try:
        arguments = json.loads(call.function.arguments)
    except json.JSONDecodeError as exc:
        raise TranslationError(f"tool call {call.id}: arguments are not JSON") from exc
    if not isinstance(arguments, dict):
        raise TranslationError(f"tool call {call.id}: arguments are not an object")
    return cast(dict[str, Any], arguments)
