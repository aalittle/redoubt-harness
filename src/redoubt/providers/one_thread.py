"""The model that the web server asks: on one thread, and one model in memory at a time.

The web server runs each request on whichever worker thread is free. MLX ties a model to the thread
that loaded it, so the local model is loaded and asked on one thread, however many threads ask.
"""

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from redoubt.providers.base import ChatRequest, ChatResponse, LocalModel, ModelProvider, Route
from redoubt.providers.built_in import BUILT_IN, DEFAULT
from redoubt.providers.choice import Choice, Ours, make_choice, model_of
from redoubt.providers.local_server import LocalServerProvider

OTHER = "other"  # what the page calls the model of another program


class OneThread:
    """The same provider, one call at a time. What it raises, the caller gets."""

    def __init__(self, provider: ModelProvider, thread: ThreadPoolExecutor | None = None) -> None:
        self.name: str = provider.name
        self.route: Route = provider.route
        self._provider = provider
        self._thread = thread or ThreadPoolExecutor(max_workers=1, thread_name_prefix="model")

    def chat(self, request: ChatRequest) -> ChatResponse:
        return self._thread.submit(self._provider.chat, request).result()


class ModelNotChanged(ValueError):
    """Why the model was not changed, in words for a person."""


class Models:
    """The model that answers now, and the way to another one while the server runs.

    A run asks `now()` once and keeps what it gets, so that one answer never comes from two models.
    A run that is still going when the model is changed ends with the one it began with. That can
    load it again, so whichever model is asked first gives back the memory of the other.
    """

    def __init__(
        self,
        choice: Ours | Choice | None,
        build: Callable[[Ours | Choice | None], LocalModel] = model_of,
    ) -> None:
        self._build = build
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="model")
        self._in_memory: LocalModel | None = None  # only used on that thread
        self._changing = threading.Lock()
        self._other = choice if isinstance(choice, Choice) else None
        self._chosen = _name(choice)
        self._model = build(choice)
        self._asked = OneThread(_Alone(self, self._model), self._thread)

    @property
    def chosen(self) -> str:
        """The id of a model of our own, or OTHER."""
        return self._chosen

    @property
    def other(self) -> Choice | None:
        """The model of another program that was in use since the server started. The page can go
        back to it, and has no way to name one: that is `redoubt model use`, with its warnings."""
        return self._other

    def now(self) -> ModelProvider:
        return self._asked

    def about(self) -> str:
        return self._model.about

    def fix(self) -> str:
        return self._model.fix

    def missing(self) -> str | None:
        return self._model.missing()

    def loaded(self) -> bool:
        return self._model.loaded()

    def change(self, was: str, to: str, traces: Path, who: str) -> str:
        """Use another model from the next question on, and say its name. Raises ModelNotChanged,
        TraceError or OSError, and then the model is the one it was."""
        with self._changing:
            if was != self._chosen:
                raise ModelNotChanged(
                    "nothing was changed here: someone changed the model in the meantime."
                    " Look at which one answers now, and then choose again."
                )
            if to == was:
                raise ModelNotChanged("nothing was changed: that model answers already")
            choice, label = self._offered(to)
            model = self._build(choice)
            why = model.missing()
            if why is not None:
                raise ModelNotChanged(f"nothing was changed: {label} can't be used, because {why}")
            if isinstance(model, LocalServerProvider):
                model.refuse_a_cloud_model()
            make_choice(choice, traces, f"{who} changed the model to {label}, on the page")
            self._chosen, self._model = to, model
            self._asked = OneThread(_Alone(self, model), self._thread)
        self._thread.submit(self.only, None)  # after the call that is running, if there is one
        return label

    def _offered(self, to: str) -> tuple[Ours | Choice, str]:
        if to == OTHER and self._other is not None:
            return self._other, self._other.model
        for one in BUILT_IN.values():
            if one.id == to:
                return Ours(built_in=one.id), one.label
        raise ModelNotChanged("nothing was changed: there is no such model")

    def only(self, model: LocalModel | None) -> None:
        """On the model's thread: from here on, no other model is in memory."""
        if self._in_memory is not None and self._in_memory is not model:
            self._in_memory.close()
        self._in_memory = model


class _Alone:
    """A model that has the others give back their memory before it is asked."""

    def __init__(self, models: Models, model: LocalModel) -> None:
        self.name: str = model.name
        self.route: Route = model.route
        self._models, self._model = models, model

    def chat(self, request: ChatRequest) -> ChatResponse:
        self._models.only(self._model)
        return self._model.chat(request)


def _name(choice: Ours | Choice | None) -> str:
    if choice is None:
        return DEFAULT.id
    return choice.built_in if isinstance(choice, Ours) else OTHER
