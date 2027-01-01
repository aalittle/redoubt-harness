"""What the web server is given when it starts."""

import secrets
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from redoubt.agents import AgentSpec, PackSpec
from redoubt.api.static import StaticFile
from redoubt.approvals import Kinds
from redoubt.db.settings import DbSettings
from redoubt.memory import MemorySetup
from redoubt.providers.base import ModelProvider
from redoubt.providers.one_thread import Models
from redoubt.purpose import Purpose
from redoubt.reading import Reader
from redoubt.surface import PackSurface, Screen


@dataclass(frozen=True)
class Services:
    """Everything the server needs, passed in rather than looked up, so tests can supply it. There
    is one of these for each app that has screens."""

    settings: DbSettings
    kinds: Kinds
    surface: PackSurface
    # Built for each question, because it holds the names in the data and an import adds some.
    asker: Callable[[], tuple[AgentSpec, Reader]]
    trace_root: Path
    master_key: bytes
    port: int
    static: Mapping[str, StaticFile]
    memory: MemorySetup = field(default_factory=MemorySetup)
    # The pack's name, its screens and its letter. Built each time one is opened, for the same
    # reason.
    screens: Callable[[], tuple[str, Sequence[Screen]]] = lambda: ("", ())
    tests: Path | None = None  # where `redoubt evals` saves its results
    suites: Collection[str] | None = None  # which of them are about this app. None: all
    # The model on this Mac, which loads when it is first asked, and the pack it is asked for.
    # `Models` when a person can change it on the page.
    local: ModelProvider | Models | None = None
    pack: Callable[[], PackSpec] | None = None
    # The secret in the link that opens the page. A new one each time, so nothing can forget it.
    door: str = field(default_factory=lambda: secrets.token_urlsafe(32), repr=False)
    # Why that model can't be asked, or None if nothing is known to be wrong with it.
    no_model: Callable[[], str | None] = lambda: None
    # Whether it is in memory, so that the page can tell loading from working.
    model_loaded: Callable[[], bool] = lambda: True
    model_about: Callable[[], str] = lambda: ""  # which model it is and what runs it
    model_fix: Callable[[], str] = lambda: ""  # what to do when `no_model` gives a reason
    app: str = ""  # the name of the pack that offers the page
    purpose: Purpose | None = None  # what that one answers and what it won't, if it says so
    # Why there is nothing to import or ask about, or None if an app offers screens.
    no_app: str | None = None
    folder: Path | None = None  # where the person saves files for the page to offer
