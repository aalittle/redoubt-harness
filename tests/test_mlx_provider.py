"""The MLX provider. A fake backend stands in for the model, so these run anywhere.

One smoke test at the end loads the real model; it skips where the weights are absent.
"""

import json
import os
import sys
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from redoubt.messages import FunctionSpec, SystemMessage, ToolSpec, UserMessage
from redoubt.providers.base import ChatRequest, ModelOutputError, ProviderError
from redoubt.providers.built_in import BUILT_IN, GEMMA_4_E4B, BuiltIn
from redoubt.providers.mlx_local import MlxProvider, Step

ACTION = (
    '<|START_ACTION|>[{"tool_call_id": "0", "tool_name": "lookup", '
    '"parameters": {"q": "x"}}]<|END_ACTION|>'
)
TOOL = ToolSpec(
    function=FunctionSpec(
        name="lookup",
        description="Find a thing.",
        parameters={"type": "object", "properties": {"q": {"type": "string"}}, "required": ["q"]},
    )
)


class FakeBackend:
    def __init__(self, pieces: list[str], fail: Exception | None = None) -> None:
        self.pieces = pieces
        self.fail = fail
        self.rendered: list[tuple[list[dict[str, Any]], list[dict[str, Any]]]] = []
        self.generate_calls: list[dict[str, Any]] = []

    def render(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> str:
        self.rendered.append((messages, tools))
        return "PROMPT"

    def generate(
        self, prompt: str, *, max_tokens: int, temperature: float, seed: int | None
    ) -> Iterator[Step]:
        self.generate_calls.append(
            {"prompt": prompt, "max_tokens": max_tokens, "temperature": temperature, "seed": seed}
        )
        for count, piece in enumerate(self.pieces, start=1):
            if self.fail is not None:
                raise self.fail
            yield Step(piece, tokens_in=40, tokens_out=count)


class Clock:
    """Advances one second every time it is read."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 1.0
        return self.now


def provider_with(backend: FakeBackend, clock: Clock | None = None) -> MlxProvider:
    def factory(model_dir: Path) -> FakeBackend:
        return backend

    if clock is None:
        return MlxProvider(Path("/unused"), backend_factory=factory)
    return MlxProvider(Path("/unused"), backend_factory=factory, clock=clock)


def request(**overrides: Any) -> ChatRequest:
    fields: dict[str, Any] = {
        "messages": [SystemMessage(content="Be brief."), UserMessage(content="q")],
        "tools": [TOOL],
    }
    return ChatRequest(**(fields | overrides))


def test_renders_through_the_translator_and_parses_the_reply() -> None:
    backend = FakeBackend([ACTION[:20], ACTION[20:]])
    response = provider_with(backend).chat(request(temperature=0.0, seed=7, max_tokens=99))

    messages, tools = backend.rendered[0]
    assert [m["role"] for m in messages] == ["system", "user"]
    assert tools[0]["function"]["name"] == "lookup"
    assert backend.generate_calls == [
        {"prompt": "PROMPT", "max_tokens": 99, "temperature": 0.0, "seed": 7}
    ]
    assert response.raw == ACTION
    assert response.message.tool_calls is not None
    call = response.message.tool_calls[0]
    assert (call.function.name, json.loads(call.function.arguments)) == ("lookup", {"q": "x"})
    assert (response.usage.tokens_in, response.usage.tokens_out) == (40, 2)


def test_gemma_starts_with_a_call_where_only_a_call_is_any_use() -> None:
    """On a Mac nothing holds it to one, and it often answered in words."""
    backend = FakeBackend(['lookup{q:<|"|>x<|"|>}<tool_call|>'])

    def factory(model_dir: Path) -> FakeBackend:
        return backend

    gemma = MlxProvider(Path("/unused"), model=GEMMA_4_E4B, backend_factory=factory)
    response = gemma.chat(request(must_call=True))
    assert backend.generate_calls[0]["prompt"] == "PROMPT<|tool_call>call:"
    (call,) = response.message.tool_calls or []
    assert (call.function.name, call.function.arguments) == ("lookup", '{"q": "x"}')
    assert response.raw is not None and response.raw.startswith("<|tool_call>call:lookup")

    backend.pieces = ["You spent 12."]
    for free in (request(), request(must_call=True, tools=[])):
        said = gemma.chat(free).message
        assert backend.generate_calls[-1]["prompt"] == "PROMPT" and said.tool_calls is None


def test_each_call_gets_fresh_call_ids() -> None:
    provider = provider_with(FakeBackend([ACTION]))
    first = provider.chat(request()).message.tool_calls
    second = provider.chat(request()).message.tool_calls
    assert first is not None and second is not None
    assert first[0].id != second[0].id


def test_model_loads_once_and_only_when_first_asked() -> None:
    loads: list[Path] = []
    backend = FakeBackend([ACTION])

    def factory(model_dir: Path) -> FakeBackend:
        loads.append(model_dir)
        return backend

    provider = MlxProvider(Path("/models/r7b"), backend_factory=factory)
    assert loads == []
    provider.chat(request())
    provider.chat(request())
    assert loads == [Path("/models/r7b")]


def test_unparseable_reply_is_a_model_output_error_with_the_raw_text() -> None:
    with pytest.raises(ModelOutputError) as caught:
        provider_with(FakeBackend(["Sure, the answer is 5."])).chat(request())
    assert caught.value.raw == "Sure, the answer is 5."


def test_stops_generating_when_the_time_limit_passes() -> None:
    backend = FakeBackend(["a"] * 100)
    with pytest.raises(ProviderError, match="time limit"):
        provider_with(backend, Clock()).chat(request(timeout_seconds=3))


def test_no_time_limit_lets_generation_finish() -> None:
    response = provider_with(FakeBackend([ACTION] + [""] * 50), Clock()).chat(request())
    assert response.raw == ACTION


def test_backend_failure_becomes_a_provider_error() -> None:
    backend = FakeBackend([ACTION], fail=MemoryError("metal"))
    with pytest.raises(ProviderError, match="MemoryError"):
        provider_with(backend).chat(request())


def test_a_conversation_the_template_cannot_render_is_a_provider_error() -> None:
    bad = request(messages=[UserMessage(content="q"), SystemMessage(content="late")])
    with pytest.raises(ProviderError, match="cannot render"):
        provider_with(FakeBackend([ACTION])).chat(bad)


def test_missing_model_names_the_folder(tmp_path: Path) -> None:
    pytest.importorskip("mlx_lm")
    with pytest.raises(ProviderError, match=r"no model at .*prepare\.sh"):
        MlxProvider(tmp_path).chat(request())


@pytest.mark.parametrize("model", BUILT_IN.values(), ids=lambda model: model.id)
def test_real_model_returns_a_parsed_tool_call(model: BuiltIn) -> None:
    other = os.environ.get("REDOUBT_GEMMA_DIR") if model is GEMMA_4_E4B else None
    folder = Path(other) if other else model.path
    if not (folder / "config.json").is_file():
        pytest.skip(f"{model.label} is not downloaded")
    spend = ToolSpec(
        function=FunctionSpec(
            name="ask_spending",
            description="Run one SQL SELECT against ask.transactions and return rows.",
            parameters={
                "type": "object",
                "properties": {"sql": {"type": "string"}},
                "required": ["sql"],
            },
        )
    )
    provider = MlxProvider(folder, model=model)
    response = provider.chat(
        ChatRequest(
            messages=[
                SystemMessage(content="Answer spending questions with the ask_spending tool."),
                UserMessage(content="How much did I spend on groceries in Q3 2026?"),
            ],
            tools=[spend],
            temperature=0.0,
            max_tokens=300,
            timeout_seconds=120,
        )
    )
    assert response.message.tool_calls, response.raw
    assert response.message.tool_calls[0].function.name == "ask_spending"
    assert "select" in json.loads(response.message.tool_calls[0].function.arguments)["sql"].lower()
    assert provider.loaded()
    provider.close()
    assert not provider.loaded()


GEMMA_CALL = '<|tool_call>call:lookup{q:<|"|>x<|"|>}<tool_call|>'


def test_each_model_is_written_to_and_read_in_its_own_form() -> None:
    backend = FakeBackend([GEMMA_CALL])
    gemma = MlxProvider(Path("/unused"), model=GEMMA_4_E4B, backend_factory=lambda _: backend)
    assert (gemma.name, gemma.route) == ("mlx:gemma-4-e4b-4bit", "local")
    assert "Gemma 4 E4B" in gemma.about and "prepare.sh gemma-4-e4b" in gemma.fix
    calls = gemma.chat(request()).message.tool_calls
    assert calls is not None and json.loads(calls[0].function.arguments) == {"q": "x"}
    with pytest.raises(ModelOutputError):
        provider_with(FakeBackend([GEMMA_CALL])).chat(request())  # Command R7B never says that
    assert provider_with(backend).name == "mlx:command-r7b-4bit"


def test_an_answer_that_was_cut_off_is_not_taken_for_a_whole_one() -> None:
    """Gemma's text has no mark at its end, so only the reason it stopped can tell."""

    class Cut(FakeBackend):
        def generate(self, prompt: str, **how: Any) -> Iterator[Step]:
            yield Step("You spent 12", tokens_in=4, tokens_out=9, cut=True)

    model = MlxProvider(Path("/unused"), model=GEMMA_4_E4B, backend_factory=lambda _: Cut([]))
    with pytest.raises(ModelOutputError, match="truncated") as caught:
        model.chat(request())
    assert caught.value.usage is not None and caught.value.usage.tokens_out == 9


def test_a_closed_model_gives_back_its_memory_and_can_be_asked_again() -> None:
    built: list[int] = []

    def factory(_: Path) -> FakeBackend:
        built.append(1)
        return FakeBackend([ACTION])

    model = MlxProvider(Path("/unused"), backend_factory=factory)
    model.close()  # nothing to give back is no error
    model.chat(request())
    model.close()
    assert not model.loaded()
    model.chat(request())
    assert model.loaded() and len(built) == 2


@pytest.fixture
def mlx(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> SimpleNamespace:
    """Stands in for MLX itself, so that what the real backend asks of it can be seen."""
    seen = SimpleNamespace(template={}, reply="", finish="stop", cleared=0, folder=tmp_path)
    (tmp_path / "config.json").write_text("{}")

    def render(_: object, **given: Any) -> str:
        seen.template = given
        return "PROMPT"

    def generate(*_: object, **__: object) -> Iterator[SimpleNamespace]:
        yield SimpleNamespace(
            text=seen.reply, prompt_tokens=1, generation_tokens=1, finish_reason=seen.finish
        )

    def clear() -> None:
        seen.cleared += 1

    tokenizer = SimpleNamespace(apply_chat_template=render)
    for name, stand_in in {
        "mlx": SimpleNamespace(),
        "mlx.core": SimpleNamespace(clear_cache=clear),
        "mlx_lm": SimpleNamespace(load=lambda _: (object(), tokenizer), stream_generate=generate),  # pyright: ignore[reportUnknownLambdaType]
        "mlx_lm.sample_utils": SimpleNamespace(make_sampler=lambda temp: None),  # pyright: ignore[reportUnknownLambdaType]
    }.items():
        monkeypatch.setitem(sys.modules, name, stand_in)
    return seen


R7B_SAYS = "<|START_RESPONSE|>Hi.<|END_RESPONSE|>"


def test_the_real_backend_passes_each_model_its_own_settings(mlx: SimpleNamespace) -> None:
    mlx.reply = "Hi."
    MlxProvider(mlx.folder, model=GEMMA_4_E4B).chat(request())
    assert mlx.template["enable_thinking"] is False and "chat_template" not in mlx.template
    mlx.reply = R7B_SAYS
    MlxProvider(mlx.folder).chat(request())
    assert mlx.template["chat_template"] == "tool_use"


def test_a_reply_that_stopped_at_the_limit_is_refused(mlx: SimpleNamespace) -> None:
    """Half an answer of Gemma's reads like a whole one. Command R7B marks where one ends."""
    mlx.finish = "length"
    mlx.reply = "You spent"
    with pytest.raises(ModelOutputError) as refused:
        MlxProvider(mlx.folder, model=GEMMA_4_E4B).chat(request())
    assert refused.value.reason == "truncated"
    mlx.reply = R7B_SAYS
    assert MlxProvider(mlx.folder).chat(request()).message.content
    mlx.reply = "<|START_RESPONSE|>You spent"
    with pytest.raises(ModelOutputError):
        MlxProvider(mlx.folder).chat(request())


def test_a_model_that_is_closed_gives_back_its_memory(mlx: SimpleNamespace) -> None:
    mlx.reply = R7B_SAYS
    provider = MlxProvider(mlx.folder)
    provider.chat(request())
    assert provider.loaded() and mlx.cleared == 0
    provider.close()
    assert not provider.loaded() and mlx.cleared == 1
