"""A queue of items that each need a choice."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Protocol
from uuid import UUID

from redoubt.approvals import How, Outcome
from redoubt.members import Member
from redoubt.providers.base import ModelProvider
from redoubt.surface.base import Connection

if TYPE_CHECKING:  # agents.py imports this package
    from redoubt.agents import PackSpec


@dataclass(frozen=True)
class QueueItem:
    id: str
    group: str  # items with the same group are shown and decided together, under this name
    label: str  # the item's own text, always shown, so that a wrong group can be seen
    detail: str
    current: str | None  # the choice stored now, sent back with a decision so a change is noticed
    suggested: str | None  # None: nothing suggests a choice, so the person has to
    source: str
    confidence: float | None
    guess: bool = False  # a model suggested it, so the page must not show it as known
    unseen: bool = False  # nothing written this way was ever decided, so the page must show it


@dataclass(frozen=True)
class QueueChoice:
    """One decision, carrying exactly what the person saw."""

    id: str
    current: str | None
    choice: str


@dataclass(frozen=True)
class SignedChoices:
    """The choice for one group, as a part of a signature."""

    how: How
    choices: Sequence[QueueChoice]
    values: Mapping[str, str] | None = None  # what goes with it for next time, as it was shown


@dataclass(frozen=True)
class LastSigned:
    """The newest signature that still stands, for the button that takes it back."""

    id: UUID
    at: datetime
    by: str
    changes: int


@dataclass(frozen=True)
class Leading:
    """A group worth settling before the others, and what it is worth, in the pack's words."""

    group: str
    note: str
    about: str = ""  # what it holds, in a sentence or two, for the page that asks about it alone
    held: str = ""  # why it can't be put aside (`QueueView.aside`) as it is. Empty: it can
    counts: bool = True  # as something that needs a person. If not, it is asked about after those


@dataclass(frozen=True)
class PutAside:
    """The answer that these items need no choice at all. The page puts their ids into the form's
    `rows`, one to a line, and saves it on the press."""

    label: str  # what the button says
    form: str
    values: Mapping[str, str]


@dataclass(frozen=True)
class Section:
    """A heading in a long list of options, and the options under it."""

    label: str
    options: Sequence[str]


@dataclass(frozen=True)
class QueueView:
    items: Sequence[QueueItem]
    choices: Sequence[str]
    first: Sequence[Leading] = ()  # most worth settling first; the page keeps this order
    sections: Sequence[Section] = ()  # `choices` again, each one once; empty for a plain list
    aside: PutAside | None = None
    undo: str = ""  # the form that takes a decision back, given its id in `change`
    mendable: bool = False  # a decision can also be changed on another page, as in `Draft`


@dataclass(frozen=True)
class NextTime:
    """A second change that goes with a choice, so that the next one like it needs none, such as a
    rule. The person sees all of it before deciding, and both are then one approval."""

    label: str
    lines: Sequence[tuple[str, str]]  # exactly what it is, and what it reaches today
    values: Mapping[str, str]  # sent back with the decision, so that only what was shown is done


@dataclass(frozen=True)
class Guesses:
    """What one short round of asking the local model came to. The page asks for the next one."""

    suggested: int  # items that now have a suggestion
    unsure: int  # groups the model had no usable answer for
    asked: Sequence[str]  # the groups of this round; the page sends all of them back
    left: int  # groups nobody has asked about yet
    failed: str | None = None  # why there was no answer at all


class ReviewQueue(Protocol):
    @property
    def title(self) -> str: ...

    def view(self, conn: Connection) -> QueueView: ...

    def refresh(self, conn: Connection, member: Member, trace_root: Path) -> str:
        """Look for new suggestions without a model. Changes no household data. Returns what
        happened."""
        ...

    def guess(
        self,
        conn: Connection,
        member: Member,
        trace_root: Path,
        pack: "PackSpec",
        provider: ModelProvider,
        master_key: bytes,
        asked: Sequence[str],
    ) -> Guesses:
        """Ask the local model about a few groups that have no suggestion yet, and none of those
        in `asked`. Each answer is only a suggestion, and is saved before this returns."""
        ...

    def decide(
        self, conn: Connection, member: Member, trace_root: Path, choices: Sequence[QueueChoice]
    ) -> Outcome:
        """Apply all of these choices as one approved proposal, or none of them."""
        ...

    def correct(
        self, conn: Connection, member: Member, trace_root: Path, choices: Sequence[QueueChoice]
    ) -> tuple[Outcome, UUID | None]:
        """Apply one choice made by hand to all of these, or to none. May also propose something for
        next time, for whoever was not shown it: its id."""
        ...

    def next_time(self, conn: Connection, choices: Sequence[QueueChoice]) -> NextTime | None:
        """What could go with this choice, or None. Reads only."""
        ...

    def decide_for_next_time(
        self,
        conn: Connection,
        member: Member,
        trace_root: Path,
        choices: Sequence[QueueChoice],
        values: Mapping[str, str],
    ) -> Outcome:
        """Apply the choice and what goes with it as one approved proposal, or neither. Raises
        SurfaceError if what goes with it is not what `values` says any more."""
        ...

    def add_next_time(
        self,
        conn: Connection,
        member: Member,
        trace_root: Path,
        choices: Sequence[QueueChoice],
        values: Mapping[str, str],
    ) -> Outcome:
        """Apply what goes with a choice that was saved a moment ago, as an approval of its own.
        Raises SurfaceError if it is not what `values` says any more, or the choice is another."""
        ...

    def sign(
        self,
        conn: Connection,
        member: Member,
        trace_root: Path,
        signature: UUID,
        signed: Sequence[SignedChoices],
        changes: int,
    ) -> Outcome:
        """Apply all of these as one approved proposal with this id, or none of them. `changes` is
        the number on the button. Another number is refused, and so is a guess that is said to have
        been decided before."""
        ...

    def last_signed(self, conn: Connection) -> LastSigned | None: ...

    def take_back(
        self, conn: Connection, member: Member, trace_root: Path, signature: UUID, changes: int
    ) -> Outcome:
        """Return everything one signature changed to what it was, as an approval of its own. If
        one of those rows has changed since, nothing is returned."""
        ...

    def reject(self, conn: Connection, member: Member, trace_root: Path, ids: Sequence[str]) -> int:
        """Drop suggestions, so that they are not made again. Returns how many."""
        ...
