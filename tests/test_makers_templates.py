"""What each model is shown, next to what its maker's own template would show it.

A mistake here gives no error: the model only answers worse. Needs the models' tokenizer files, so
.github/workflows/prompts.yml runs it. See "Checked against the makers' templates" in
docs/technical-design.md.
"""

import json
import re
from collections.abc import Iterator
from typing import Any, Literal

import pytest
from model_files import GEMMA_DIR, GOOGLES, R7B_DIR, absent, tokenizer_in
from pydantic import BaseModel, ConfigDict, Field

from redoubt.messages import (
    AssistantMessage,
    Document,
    DocumentContent,
    FunctionCall,
    Message,
    SystemMessage,
    TextContent,
    ToolCall,
    ToolMessage,
    ToolSpec,
    UserMessage,
)
from redoubt.providers.gemma_template import parse_gemma_output
from redoubt.providers.mlx_local import FORMS
from redoubt.tools import Tool, ToolContext, ToolResult


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Line(Args):
    """Something inside an argument. Its names reach a model only if they are written in full."""

    what: str = Field(description="What was bought")
    how: Literal["cash", "card"] = Field(description="How it was paid")
    cents: int


class PayArgs(Args):
    lines: list[Line] = Field(description="Each thing that was bought")
    first: Line
    when: Literal["this year", "last year"] = Field(description="Which year")
    sure: bool
    tags: list[str] = []
    note: str = Field(default="", description='A note, with "quotes" in it')
    type: str = Field(default="", description="A name that Gemma's template leaves out")


class OptionalArgs(Args):
    """What may be empty. Pydantic gives each as a choice of the thing and null."""

    how: Literal["now", "soon"] | None = None
    line: Line | None = None
    cents: int | None = Field(default=None, description="What it cost")


def tool(name: str, args: type[BaseModel]) -> ToolSpec:
    def run(_: ToolContext, __: BaseModel) -> ToolResult:
        raise AssertionError("no test runs it")

    about = 'Find a "thing".'
    return Tool(name, about, args, "read", "household", frozenset({"owner"}), run).spec()


def call(call_id: str, **arguments: Any) -> ToolCall:
    return ToolCall(id=call_id, function=FunctionCall(name="pay", arguments=json.dumps(arguments)))


def result(call_id: str, data: dict[str, Any]) -> ToolMessage:
    return ToolMessage(
        tool_call_id=call_id, content=[DocumentContent(document=Document(data=data))]
    )


ASKED: list[Message] = [
    SystemMessage(content="Be  brief.\n\n- one\n- two"),
    UserMessage(content='How "many"?\n\n  And when?'),
]
FOUND = {"rows": [['Joe\'s "BEST"\nDeli, café', 12, None]], "more": False}
TALKS: dict[str, list[Message]] = {
    "a question": ASKED,
    "a second question": [
        *ASKED,
        AssistantMessage(content=[TextContent(text="Two.")]),
        UserMessage(content="And now?"),
    ],
    "a result": [
        *ASKED,
        AssistantMessage(tool_calls=[call("a", note='be"ans', sure=True, tags=["x", None])]),
        result("a", FOUND),
    ],
    "two calls at once, and one more": [
        *ASKED,
        AssistantMessage(tool_calls=[call("a", note="x"), call("b", note="y")]),
        result("a", {"n": 1}),
        result("b", {"n": 2}),
        AssistantMessage(tool_calls=[call("c", note="z")]),
        result("c", FOUND),
    ],
}


def plain(messages: list[Message]) -> list[dict[str, Any]]:
    """The conversation as both makers document it, with nothing of Redoubt's translators."""
    written: list[dict[str, Any]] = []
    for message in messages:
        one: dict[str, Any] = {"role": message.role}
        if isinstance(message, ToolMessage):
            assert len(message.content) == 1, "say here how the makers write more than one"
            one["tool_call_id"] = message.tool_call_id
            one["data"] = message.content[0].document.data
        elif isinstance(message, AssistantMessage):
            assert message.tool_plan is None, "say here how the makers write a plan"
            one["content"] = "".join(part.text for part in message.content or [])
            one["calls"] = [
                (c.id, c.function.name, c.function.arguments) for c in message.tool_calls or []
            ]
        else:
            one["content"] = message.content
        written.append(one)
    return written


def redoubts(tokenizer: Any, model: Any, messages: list[Message], tools: list[ToolSpec]) -> str:
    """What the model gets, as `_MlxBackend.render` makes it."""
    form = FORMS[model]
    given = form.render(messages, tools)
    return tokenizer.apply_chat_template(
        given.messages,
        tools=given.tools or None,
        add_generation_prompt=True,
        tokenize=False,
        **form.template,
    )


@pytest.fixture(scope="module")
def gemma() -> Any:
    return tokenizer_in(GEMMA_DIR)


