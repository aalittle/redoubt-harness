"""Forms that turn into proposals, and the first list of groups."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable
from uuid import UUID

from redoubt.members import Member
from redoubt.providers.base import ModelProvider
from redoubt.surface.base import Connection
from redoubt.surface.queue import LastSigned, Section

if TYPE_CHECKING:  # agents.py imports this package
    from redoubt.agents import PackSpec


@dataclass(frozen=True)
class FormField:
    name: str
    label: str
    help: str = ""
    options: tuple[str, ...] = ()  # empty: free text
    default: str = ""
    required: bool = True
    sections: Sequence[Section] = ()  # `options` again, each one once; empty for a plain list
    only_if: tuple[str, str] | None = None  # shown only while that field holds that value
    example: str = ""  # in an empty field, of what goes there. Its label still says what that is
    # A line about each of `options`, which then all stand in view. None of them is chosen before
    # the person does it, unless `default` names one.
    details: Sequence[str] = ()

    def __post_init__(self) -> None:
        if self.details and len(self.details) != len(self.options):
            raise ValueError(f"{self.label!r} needs a line about each of its options")


@dataclass(frozen=True)
class Draft:
    """A proposal a form asks for. The server creates it; a form never writes."""

    kind: str
    payload: Mapping[str, Any]
    affected_rows: int | None = None
    # A waiting proposal that this one takes the place of. It is closed once this one is stored.
    replaces: UUID | None = None
    # The form that takes this change back, given its id in `change`. With one, a button that fills
    # in the form says all that it does, so the page approves the change on the press.
    undo: str = ""
    said: str = ""  # what is so once it is saved, in a sentence


class Form(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def title(self) -> str: ...
    def fields(self, conn: Connection) -> Sequence[FormField]:
        """What to fill in. None means there is nothing to do with this form now."""
        ...

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft: ...


@runtime_checkable
class TakesBack(Form, Protocol):
    """A form that undoes a change made earlier, also long after. It gets that change's id in
    `change`."""

    def last(self, conn: Connection) -> LastSigned | None:
        """The change that it would undo now, or None. Reads only."""
        ...


@dataclass(frozen=True)
class Act:
    """Something to do with the one thing that is open. With no fields and no note it is done on the
    press. Otherwise the press opens them under it, and a button there does it. The form gets
    `values`, and what is in the fields."""

    label: str
    form: str
    values: Mapping[str, str]
    fields: Sequence[FormField] = ()
    does: str = ""  # what the button under them says
    note: str = ""  # what it will do, so that it is known before the press
    off: str = ""  # why it can't be done now. Then it can't be pressed
    # How many times the fields can be filled in. The form gets the second ones with `_2` after
    # their names, and so on.
    most: int = 1

    def __post_init__(self) -> None:
        if (self.fields or self.note) and not self.does:
            raise ValueError(f"what {self.label!r} opens needs a button")
        if self.most > 1 and not self.fields:
            raise ValueError(f"{self.label!r} has no fields to fill in more than once")


@dataclass(frozen=True)
class Move:
    """What one total comes to now, and what it will after a change."""

    label: str
    before: str
    after: str  # the same as `before` when it stays


@dataclass(frozen=True)
class Together:
    """The ticked rows of a `Sheet`, beside it: how many and how much, and what can be done with all
    of them. Nothing here is a change yet. Each press sends an `Act` to its form."""

    move: Act  # its label stands on top, and its field is always in view
    label: str  # over `moves`
    moves: Sequence[Move]  # what `move` does, once its field is filled in
    comes_to: Sequence[Move]  # the same, for what holds all of them
    said: str  # the same in words, where there is no room for the list
    acts: Sequence[Act]


@runtime_checkable
class Gathers(Form, Protocol):
    """A form that also says what stands beside the list while rows are ticked."""

    def together(self, conn: Connection, values: Mapping[str, str]) -> Together:
        """It gets what the form would, `rows` among it. Reads only."""
        ...


@dataclass(frozen=True)
class StartingGroup:
    name: str
    holds: str = ""  # what would be in it, in the pack's words


@dataclass(frozen=True)
class StartingGroups:
    """A first list to change and save. `list` says which one it is, and comes back with it."""

    list: str
    intro: str
    groups: Sequence[StartingGroup]
    notes: Sequence[str] = ()
    suggested: bool = False  # made from this person's own data by the local model


class Starting(Protocol):
    """The first list of groups that a new person sorts their data into."""

    @property
    def title(self) -> str: ...
    @property
    def form(self) -> str:
        """The form that takes what the person made of the list. The page approves its proposal at
        once, because pressing Save on a list they can see is the approval."""
        ...

    def view(self, conn: Connection) -> StartingGroups | None:
        """The list to show now. None when they have groups already, or nothing to put in one."""
        ...

    def suggest(
        self,
        conn: Connection,
        member: Member,
        trace_root: Path,
        pack: "PackSpec",
        provider: ModelProvider,
        master_key: bytes,
        watch: Callable[[int, int], bool],
    ) -> str:
        """Ask the local model for a list, which `view` then gives. `watch` is told how many were
        asked about, of how many, and answers False to stop. Returns what the person should know,
        or nothing. Raises SurfaceError if it can't."""
        ...
