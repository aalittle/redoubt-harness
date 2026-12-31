"""The one interface every model provider implements. See docs/technical-design.md section 4."""

from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

from redoubt.messages import AssistantMessage, Message, ToolSpec

Route = Literal["rules", "classifier", "local", "api"]


class ModelOutputError(ValueError):
    """The model replied, but the reply could not be parsed. `reason` is a stable trace code."""

    def __init__(self, reason: str, detail: str, raw: str) -> None:
        super().__init__(f"{reason}: {detail}")
        self.usage: Usage | None = None  # a reply that can't be read still cost tokens
        self.reason = reason
        self.detail = detail
        self.raw = raw


class ProviderError(RuntimeError):
    """The model could not run at all: out of memory, not loaded, or the API failed."""

    usage: "Usage | None" = None  # set when it stopped partway and the count is known


class CloudRefused(ProviderError):
    """The model would run on another computer, so it was sent nothing (ADR 0108)."""


class ChatRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    messages: list[Message]
    tools: list[ToolSpec]
    temperature: float = 0.3
    seed: int | None = None
    max_tokens: int = 1024
    timeout_seconds: float | None = None  # how long the run has left; providers must honour it
    # Only a call of a tool is any use, so a provider that can may have the reply start as one.
    # The loop doesn't rely on it.
    must_call: bool = False


class Usage(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    tokens_in: int
    tokens_out: int


class ChatResponse(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    message: AssistantMessage
    usage: Usage
    latency_ms: int
    raw: str | None = None  # the local model's raw text, kept for the trace


# Starts the name of a model that another program runs (ADR 0108). The trace holds the name, so what
# reads traces can tell such a model from one that Redoubt runs itself.
BY_ANOTHER_PROGRAM = "server:"


class ModelProvider(Protocol):
    """Anything with these members counts as a provider. No inheritance needed."""

    name: str
    route: Route

    def chat(self, request: ChatRequest) -> ChatResponse:
        """Return the model's reply, or raise ModelOutputError or ProviderError."""
        ...


# Why there is no model at all, unlike one that is chosen and does not work.
NOT_DOWNLOADED = "it has not been downloaded"


class Unreachable:
    """Stands in for a model that is known not to work, and fails at once with the reason. The run
    then ends as it does for any model that fails, and its trace says how."""

    def __init__(self, model: ModelProvider, why: str) -> None:
        self.name: str = model.name
        self.route: Route = model.route
        self._why = why

    def chat(self, request: ChatRequest) -> ChatResponse:
        raise ProviderError(self._why)


class LocalModel(ModelProvider, Protocol):
    """A model on this computer, and what the page and the commands say about it."""

    about: str  # which model it is and what runs it, for a person
    fix: str  # what to do when `missing` gives a reason

    def missing(self) -> str | None:
        """Why this model can't be asked, as far as is known without asking it. None if it can."""
        ...

    def loaded(self) -> bool:
        """Is the model ready to answer? True if nobody can tell."""
        ...

    def close(self) -> None:
        """Give back the memory it uses here, if any. It can still be asked again."""
        ...
