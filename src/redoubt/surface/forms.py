"""Forms that turn into proposals, and the first list of groups."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol
from uuid import UUID

from redoubt.members import Member
from redoubt.providers.base import ModelProvider
from redoubt.surface.base import Connection
from redoubt.surface.queue import Section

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
    # It can also be changed back on a page of the pack, with nothing lost, so the message with its
    # Undo may hide by itself. Without this it stays, because its Undo is the only way back.
    mendable: bool = False


class Form(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def title(self) -> str: ...
    def fields(self, conn: Connection) -> Sequence[FormField]:
        """What to fill in. None means there is nothing to do with this form now."""
        ...

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft: ...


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