@pytest.fixture(scope="module")
def r7b() -> Any:
    return tokenizer_in(R7B_DIR)


# Gemma: the same text, to the letter.


def googles(tokenizer: Any, messages: list[Message], tools: list[ToolSpec]) -> str:
    if not GOOGLES.is_file():
        absent("Google's template is not here: see scripts/get_templates.py")
    written: list[dict[str, Any]] = []
    for one in plain(messages):
        if "data" in one:
            one["content"] = json.dumps(one.pop("data"), ensure_ascii=False)
        calls = [
            {"id": id_, "function": {"name": name, "arguments": json.loads(arguments)}}
            for id_, name, arguments in one.pop("calls", [])
        ]
        written.append({**one, "tool_calls": calls} if calls else one)
    return tokenizer.apply_chat_template(
        written,
        tools=[one.model_dump() for one in tools] or None,
        chat_template=GOOGLES.read_text(),
        add_generation_prompt=True,
        tokenize=False,
        enable_thinking=False,
    )


@pytest.mark.parametrize("talk", TALKS)
def test_gemma_is_shown_what_googles_template_shows(gemma: Any, talk: str) -> None:
    for tools in ([], [tool("look", Line), tool("pay", OptionalArgs)]):
        ours = redoubts(gemma, "gemma-4-e4b", TALKS[talk], tools)
        assert ours == googles(gemma, TALKS[talk], tools)


# Command R7B: part by part, because its maker's template and the one in its MLX copy differ.

# The parts that differ today. Take a line out when Redoubt writes that part as Cohere does.
KNOWN = {
    "tools": "the MLX copy's template shows the arguments without `type` and `required`, and "
    "without what the class of the arguments says of itself",
    "results": "the MLX copy's template shows a result as text inside text",
    "thoughts": "the MLX copy's template writes an empty thought before a call with no plan",
}
TURN = "<|START_OF_TURN_TOKEN|>"
TOOLS = re.compile(r"```json\n(.*?)\n?```", re.S)
PREAMBLE = "# Developer Preamble"


def cohere(messages: list[Message], tools: list[ToolSpec]) -> str:
    try:
        from cohere_melody import render_cmd3  # pyright: ignore
    except ImportError:
        absent("cohere-melody is not installed: add `--group templates` to `uv run`")
    role = {"system": "System", "user": "User", "assistant": "Chatbot", "tool": "Tool"}
    written: list[dict[str, Any]] = []
    for one in plain(messages):
        content = [{"type": "text", "text": one["content"]}] if one.get("content") else []
        new: dict[str, Any] = {"role": role[one["role"]], "content": content}
        if "data" in one:
            new["content"] = [{"type": "document", "document": one["data"]}]
            new["tool_call_id"] = one["tool_call_id"]
        if one.get("calls"):
            new["tool_calls"] = [
                {"id": id_, "name": name, "parameters": arguments}
                for id_, name, arguments in one["calls"]
            ]
        written.append(new)
    return render_cmd3(
        {
            "messages": written[1:],
            "dev_instruction": written[0]["content"][0]["text"],
            "available_tools": [one.function.model_dump() for one in tools],
            "citation_quality": "off",
        }
    )


def parts(prompt: str) -> dict[str, Any]:
    """The prompt of R7B in parts. Blank space around a part doesn't count, and JSON is read."""
    first, *turns = prompt.split(TURN)[1:]
    shown = TOOLS.search(first)
    before, _, ours = first.partition(PREAMBLE)

    def blocks(name: str) -> list[Any]:
        found = re.findall(rf"<\|START_{name}\|>(.*?)<\|END_{name}\|>", "".join(turns), re.S)
        return [json.loads(one) for one in found]

    thought = re.compile(r"<\|START_THINKING\|>(.*?)<\|END_THINKING\|>", re.S)
    both = r"(<\|START_(ACTION|TOOL_RESULT)\|>).*?(<\|END_\2\|>)"
    return {
        "Cohere's instructions": TOOLS.sub("", before).split(),
        "Redoubt's instructions": ours.strip(),
        "tools": json.loads(shown[1]) if shown else None,
        "calls": blocks("ACTION"),
        "results": blocks("TOOL_RESULT"),
        "thoughts": [thought.findall(one) for one in turns],
        "turns": [re.sub(both, r"\1\3", thought.sub("", one), flags=re.S).strip() for one in turns],
    }


def undone(ours: dict[str, Any]) -> dict[str, Any]:
    """Redoubt's parts with the known differences taken back, so that no other can hide there."""
    tools = [{**one, **shown_to_r7b(one)} for one in ours["tools"] or []]
    results = [
        [
            {**one, "results": {n: json.loads(r["text"]) for n, r in one["results"].items()}}
            for one in block
        ]
        for block in ours["results"]
    ]
    thoughts = [[one for one in turn if one] for turn in ours["thoughts"]]
    return {**ours, "tools": tools, "results": results, "thoughts": thoughts}


