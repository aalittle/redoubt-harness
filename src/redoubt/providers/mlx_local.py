"""A model that Redoubt runs itself on this Mac, through mlx-lm.

See docs/technical-design.md section 4.

The provider does three things: render the Chat v2 conversation with the translator, generate
text, and parse the text strictly. Each model has its own form for that, in r7b_template.py and
gemma_template.py, which import no MLX. Generation sits behind the small `Backend` protocol, so
tests use a fake and never load a model of several GB, and so this module still imports on Linux,
where MLX does not exist.
"""

import gc
import importlib
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4

from redoubt.messages import AssistantMessage, Message, ToolSpec
from redoubt.providers.base import (
    NOT_DOWNLOADED,
    ChatRequest,
    ChatResponse,
    ModelOutputError,
    ProviderError,
    Route,
    Usage,
)
from redoubt.providers.built_in import COMMAND_R7B, BuiltIn, ModelId
from redoubt.providers.conversation import TranslationError
from redoubt.providers.gemma_template import CALL_OPENS, gemma_input, parse_gemma_output
from redoubt.providers.r7b_template import TemplateInput, parse_model_output, v2_to_template


@dataclass(frozen=True)
class Form:
    """How one model is written to and read."""

    render: Callable[[Sequence[Message], Sequence[ToolSpec]], TemplateInput]
    parse: Callable[[str, str], AssistantMessage]
    template: Mapping[str, Any]  # for its chat template
    marks_its_end: bool  # its parser sees by itself that a reply was cut off
    opens_a_call: str = ""  # written for the model when only a call is any use


FORMS: dict[ModelId, Form] = {
    # Always the tool_use template, with or without tools, so every prompt has one shape.
    "command-r7b": Form(
        v2_to_template, parse_model_output, {"chat_template": "tool_use"}, marks_its_end=True
    ),
    # Said outright, because mlx-lm turns thinking on for a model that can. It takes many times
    # longer and hardly scores better.
    "gemma-4-e4b": Form(
        gemma_input,
        parse_gemma_output,
        {"enable_thinking": False},
        marks_its_end=False,
        # Without it, Gemma often answers in words where only a tool can finish.
        opens_a_call=CALL_OPENS,
    ),
}


@dataclass(frozen=True)
class Step:
    """One generated piece of text, with the running token counts."""

    text: str
    tokens_in: int
    tokens_out: int
    cut: bool = False  # it stopped at the limit, and not because the model was done


