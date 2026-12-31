"""Work that goes on after its request was answered. What is kept of it is lost with the server."""

import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Literal
from uuid import UUID

from redoubt.surface import FileAdded, Found, LookedAt, Told


@dataclass(frozen=True)
class Work:
    """How a piece of work in the background is going."""

    state: Literal["idle", "working", "done"] = "idle"
    asked: int = 0
    of: int = 0
    message: str = ""  # once done: what the person should know


class Background:
    """One piece of work at a time, in a thread of its own, which the page asks after."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._work = Work()
        self._stop = False

    def now(self) -> Work:
        with self._lock:
            return self._work

    def stop(self, mine: Callable[[], bool] = lambda: True) -> bool:
        """False if it is not `mine`, which is asked while no other work can start."""
        with self._lock:
            if not mine():
                return False
            self._stop = True
            return True

    def start(
        self,
        work: Callable[[Callable[[int, int], bool]], str],
        begin: Callable[[], None] = lambda: None,
    ) -> bool:
        """False if something is being done already. `begin` is called once it is sure to start,
        before anyone can ask how it is going."""
        with self._lock:
            if self._work.state == "working":
                return False
            begin()
            self._work, self._stop = Work("working"), False

        def watch(asked: int, of: int) -> bool:
            with self._lock:
                self._work = Work("working", asked, of)
                return not self._stop

        def run() -> None:
            message = "It could not finish."
            try:
                message = work(watch)
            finally:
                with self._lock:
                    self._work = Work("done", message=message)

        # A daemon, so that Ctrl-C ends the server without waiting for the model.
        threading.Thread(target=run, daemon=True, name="starting list").start()
        return True


class OneModel(Background):
    """What asks the model for longer: an agent's look, or a turn of a chat, in any app."""

    # The app and the member whose chat has the model. None: a look has it, or had it.
    chatting: tuple[str, UUID] | None = None


@dataclass(frozen=True)
class Adding:
    """The file that is being added, or was last."""

    state: Literal["idle", "working", "done"] = "idle"
    name: str = ""
    done: int = 0  # rows in so far
    of: int = 0
    added: FileAdded | None = None  # once done: what came of it
    problem: str = ""  # or why it did nothing


class OneFile:
    """One file is added at a time. The request that adds it goes on when its page is left, so this
    is how a page finds it again. Kept only while the server runs, and shown only to the member who
    added it: the household has the record of it."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._now = Adding()
        self._by: UUID | None = None  # nobody, for the file that made the household

    def start(self, by: UUID | None, name: str) -> bool:
        with self._lock:
            if self._now.state == "working":
                return False
            self._now, self._by = Adding("working", name), by
            return True

    def watch(self, done: int, of: int) -> None:
        with self._lock:
            self._now = replace(self._now, done=done, of=of)

    def end(self, how: Adding) -> None:
        with self._lock:
            now = self._now
            self._now = replace(how, name=now.name, done=now.done, of=now.of)

    def seen_by(self, member: UUID | None, alone: bool) -> Adding:
        """`alone`: there is nobody else in the household, so its first file was theirs."""
        with self._lock:
            return self._now if self._mine(member, alone) else Adding()

    def close(self, member: UUID | None, alone: bool) -> None:
        """The person has seen how it went."""
        with self._lock:
            if self._mine(member, alone) and self._now.state == "done":
                self._now = Adding()

    def _mine(self, member: UUID | None, alone: bool) -> bool:
        return self._by == member or (self._by is None and alone)


@dataclass
class Followed:
    """A question that a person asked about an analysis, and what came of it."""

    asked: str
    told: Told | None = None
    stopped: bool = False
    problem: str = ""

    @property
    def ended(self) -> bool:
        return self.told is not None or self.stopped or bool(self.problem)


@dataclass
class Looked:
    """What an agent was asked to look into, and how far it is. Kept only while the server runs, and
    only for the member who asked: the trace has the steps for good."""

    at: datetime
    steps: Sequence[LookedAt] = ()
    found: Found | None = None
    stopped: bool = False
    problem: str = ""  # why there is no answer
    follows: list[Followed] = field(default_factory=list[Followed])