@pytest.mark.parametrize("talk", TALKS)
def test_r7b_is_shown_what_cohere_shows_but_for_the_known_parts(r7b: Any, talk: str) -> None:
    tools = [tool("look", Line), tool("pay", PayArgs)]
    ours = parts(redoubts(r7b, "command-r7b", TALKS[talk], tools))
    theirs = parts(cohere(TALKS[talk], tools))
    found = {name for name in ours if ours[name] != theirs[name]}
    assert found == (set(KNOWN) if "result" in talk or "calls" in talk else {"tools"})
    # The rest of a schema is its title, that no other name fits, and the text on the class itself,
    # which neither model is told: see LOST_BY_BOTH.
    for one in theirs["tools"]:
        whole = one["parameters"]
        one["parameters"] = {key: whole[key] for key in ("properties", "required")}
    assert undone(ours) == theirs


# Both: what a tool says of its arguments is all there. The maker's template can lose something too,
# as Gemma's does with a `$ref`, so this compares with the tool itself. Limits, formats and defaults
# are not compared: Gemma's template shows none of them.


def told(schema: dict[str, Any], path: str = "") -> Iterator[tuple[str, str, Any]]:
    """What a schema says of each argument, at any depth. An object in a list counts as in it.
    The path of the arguments as a whole is empty."""
    if not path and "description" in schema:
        yield path, "description", schema["description"]
    for name, one in schema.get("properties", {}).items():
        here = f"{path}.{name}"
        if "anyOf" in one and "description" in one:
            yield here, "description", one["description"]
        for kind in one.get("anyOf", [one]):
            yield from told_of_kind(kind, here)
    for name in schema.get("required", []):
        yield f"{path}.{name}", "required", True


def told_of_kind(
    kind: dict[str, Any], here: str, key: str = "type"
) -> Iterator[tuple[str, str, Any]]:
    if kind.get("type") not in ("null", "", None):
        yield here, key, kind["type"].upper()
    if "description" in kind:
        yield here, "description", kind["description"]
    if "enum" in kind:
        yield here, "enum", json.dumps(kind["enum"])
    yield from told(kind, here)
    if "items" in kind:
        yield from told_of_kind(kind["items"], here, "items")


def shown_to_gemma(prompt: str) -> dict[str, Any]:
    [body] = re.findall(r"<\|tool>declaration:(.*?)<tool\|>", prompt, re.S)
    # A tool is described in the form of a call, so the reader of calls can read it.
    reply = parse_gemma_output(f"<|tool_call>call:{body}<tool_call|>", "c")
    assert reply.tool_calls is not None
    return json.loads(reply.tool_calls[0].function.arguments)


def shown_to_r7b(one: dict[str, Any]) -> dict[str, Any]:
    said, _, required = one["description"].partition(" Required arguments: ")
    names = required.removesuffix(".").split(", ") if required else []
    return {"description": said, "parameters": {"properties": one["parameters"], "required": names}}


# The text on a class of arguments. A tool has a description of its own, so this is not missed.
LOST_BY_BOTH = {("", "description", OptionalArgs.__doc__)}
# What Gemma isn't told of an argument that may be empty. Known, and not meant: #186.
LOST = {
    (".cents", "type", "INTEGER"),
    (".how", "type", "STRING"),
    (".how", "enum", '["now", "soon"]'),
    (".line", "type", "OBJECT"),
    (".line", "description", Line.__doc__),
    *(
        (f".line{where}", key, value)
        for where, key, value in told(Line.model_json_schema())
        if where
    ),
}


@pytest.mark.parametrize(
    ("model", "args", "lost"),
    [
        ("gemma-4-e4b", PayArgs, set[Any]()),
        ("command-r7b", PayArgs, set[Any]()),
        ("command-r7b", OptionalArgs, LOST_BY_BOTH),
        ("gemma-4-e4b", OptionalArgs, LOST | LOST_BY_BOTH),
    ],
)
def test_a_model_is_told_all_about_an_argument(
    model: str, args: type[BaseModel], lost: set[Any], request: pytest.FixtureRequest
) -> None:
    gemma = model == "gemma-4-e4b"
    tokenizer = request.getfixturevalue("gemma" if gemma else "r7b")
    one = tool("pay", args)
    prompt = redoubts(tokenizer, model, ASKED, [one])
    shown = shown_to_gemma(prompt) if gemma else shown_to_r7b(parts(prompt)["tools"][0])
    assert shown["description"] == one.function.description
    assert set(told(one.function.parameters)) - lost == set(told(shown["parameters"]))


def test_the_comparison_looks_inside_an_argument() -> None:
    whole = set(told(tool("pay", PayArgs).function.parameters))
    for where in (".lines.how", ".first.how"):
        assert (where, "enum", '["cash", "card"]') in whole
        assert (where, "required", True) in whole
