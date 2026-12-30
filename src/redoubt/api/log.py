"""The server's own trace."""

import threading
from collections import Counter
from contextlib import suppress
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

from redoubt.api.promises import NO_MORE
from redoubt.members import Member
from redoubt.trace import Blocked, ErrorEvent, Notice, TraceError, TraceWriter, trace_path

MAX_BLOCKS_TRACED = 200  # for each reason: a page that keeps trying must not fill the disk
MAX_ERRORS_TRACED = 20  # for each endpoint and reason, each day


class ServerLog:
    """One trace file for what happened outside a run: refusals, profile switches, and requests
    that failed because of the database."""

    def __init__(self, root: Path) -> None:
        self.id = uuid4()
        self._root = root
        self._lock = threading.Lock()
        self._writer: TraceWriter | None = None
        self._counts: Counter[str] = Counter()
        self._errors: Counter[tuple[date, str, str]] = Counter()
        self._last_lost: datetime | None = None

    def lost_since(self, since: datetime) -> bool:
        """Was anything refused since then that is not in the trace?"""
        with self._lock:
            return self._last_lost is not None and self._last_lost >= since

    def lost(self) -> None:
        """Something was refused or failed, and the trace of it could not be written."""
        with self._lock:
            self._last_lost = datetime.now(UTC)

    def blocked(self, why: str) -> None:
        """Counted per reason, so that a page sending one kind of junk can't hide the others."""
        with self._lock:
            self._counts[why] += 1
            count = self._counts[why]
            if count > MAX_BLOCKS_TRACED:
                self._last_lost = datetime.now(UTC)
                return
            last = NO_MORE if count == MAX_BLOCKS_TRACED else ""
            # The request is refused either way, so a failed trace is no reason to let it through.
            try:
                self._open().emit(Blocked, what="web", detail=f"{why}{last}")
            except TraceError:
                self._last_lost = datetime.now(UTC)

    def failed(self, where: str, why: str) -> None:
        """A request that failed. Limited by day, not for good, or one long outage would use up
        the limit and every later one would leave nothing."""
        with self._lock:
            today = datetime.now(UTC).date()
            count = self._errors[today, where, why] + 1
            if count > MAX_ERRORS_TRACED:
                return
            last = " (no more of these are recorded today)" if count == MAX_ERRORS_TRACED else ""
            # The person gets the message about the database either way.
            with suppress(TraceError):
                self._open().emit(ErrorEvent, where=where, message=f"{why}{last}", recoverable=True)
                self._errors[today, where, why] = count  # only what was really written counts

    def switched(self, member: Member) -> None:
        with self._lock:
            self._open().emit(Notice, text=f"this browser is now {member.id} ({member.role})")

    def sent_on(self, member: Member, pick: str) -> None:
        """A typed question that the agent gets, and not the reader. What the agent does with it is
        a run of its own."""
        with self._lock:
            self._open().emit(Notice, text=f"a question of {member.id} goes to the agent: {pick}")

    def _open(self) -> TraceWriter:
        if self._writer is not None and not _readable(self._writer.path):
            # Deleted or closed off while open. Writes would still succeed, and nobody could read
            # them.
            self._last_lost = datetime.now(UTC)
            self._writer.close()
            self._writer = None
        if self._writer is None:
            path = trace_path(self._root, self.id, datetime.now(UTC).date())
            self._writer = TraceWriter(path, self.id)
        return self._writer


def _readable(path: Path) -> bool:
    try:
        return path.exists()
    except OSError:  # its folder can't be opened. An error handler asks this, so it must not fail
        return False
