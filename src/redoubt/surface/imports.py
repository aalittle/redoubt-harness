"""Adding a file."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

from redoubt.members import Member
from redoubt.surface.base import Connection
from redoubt.surface.forms import FormField


@dataclass(frozen=True)
class FirstRows:
    """The first few rows of a file as they read so far, each in three parts. The last part is an
    amount. A part that can't be told yet has no heading."""

    heads: tuple[str, str, str]
    rows: Sequence[tuple[str, str, str]]


@dataclass(frozen=True)
class FileQuestion:
    """What an importer must be told before it can read a file. Nothing has been saved.

    Which file it is, is question 1, which the page asks by itself. The page shows this one's row
    and fields, and sends the answers back with the same file. The one that `saves` can be answered
    only once `reads` says what the answers come to and there is no `problem`."""

    title: str
    intro: str
    row: Sequence[tuple[str, str]]  # one row of the file: what each part is called, and holds
    fields: Sequence[FormField]
    reads: Sequence[str] = ()  # rows of the file in words, read with these answers
    note: str = ""
    problem: str = ""
    first: FirstRows | None = None
    number: int = 2  # this is question 2
    of: int = 2  # of 2
    back: int = 1  # the one before it. A file that says something itself is not asked about it
    saves: bool = True  # its button adds the rows. Otherwise it goes to the next question
    button: str = "Add it"


@dataclass(frozen=True)
class FileAdded:
    """What came of adding a file. The page sets its rows beside what the review queue has open, so
    that it can say how many match an earlier choice and how many need the person."""

    id: str  # the import
    title: str  # how many are in, in the pack's words
    said: str  # from when to when, and where they went
    rows: Sequence[str]  # the ids of those that are new
    lines: Sequence[str] = ()  # what else it did
    undo: str = ""  # the form that takes these rows out again. Its one value is `file`, the id


@dataclass(frozen=True)
class FilePreview:
    """What adding a file would do. Nothing has been saved."""

    title: str  # how much of it is new
    lines: Sequence[str]
    headings: Sequence[str]
    rows: Sequence[Sequence[str]]  # what is new. The last part of each is its amount
    more: int = 0  # new ones that `rows` leaves out
    new: bool = True  # False: the file would add and change nothing


class FileImporter(Protocol):
    @property
    def title(self) -> str: ...
    @property
    def intro(self) -> str:
        """Under question 1, which file it is: what kind of file, and where to get one."""
        ...

    def questions(self, conn: Connection) -> int:
        """How many there are, said before the first one. It counts which file it is, and the first
        list of groups if that comes right after."""
        ...

    def run(
        self,
        conn: Connection,
        member: Member | None,
        trace_root: Path,
        data: bytes,
        values: Mapping[str, str],
        sure: bool = False,
        *,
        name: str = "",
        on: int = 0,
        watch: Callable[[int, int], object] = lambda _done, _of: None,
    ) -> FileAdded | FileQuestion:
        """Import one file, trace it, look for what its rows match, and say what came of it. Or save
        nothing and return the first question that `values` doesn't answer yet, or the last one.

        `sure` means that the person has seen what their answers come to. Without it nothing is ever
        saved. `name` is what the file is called, for the page alone: it can hold an account's
        number, so it is never stored. `on` is the question they are at, which is then asked again
        even if it is answered. `watch` is told how many rows are in, of how many. `member` is None
        only for the very first import, which creates the household, and must fail if one exists by
        then. Raises SurfaceError if it refuses the file."""
        ...


@runtime_checkable
class Previews(FileImporter, Protocol):
    """An importer that can say what a file would do first. The last question about a file then
    shows it, and only that is added. The page also offers a folder (ADR 0138)."""

    @property
    def endings(self) -> Sequence[str]:
        """How the names of its files end, such as ".csv", in lower case."""
        ...

    def look(
        self,
        conn: Connection,
        member: Member | None,
        data: bytes,
        values: Mapping[str, str],
    ) -> FilePreview:
        """What `run` would do with the same `values` and `sure`. It is asked only when `run` has
        just returned its last question with nothing left to answer. Saves nothing. Raises
        SurfaceError if the file is refused."""
        ...
