"""Which model on this computer Redoubt asks: one that it runs itself, or one that another program
serves.

The choice is a file beside the signing key. It holds the name of a model that Redoubt runs, or
another model's name and a port. There is no address in it, so no choice can point Redoubt at
another computer. See ADR 0108 and ADR 0153.
"""

import argparse
import os
import stat
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, field_validator

from redoubt.db.settings import SettingsError
from redoubt.providers.base import LocalModel
from redoubt.providers.built_in import BUILT_IN, DEFAULT, ModelId
from redoubt.providers.local_server import (
    DEFAULT_PORT,
    MODEL_NAME,
    LocalServerProvider,
    named_as_cloud,
)
from redoubt.trace import Notice, TraceWriter, trace_path

AGAIN = "Choose again with: uv run redoubt model use NAME, or go back with: redoubt model reset"


class Ours(BaseModel):
    """A model that Redoubt runs itself."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    built_in: ModelId


class Choice(BaseModel):
    """A model that another program on this computer runs."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    model: str
    port: int = Field(default=DEFAULT_PORT, ge=1, le=65535)

    @field_validator("model")
    @classmethod
    def _is_a_local_name(cls, model: str) -> str:
        if MODEL_NAME.fullmatch(model) is None or named_as_cloud(model):
            raise ValueError("not the name of a model on this computer")
        return model


# The two have no field in common, and neither takes an unknown one, so a file is one or the other.
_WRITTEN: TypeAdapter[Ours | Choice] = TypeAdapter(Ours | Choice)


def choice_file() -> Path:
    """`REDOUBT_MODEL_CHOICE` names another file, for a copy with a choice of its own. It is held to
    the same rules, and it can't name another computer either."""
    named = os.environ.get("REDOUBT_MODEL_CHOICE")
    return Path(named) if named else Path.home() / ".redoubt" / "model.json"


def read_choice() -> Ours | Choice | None:
    """What the person chose, or None if they never did. A file that can't be used is an error:
    another model must not answer in place of the chosen one without a word."""
    path = choice_file()
    try:
        with path.open("rb") as file:
            facts = os.fstat(file.fileno())
            # Whoever can write it can send a household's questions to a program of their own.
            if facts.st_uid != os.getuid() or stat.S_IMODE(facts.st_mode) & 0o022:
                raise SettingsError(f"other accounts can change {path}, so it is not used. {AGAIN}")
            return _WRITTEN.validate_json(file.read())
    except FileNotFoundError:
        return None
    except (OSError, ValidationError):
        raise SettingsError(f"cannot use {path}, which names the model. {AGAIN}") from None


def save_choice(choice: Ours | Choice | None) -> None:
    path = choice_file()
    if choice is None:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fresh = path.with_name(f".{path.name}.{uuid4().hex}")
    with os.fdopen(os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        file.write(choice.model_dump_json() + "\n")
    fresh.replace(path)  # whole or not at all


def make_choice(choice: Ours | Choice | None, traces: Path, text: str) -> None:
    """Save it, and `text` in a trace of its own. Raises TraceError or OSError, and then nothing
    was chosen: the trace is opened first, because what can't be traced doesn't happen."""
    trace_id = uuid4()
    with TraceWriter(trace_path(traces, trace_id, datetime.now(UTC).date()), trace_id) as trace:
        trace.emit(Notice, text=text)
        try:
            save_choice(choice)
        except OSError:
            trace.emit(Notice, text="that could not be saved, so the model was not changed")
            raise


def local_model() -> LocalModel:
    """The model on this computer that the person chose. It loads when it is first asked.

    Raises SettingsError if the choice can't be read."""
    return model_of(read_choice())


def model_of(choice: Ours | Choice | None) -> LocalModel:
    if isinstance(choice, Choice):
        return LocalServerProvider(choice.model, choice.port)
    from redoubt.providers.mlx_local import MlxProvider  # slow to load, so only when it is used

    if choice is None:
        return MlxProvider(model=DEFAULT, chosen=False)
    return MlxProvider(model=BUILT_IN[choice.built_in])


def chosen_model(args: argparse.Namespace) -> LocalModel:
    """The model that `add_server_options` asked for this once, or the one Redoubt uses."""
    if args.server_model is not None:
        return LocalServerProvider(args.server_model, args.server_port)
    return local_model()