class Backend(Protocol):
    """The part that touches MLX. `generate` yields text as the model produces it."""

    def render(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> str: ...

    def generate(
        self, prompt: str, *, max_tokens: int, temperature: float, seed: int | None
    ) -> Iterator[Step]: ...


class _MlxBackend:
    """The real backend. Imports MLX only when built, so Linux never tries."""

    def __init__(self, model_dir: Path, template: Mapping[str, Any]) -> None:
        try:
            # importlib rather than `import`: MLX is absent on Linux, and this way the type checker
            # treats it as Any there and here alike, instead of failing on the missing module.
            self._mlx: Any = importlib.import_module("mlx.core")
            self._mlx_lm: Any = importlib.import_module("mlx_lm")
            self._sampling: Any = importlib.import_module("mlx_lm.sample_utils")
        except ImportError as error:  # Linux, or an Intel Mac
            raise ProviderError(f"mlx-lm is not available on this machine: {error}") from None
        if not (model_dir / "config.json").is_file():
            raise ProviderError(f"no model at {model_dir}. Download one with scripts/prepare.sh")
        try:
            loaded: Any = self._mlx_lm.load(str(model_dir))
        except Exception as error:  # out of memory, corrupt weights: say so, don't crash
            raise ProviderError(f"could not load the model: {type(error).__name__}") from None
        self._model: Any = loaded[0]
        self._tokenizer: Any = loaded[1]
        self._template = template

    def render(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> str:
        prompt: str = self._tokenizer.apply_chat_template(
            messages,
            tools=tools or None,
            add_generation_prompt=True,
            tokenize=False,
            **self._template,
        )
        return prompt

    def generate(
        self, prompt: str, *, max_tokens: int, temperature: float, seed: int | None
    ) -> Iterator[Step]:
        if seed is not None:
            self._mlx.random.seed(seed)
        responses: Iterator[Any] = self._mlx_lm.stream_generate(
            self._model,
            self._tokenizer,
            prompt,
            max_tokens=max_tokens,
            sampler=self._sampling.make_sampler(temp=temperature),
        )
        for response in responses:
            yield Step(
                response.text,
                response.prompt_tokens,
                response.generation_tokens,
                cut=response.finish_reason == "length",
            )


class MlxProvider:
    """A `ModelProvider` for the local route.

    The model loads on the first call, not at construction, so commands that never ask the model
    anything stay fast. One lock covers loading and generating: MLX streams belong to one thread,
    and there is one model in memory, so calls take turns rather than run side by side.
    """

    route: Route = "local"

    def __init__(
        self,
        model_dir: Path | None = None,  # None: where scripts/prepare.sh puts it
        *,
        model: BuiltIn = COMMAND_R7B,
        chosen: bool = True,  # False: nobody chose it, so nobody is told to download it
        backend_factory: Callable[[Path], Backend] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.name = model.provider
        self.about = f"{model.label}, run by Redoubt itself"
        self.fix = (
            f"To get it, run “scripts/prepare.sh {model.id}” in a terminal."
            if chosen
            # A server that runs has read the choice already, so it can't see the new one.
            else "To choose one and get it, run “scripts/prepare.sh” in a terminal."
            " Then restart Redoubt."
        )
        self._form = FORMS[model.id]
        self._model_dir = model_dir or model.path
        self._backend_factory = backend_factory or partial(
            _MlxBackend, template=self._form.template
        )
        self._backend: Backend | None = None
        self._failed: str | None = None  # why it did not load, the last time it was tried
        self._clock = clock
        self._lock = threading.Lock()

    def chat(self, request: ChatRequest) -> ChatResponse:
        try:
            template = self._form.render(request.messages, request.tools)
        except TranslationError as error:
            # The conversation itself is malformed: a harness bug, not something the model did.
            raise ProviderError(f"cannot render the conversation: {error}") from None

        begun = self._form.opens_a_call if request.must_call and request.tools else ""
        with self._lock:
            backend = self._load()
            prompt = backend.render(template.messages, template.tools) + begun
            started = self._clock()
            raw, tokens_in, tokens_out, cut = self._generate(backend, prompt, request, started)
            raw = begun + raw
            latency_ms = int((self._clock() - started) * 1000)

        # A fresh prefix per call, so call ids never repeat within a run. The model's own ids are
        # ignored. Raises ModelOutputError, which the loop's one-repair rule handles.
        usage = Usage(tokens_in=tokens_in, tokens_out=tokens_out)
        try:
            if cut and not self._form.marks_its_end:  # half an answer can read like a whole one
                raise ModelOutputError("truncated", "the reply was cut off", raw)
            message = self._form.parse(raw, f"call_{uuid4().hex[:12]}")
        except ModelOutputError as error:
            error.usage = usage
            raise
        return ChatResponse(
            message=message,
            usage=usage,
            latency_ms=latency_ms,
            raw=raw,
        )

    def missing(self) -> str | None:
        """Why this model can't be asked, as far as is known without loading it. None if it can."""
        if self._backend is not None:
            return None
        if not (self._model_dir / "config.json").is_file():
            return NOT_DOWNLOADED
        return self._failed

    def loaded(self) -> bool:
        """Is the model in memory? Takes no lock, so it answers while the model loads."""
        return self._backend is not None

    def close(self) -> None:
        """Give back its memory. It loads again if it is asked again. Waits for a running call,
        and must be called on the thread that asks the model, as `chat` is."""
        with self._lock:
            if self._backend is None:
                return
            self._backend = None
            gc.collect()  # the model's parts point at each other, so they don't go by themselves
            with suppress(ImportError):  # Linux, where a test's stand-in had nothing in Metal
                importlib.import_module("mlx.core").clear_cache()

    def _load(self) -> Backend:
        if self._backend is None:
            try:
                self._backend = self._backend_factory(self._model_dir)
            except ProviderError as error:
                self._failed = str(error)
                raise
            self._failed = None
        return self._backend

    def _generate(
        self, backend: Backend, prompt: str, request: ChatRequest, started: float
    ) -> tuple[str, int, int, bool]:
        """Collect the model's text, stopping if the run's time runs out.

        MLX cannot be interrupted mid-token, so the check happens between tokens. A token takes
        about 50 ms, so a run overshoots its deadline by about that much.
        """
        pieces: list[str] = []
        tokens_in = tokens_out = 0
        cut = False
        try:
            for step in backend.generate(
                prompt,
                max_tokens=request.max_tokens,
                temperature=request.temperature,
                seed=request.seed,
            ):
                pieces.append(step.text)
                tokens_in, tokens_out, cut = step.tokens_in, step.tokens_out, step.cut
                timeout = request.timeout_seconds
                if timeout is not None and self._clock() - started > timeout:
                    error = ProviderError(f"the model ran past the {timeout:.0f} s time limit")
                    error.usage = Usage(tokens_in=tokens_in, tokens_out=tokens_out)
                    raise error
        except ProviderError:
            raise
        except Exception as error:  # Metal out of memory and the like
            failed = ProviderError(f"generation failed: {type(error).__name__}")
            failed.usage = Usage(tokens_in=tokens_in, tokens_out=tokens_out)
            raise failed from None
        return "".join(pieces), tokens_in, tokens_out, cut
