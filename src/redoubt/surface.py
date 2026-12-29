"""What a pack may add to the web UI, in shapes the harness can show without knowing the domain.

The harness must not learn what a category is (rule 1 in CLAUDE.md). So a pack offers a queue of
items that each need a choice, simple forms that turn into proposals, a file importer, and screens
of figures. The server calls them and the browser draws them, all from these shapes. The words for
what the data is about come from the pack too (`Wording`). See ADR 0028.

Everything here is text, numbers and choices. Nothing a pack returns is treated as HTML.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol, get_args, runtime_checkable
from uuid import UUID

import psycopg
from psycopg.rows import TupleRow

from redoubt.approvals import How, Outcome
from redoubt.members import Member
from redoubt.providers.base import ModelProvider
from redoubt.reading import Reading
from redoubt.tools import ToolResult

if TYPE_CHECKING:  # agents.py imports this module
    from redoubt.agents import PackSpec
    from redoubt.ask import Caller

Connection = psycopg.Connection[TupleRow]


# The sets of colors the page has, by the color of the side. The styles have the same names.
Theme = Literal["aubergine", "pine"]
THEMES: tuple[Theme, ...] = get_args(Theme)
MAX_CALLED = 24  # letters. The side has room for about 16 on one line


class SurfaceError(Exception):
    """The person asked for something that can't be done. The message is shown to them."""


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


# --- a screen of figures ---


@dataclass(frozen=True)
class RowAction:
    """A change a person may ask for on one row. The pack's form proposes it, from `values` and the
    row's own `column`, which the page sends back and does not show."""

    label: str  # what the button says
    form: str
    column: str
    values: Mapping[str, str]


@dataclass(frozen=True)
class Opens:
    """Another screen of the pack that lists the same rows, with what its lists are set to there."""

    screen: str  # its name
    pick: str


@dataclass(frozen=True)
class Goes:
    """Words to press that open another screen of the pack."""

    label: str
    to: Opens


@dataclass(frozen=True)
class Question:
    """One of the fixed questions a screen asks. The pack states the whole reading, so there is no
    text to misread. `id` names it in the trace and ties what is drawn to it."""

    id: str
    label: str
    reading: Reading
    rows_sql: str | None = None  # finds the rows behind the answer, for the person to check
    action: RowAction | None = None  # on each of those rows
    # Where the page goes for those rows, in place of listing them itself. Only for exactly the same
    # rows: the person goes there to check the amount that was pressed.
    opens: Opens | None = None


@dataclass(frozen=True)
class Figure:
    """One number, as the person reads it."""

    label: str
    value: str
    question: str  # the id of the question it came from: every number has one
    note: str = ""


@dataclass(frozen=True)
class Point:
    label: str
    size: Decimal  # how far along the scale it is drawn
    value: str  # the same, as the person reads it
    unfinished: bool = False  # still being added to, so not comparable with the others


@dataclass(frozen=True)
class Series:
    """The same thing over time, in order."""

    label: str
    points: Sequence[Point]
    question: str
    note: str = ""


@dataclass(frozen=True)
class Step:
    """One step of a `Past`."""

    label: str
    short: str  # under the column, where there is little room
    size: Decimal
    value: str  # the same, as the person reads it
    over: str  # and rounded, for over the column
    above: Decimal = Decimal(0)  # what is drawn on top, and counts for nothing in `size`
    above_value: str = ""
    unfinished: bool = False  # still being added to, so not comparable with the others
    opens: Opens | None = None  # pressing it opens this screen


@dataclass(frozen=True)
class Past:
    """The same thing over time, a column for each step, oldest first. A press on one opens it."""

    label: str
    steps: Sequence[Step]
    above: str  # what is drawn on top of a column, where a step has some
    question: str
    note: str = ""


@dataclass(frozen=True)
class Row:
    label: str
    size: Decimal  # the low end, when it is a range
    value: str  # the same, as the person reads it, with both ends when it is a range
    high: Decimal | None = None  # the most it could be, while that isn't settled
    question: str | None = None  # when this row has rows of its own to open
    details: Sequence[str] = ()  # what there is to know about it, a sentence each
    pick: str | None = None  # or a closer look at it, which `Picks` gives


@dataclass(frozen=True)
class Listing:
    """Parts beside each other, largest first or in whatever order the pack gives."""

    label: str
    rows: Sequence[Row]
    question: str
    note: str = ""


@dataclass(frozen=True)
class Line:
    """One thing over time, small. `note` is for a change the pack has tested, and is empty when
    there is nothing to say: the page adds no words of its own about a line's shape."""

    label: str
    points: Sequence[Point]
    question: str
    note: str = ""
    pick: str | None = None  # the pack's agent can look into it (`Inquirer`)
    first: str | None = None  # the question whose rows come to the first point
    last: str | None = None  # and to the last one


@dataclass(frozen=True)
class Lines:
    """Several lines under each other, each on its own scale."""

    label: str
    lines: Sequence[Line]
    note: str = ""
    action: str = ""  # what the button says that has the agent look into a line with a `pick`
    # For a table, with a line in each row between its first point and its last: what the names of
    # the lines are, the first point, the lines, and the last point.
    heads: tuple[str, str, str, str] | None = None


@dataclass(frozen=True)
class Span:
    low: Decimal
    high: Decimal


@dataclass(frozen=True)
class BuildupNames:
    """What the pack calls each part of the drawing. They finish a sentence, so no capitals but a
    name's own."""

    so_far: str
    usual: str
    spread: str
    ends: str


@dataclass(frozen=True)
class Buildup:
    """One total growing step by step, beside how earlier ones grew, and where it could end. All of
    it is on one scale, so the shapes can be compared."""

    label: str
    so_far: Sequence[Point]  # one for each step there has been
    usual: Sequence[Point]  # one for each step there will be
    spread: Sequence[Span]  # the lowest and highest of the earlier ones, at each of those steps
    ends: Sequence[Point]  # where it could end: the low end and the high end, or nothing
    marks: Sequence[Point]  # the lines of the scale, lowest first, from end to end
    names: BuildupNames
    question: str
    note: str = ""


@dataclass(frozen=True)
class QueueLink:
    """Where a letter settles what waits in the review queue, and where it is signed. A pack with no
    queue gets a link to Review with this label."""

    label: str


@dataclass(frozen=True)
class Notice:
    """One thing worth a second look, and one way to settle it. Settling it is a change like any
    other, so it names the pack's form that proposes it, and what to put in it."""

    label: str
    detail: str
    question: str
    action: str  # what the button says
    form: str
    values: Mapping[str, str]


@dataclass(frozen=True)
class Notices:
    label: str
    items: Sequence[Notice]
    note: str = ""


@dataclass(frozen=True)
class Answer:
    label: str  # what the button says
    values: Mapping[str, str]  # what goes into the form


@dataclass(frozen=True)
class Asking:
    """Something only the person knows, with every answer there is. Pressing one is the approval:
    the page has the pack's form propose that change, and approves it at once. So `detail` and the
    answers must say all that it does."""

    label: str  # the question
    detail: Sequence[str]  # what it is about, a sentence each
    question: str  # finds the rows it is about
    form: str
    answers: Sequence[Answer]
    note: str = ""


@dataclass(frozen=True)
class Difference:
    """One part of why two amounts differ."""

    label: str
    size: Decimal  # how long its bar is: never below 0, so the block says which way it went
    value: str  # the same, as the person reads it
    question: str
    details: Sequence[str] = ()  # what it was made of, a sentence each


@dataclass(frozen=True)
class Differences:
    """What made one amount differ from another, all in one direction. The parts that went the
    other way are a block of their own, so that no bar has to be read as a minus."""

    label: str
    items: Sequence[Difference]
    top: Decimal  # the length of a full bar, the same in blocks that are read together
    question: str  # what the amounts and the details were worked out from
    note: str = ""


@dataclass(frozen=True)
class Option:
    pick: str  # sent back when it is chosen
    label: str
    under: str = ""  # a heading for it and those after it, in a long list


@dataclass(frozen=True)
class Choice:
    """Things to take a closer look at, one at a time. Choosing one opens the screen that the pack
    gives for it (`Picks`), under this block. Nothing is asked about any of them before that."""

    label: str
    prompt: str  # names the list
    options: Sequence[Option]  # the first one is chosen to begin with
    action: str  # what the button says
    note: str = ""


@dataclass(frozen=True)
class Fact:
    """Words in a sentence that were worked out, and the question they came from. A number, a date
    or a name from the data is always one of these."""

    text: str
    question: str
    pick: str | None = None  # pressing it opens this closer look, which `Picks` gives
    rows: bool = False  # or the rows behind the question
    opens: Opens | None = None  # or another screen. With none of these, it can't be pressed


@dataclass(frozen=True)
class Way:
    """A button under a paragraph, that asks for a change to settle what it says. It names the
    pack's form that proposes it, and what to put in it."""

    label: str
    form: str
    values: Mapping[str, str]


@dataclass(frozen=True)
class Paragraph:
    """Sentences, for a page that is read and not scanned. Plain text holds the pack's own words
    and no digit, so that no number on the page lacks a question (see `screen_json`)."""

    said: Sequence[str | Fact]
    start: str = ""  # the first words, which stand out
    title: bool = False  # the one the page opens with
    ways: Sequence[Way] = ()  # only an owner sees them


@dataclass(frozen=True)
class Days:
    """Lets a person choose two days instead of an option. Choosing the option `pick` opens two
    date fields, and `pick` itself is never sent: the page sends `2026-12-01_2026-12-15`."""

    pick: str
    first: str  # what the fields hold to begin with, as YYYY-MM-DD
    last: str


@dataclass(frozen=True)
class Word:
    """One place in a sentence, filled from a list. With no options it is not shown, and `chosen` is
    still sent back."""

    name: str  # what the list is, for someone who hears the page
    before: str  # the plain words in front of it
    options: Sequence[Option]
    chosen: str  # the `pick` of one of its options
    # One step back and one step on from what is chosen, for a button on each side of the list of
    # `Filters`. They need not be in the list. None: there is nothing that way.
    earlier: Option | None = None
    later: Option | None = None
    days: Days | None = None  # only in `Filters`
    # Only in `Filters`: its few options stand beside each other as buttons, and not in a list.
    switch: bool = False
    # Only in `Filters`: one that few people need. It is behind a button, unless something else than
    # its first option is chosen: what narrows the rows is always in view.
    more: bool = False


@dataclass(frozen=True)
class Sentence:
    """A question whose words are lists. The page joins the chosen words with a full stop, and that
    is the `pick` of the screen that answers it (`Picks`). So there is no text to misread."""

    words: Sequence[Word]
    end: str = "?"

    def __post_init__(self) -> None:
        _check_words(self.words)


@dataclass(frozen=True)
class Filters:
    """Lists beside each other that narrow what the rest of the screen shows. They work as the words
    of a `Sentence` do, and look like the fields of a form: each list has its name above it."""

    words: Sequence[Word]

    def __post_init__(self) -> None:
        _check_words(self.words)


def _check_words(words: Sequence[Word]) -> None:
    picks = [word.chosen for word in words]
    picks += [option.pick for word in words for option in word.options]
    picks += [step.pick for word in words for step in (word.earlier, word.later) if step]
    if any("." in pick for pick in picks):
        raise ValueError("a word of a sentence has a full stop in what is sent back")
    for word in words:
        if word.options and word.chosen not in {option.pick for option in word.options}:
            raise ValueError(f"the word chosen for {word.name!r} is not in its list")
        if word.days and word.days.pick not in {option.pick for option in word.options}:
            raise ValueError(f"nothing in the list of {word.name!r} opens its days")


@dataclass(frozen=True)
class Edit:
    """Makes the cells of a column lists. Choosing another answer is the approval: the page has the
    form propose it, and approves it at once. So the list may offer only changes to that one row
    that its own words say in full, and that choosing the earlier answer takes back.

    The form gets the row's `value` in `rows`, the answer in `field`, and in `since` the answer that
    the person saw before. It must refuse if that is not how things stand any more."""

    form: str
    field: str
    options: Sequence[Option]
    blank: str = ""  # what the list says where nothing is chosen or suggested yet
    called: str = (
        ""  # what a saved answer is called, where the name of the column is no name for it
    )


@dataclass(frozen=True)
class Sort:
    """Makes the name of a column a button that puts all the rows in order of it, also those that
    are not on the page. Each is the whole `pick` that lists them so."""

    up: str
    down: str
    now: Literal["up", "down"] | None = None  # how the rows stand, if it is by this column


@dataclass(frozen=True)
class Column:
    label: str
    number: bool = False  # set to the right, so that the digits line up
    after: str = ""  # what follows an amount on a phone, where no heading says what it is
    edit: Edit | None = None  # only an owner gets the lists
    sort: Sort | None = None  # only in a `Sheet`
    # Where it goes on a phone. The name and the first amount are on the first line of a row. If any
    # column says `left` or `right`, a row has one more line with those two, and no labels.
    phone: Literal["labelled", "left", "right", "hidden"] = "labelled"


@dataclass(frozen=True)
class Aside:
    """What stands beside the words of a cell, small and quiet, and what those words stand on."""

    text: str = ""
    # guess: nobody and no rule said it, so it is asked. known: it follows from what a person did,
    # and waits to be signed. quiet: it is no answer that a person can choose.
    how: Literal["", "guess", "known", "quiet"] = ""
    pick: str | None = None  # the answer that is suggested. The list of the cell opens on it


@dataclass(frozen=True)
class Entry:
    """One row of a `Sheet`."""

    cells: Sequence[str]
    # What the pack needs to find this row again and to see that it is still as shown. The page
    # sends it back as it is, and doesn't read it. None: this row can't be ticked or edited.
    value: str | None = None
    # The `pick` that stands in each column with an `edit`, or None where this row has no list.
    # Empty: it has none at all.
    now: Sequence[str | None] = ()
    beside: Sequence[Aside | None] = ()  # one for each cell. Empty: no cell has any
    opens: str = ""  # the `pick` that opens this one beside the list, when its name is pressed
    rows: str = ""  # the question whose rows its first amount opens, right under it


@dataclass(frozen=True)
class SheetAction:
    """A change to all of the ticked rows. The page has the pack's form propose it, shows what the
    proposal says it would do, and approves it only when the person confirms. The form gets
    `values`, the `value` of each ticked row in `rows`, one to a line, and the answer to `field`."""

    label: str
    form: str
    values: Mapping[str, str]
    field: FormField | None = None
    # How many rows it takes. "none": it changes no row, such as one that adds a new one.
    ticks: Literal["some", "one", "none"] = "some"


@dataclass(frozen=True)
class Gather:
    """Which form says what can be done with the ticked rows (`Gathers`), and what it gets besides
    them."""

    form: str
    values: Mapping[str, str]


@dataclass(frozen=True)
class Sheet:
    """Rows to look through and tick. `entries` is all that the page shows, so a pack that has more
    must say so in `note`."""

    label: str
    columns: Sequence[Column]
    entries: Sequence[Entry]
    actions: Sequence[SheetAction]  # only an owner sees them
    question: str
    note: str = ""
    named: int = 0  # the column that says which row it is, for messages
    # The rows before and after these, when there are more than fit: the whole `pick` that lists
    # them, and which ones they are.
    before: Option | None = None
    after: Option | None = None
    find: bool = True  # a field that narrows these rows to the ones with some words
    # Names the rows whatever their order, and whichever of them are here. What is ticked stays
    # ticked while this is the same. Empty: it is another list each time.
    rows_of: str = ""
    no_model: str = ""  # shown when the page knows that there is no model to ask
    gather: Gather | None = None  # what the ticked rows have beside the list, in place of `actions`
    # What the columns come to, in a row under the others. One that is empty has no total. The last
    # one is what a phone says under the name, and is shown only there.
    total: Sequence[str] = ()
    goes: Goes | None = None  # a screen that does more with the same rows. Only an owner sees it

    def __post_init__(self) -> None:
        if self.total and len(self.total) != len(self.columns):
            raise ValueError("the row of totals has another number of cells than there are columns")
        if self.gather and self.actions:
            raise ValueError("ticked rows have what stands beside the list, or actions, not both")
        many = len(self.columns)
        for entry in self.entries:
            if entry.beside and len(entry.beside) != many:
                raise ValueError("a row says something beside another number of cells than it has")
            for column, aside in zip(self.columns, entry.beside, strict=False):
                picks = () if column.edit is None else [one.pick for one in column.edit.options]
                if aside and aside.pick is not None and aside.pick not in picks:
                    raise ValueError(f"{aside.pick!r} is not in the list of {column.label!r}")
        for entry in self.entries:
            if entry.now and (len(entry.now) != len(self.columns) or entry.value is None):
                raise ValueError("a row to edit needs a value, and an answer or None per column")
            for column, now in zip(self.columns, entry.now, strict=False):
                picks = () if column.edit is None else [one.pick for one in column.edit.options]
                if now is not None and now not in picks:
                    raise ValueError(f"{now!r} is not in the list of {column.label!r}")
        if any(len(entry.cells) != len(self.columns) for entry in self.entries):
            raise ValueError("a row of a sheet has another number of cells than it has columns")
        if any("\n" in (entry.value or "") for entry in self.entries):
            raise ValueError("what is sent back for a row must fit on one line")


@dataclass(frozen=True)
class Opened:
    """One row of a `Sheet`, open beside it. On a phone it takes the place of the list."""

    title: str
    value: str
    detail: str
    question: str
    # What it is filed under, and the list that changes it, as a row of a `Sheet` has one. With no
    # `edit` it can't be changed here, and `now` says what it is.
    label: str
    now: str
    aside: Aside | None
    row: str  # goes to the form in `rows`
    pick: str  # what stands in the list now
    edit: Edit | None
    parts: Sequence[tuple[str, str]]  # what it was divided into, each with its amount
    acts: Sequence[Act]  # only an owner sees them
    # A name for how it was written where it came from, and that. None: nothing wrote it.
    source: tuple[str, str] | None
    note: str
    close: Option  # the list with nothing open
    goes: Goes | None = None  # to what is in it


@dataclass(frozen=True)
class Adding:
    """Adds one more to what the page lists, at its end. If the form's change has an `undo`, it is
    saved on the press. Only an owner sees it."""

    label: str
    form: str
    fields: Sequence[FormField]
    does: str  # what the button says
    note: str  # what it changes, so that it is known before the press


@dataclass(frozen=True)
class Typing:
    """A box to type in, at the top of a screen that `Hears`. What is typed there opens the closer
    look that `Heard.pick` names: a change to check, or what the words were found in."""

    label: str
    placeholder: str
    action: str  # what the button says
    # The label for someone who can only look, and for whom the words are always looked for. Empty:
    # only an owner sees the box, because it is only for asking for a change.
    viewer: str = ""
    text: str = ""  # what the screen shows is what these words were found in
    clear: Option | None = None  # the same screen without them
    instead: Sequence[Option] = ()  # what else can be looked for, when nothing was found


@dataclass(frozen=True)
class Counted:
    """Words with a number in them, which the page knows and the pack doesn't. `many` has `{n}`
    where it goes. `one` is for a single one."""

    one: str
    many: str

    def __post_init__(self) -> None:
        if self.many.count("{n}") != 1:
            raise ValueError("the words for many need one {n}")


@dataclass(frozen=True)
class Sum:
    label: str
    now: Decimal


@dataclass(frozen=True)
class Effect:
    """What the ticked rows do to some totals. The page adds up `Candidate.adds`, so that it is
    right as soon as a row is ticked or unticked. The last total is the one of all the others."""

    label: str
    unit: str  # stands before each amount
    sums: Sequence[Sum]


@dataclass(frozen=True)
class Candidate:
    """A row that would change."""

    cells: Sequence[str]
    value: str  # goes to the form in `rows`, as the `value` of an `Entry`
    ticked: bool  # to begin with
    adds: Sequence[Decimal]  # to each total of the `Effect`, if this row changes
    later: str = ""  # the `value` that this row has on the screen once it is saved, to mark it


@dataclass(frozen=True)
class Saving:
    """What Save does. The page has the pack's `form` propose the change, from `values` and the
    ticked rows, and approves it at once: the rows, the change and its effect were all in view. So
    the form must refuse if a row is not as it was shown. `undo` is the form that proposes to take
    the whole change back. It gets the id of the proposal in `change`, and is approved the same
    way."""

    form: str
    values: Mapping[str, str]
    undo: str
    said: Counted  # once it is saved
    after: str  # the `pick` that the page then opens


@dataclass(frozen=True)
class Check:
    """A change to check: what was understood, as lists that can be corrected, the rows it finds,
    and what it does to them. Choosing another word opens the `pick` that all the words of `which`
    and then `change` make, as in a `Sentence`. Nothing is written before Save, and only the rows
    ticked then change."""

    title: Counted
    which: Sequence[Word]
    change: Sequence[Word]
    columns: Sequence[Column]
    entries: Sequence[Candidate]
    question: str  # finds the rows
    prompt: str = ""  # what the person has to do first, or why there is nothing here
    notes: Sequence[str] = ()  # what matched and is not listed, and why
    effect: Effect | None = None
    saving: Saving | None = None  # None: something must be chosen first

    def __post_init__(self) -> None:
        _check_words([*self.which, *self.change])
        sums = 0 if self.effect is None else len(self.effect.sums)
        for one in self.entries:
            if len(one.cells) != len(self.columns):
                raise ValueError("a row of a check has another number of cells than columns")
            if self.effect is not None and len(one.adds) != sums:
                raise ValueError("a row of a check needs an amount for each total")
            if "\n" in one.value or not one.value:
                raise ValueError("what is sent back for a row must fit on one line")


@dataclass(frozen=True)
class Mergeable:
    """One thing of a `Merging`."""

    name: str
    cells: Sequence[str]  # what there is to know about it
    size: Decimal  # what the page adds up for each group
    count: int  # the same, of what is in it
    counts: bool = True  # `size` is part of the pack's totals. If not, it is 0
    fixed: bool = False  # others can go into it, and it can't go into another


@dataclass(frozen=True)
class Merging:
    """Many things to put into fewer. The person says for each what it goes into, which is another
    one or a new name, or pastes a list of that. The page shows what it comes to, and adds up
    `size` and `count`. A press has the pack's `form` propose all of it: it gets `rows`, with a
    name, a tab and what it goes into on each line. The page shows what the proposal says, and
    approves it when the person confirms. `undo` is a form that `TakesBack` the newest one."""

    label: str
    things: Counted  # what these are: "1 category", "{n} categories"
    holds: Counted  # what `count` counts
    columns: Sequence[Column]
    entries: Sequence[Mergeable]
    size: str  # what `size` is, for the list of groups
    out: str  # stands for the size of a group that doesn't count
    starts: str  # before those that will count, and don't now: their size isn't in the group's
    stops: str  # before those that count now, and won't
    unit: str  # stands before each size
    example: str  # a line to paste
    form: str
    undo: str
    question: str

    def __post_init__(self) -> None:
        if any(len(one.cells) != len(self.columns) for one in self.entries):
            raise ValueError("a row to merge has another number of cells than there are columns")


@dataclass(frozen=True)
class Steps:
    """The parts of a screen that is gone through in order. Each option is the whole `pick` that
    opens a part. The page adds buttons to the part before and the part after."""

    label: str  # what these are steps of, for someone who hears the page
    options: Sequence[Option]
    chosen: str
    alone: bool = False  # opened by itself: the page shows no way to the others

    def __post_init__(self) -> None:
        if self.chosen not in {option.pick for option in self.options}:
            raise ValueError("the step that is open is not one of the steps")


@dataclass(frozen=True)
class Bar:
    """One column of `Columns`."""

    label: str
    short: str  # under the column, where there is little room
    parts: Sequence[Decimal]  # from the bottom up, one for each of `Columns.parts`
    value: str  # all of it, as the person reads it
    said: str  # a sentence about it, with every amount
    mark: Point | None = None  # an amount to hold it against, drawn as a line across it
    below: Decimal = Decimal(0)  # how far it goes under zero, as a positive size


@dataclass(frozen=True)
class Columns:
    """Columns beside each other, on one scale. It has zero in it, and goes below if one does."""

    label: str
    bars: Sequence[Bar]
    parts: Sequence[str]  # what each part of a column is
    mark: str  # what the lines across are, or nothing
    marks: Sequence[Point]  # the lines of the scale, lowest first. The last is the top
    question: str
    note: str = ""
    under: str = ""  # what a column under zero means
    sides: bool = False  # over and under zero are two kinds of thing, and `mark` is their sum

    def __post_init__(self) -> None:
        if any(bar.below for bar in self.bars) and not self.under:
            raise ValueError("a column goes under zero, and nothing says what that means")
        if any(len(bar.parts) != len(self.parts) for bar in self.bars):
            raise ValueError("a column has another number of parts than are named")


@dataclass(frozen=True)
class Branch:
    """One part of a `Flow`, and what it is made of."""

    label: str
    size: Decimal
    value: str
    parts: Sequence[Row] = ()
    rest: bool = False  # what is left when all the others are taken away


@dataclass(frozen=True)
class Flow:
    """One amount that divides into parts, and those into theirs. Bands show how much goes where,
    so nothing in it may be below zero. Exact amounts of every part belong in a list beside it."""

    label: str
    whole: Point
    branches: Sequence[Branch]
    question: str
    note: str = ""

    def __post_init__(self) -> None:
        sizes = [one.size for one in self.branches]
        sizes += [part.size for one in self.branches for part in one.parts]
        if any(size < 0 for size in sizes):
            raise ValueError("a band can't be narrower than nothing")


@dataclass(frozen=True)
class Swing:
    label: str
    size: Decimal  # below zero for less
    value: str
    detail: str  # both amounts, in words
    question: str


@dataclass(frozen=True)
class Swings:
    """Changes in both directions from one line in the middle."""

    label: str
    less: str  # what a bar to the left means
    more: str
    rows: Sequence[Swing]
    question: str
    note: str = ""
    turned: bool = (
        False  # less is what stands out, such as money left over: the colours change places
    )


@dataclass(frozen=True)
class Finding:
    """One thing that code found, and the step that shows it."""

    said: str
    question: str
    pick: str


@dataclass(frozen=True)
class Findings:
    label: str
    items: Sequence[Finding]
    action: str  # what the button beside each says
    note: str = ""


@dataclass(frozen=True)
class Seen:
    """One thing that stands out, and the rule that found it."""

    said: Sequence[str | Fact]
    detail: str
    rule: str


@dataclass(frozen=True)
class StandsOut:
    """What fixed rules found, the largest first, or `none` when they found nothing."""

    label: str
    items: Sequence[Seen]
    none: str
    note: str = ""


@dataclass(frozen=True)
class Inquiry:
    """Something that the pack's agent can look into (`Inquirer`), offered beside the figure that
    raises it. The page starts nothing before the person presses the button."""

    label: str  # what was seen
    about: "Paragraph"  # the fact behind it
    pick: str  # what is looked into
    action: str  # what the button says
    here: bool = False  # the steps and the answer stand right here, and not on a page of their own


# Two views that every pack comes with, for `Suggested.opens`. web/src/views.ts has the same names.
IMPORT_VIEW, REVIEW_VIEW = "files", "review"


@dataclass(frozen=True)
class Suggested:
    """One thing that is worth doing now."""

    id: str  # what it is about. The page keeps it hidden by this, until it is loaded again
    label: str
    about: Paragraph  # the fact behind it
    action: str = ""  # what the button says. Without one, it is done where it stands
    opens: str = ""  # the view to do it in: one of the two above, or a screen of the pack
    owner: bool = False  # only an owner can do it, so nobody else is asked to


@dataclass(frozen=True)
class Suggestions:
    """What is worth doing now, the most useful first. The page shows the first few, and the next
    one when one of those is hidden."""

    label: str
    items: Sequence[Suggested]
    state: Paragraph  # where things stand, also when there is nothing to do
    none: str  # what to say when there is nothing. Empty when that can't be told


@dataclass(frozen=True)
class Invite:
    """The way into the steps of a screen, from a page that has all of it at once."""

    label: str
    about: str
    said: str  # one of the questions that the steps ask
    pick: str  # the first step
    action: str  # what the button says


@dataclass(frozen=True)
class NamedThing:
    """Something that a person gave a name to, and what it comes to."""

    label: str
    value: str
    size: Decimal  # how long its bar is, against the others
    question: str | None  # pressing the amount opens its rows
    detail: str
    rename: Act  # opens its fields under it
    remove: Act


@dataclass(frozen=True)
class NamedThings:
    """Each of them, with a place to name another. Only an owner sees what changes one."""

    label: str
    items: Sequence[NamedThing]
    question: str
    add: Act


@dataclass(frozen=True)
class Prompts:
    """Questions for people to talk about. Nothing answers them."""

    label: str
    items: Sequence[str]


@dataclass(frozen=True)
class PlanRow:
    """One thing that gets an amount."""

    name: str
    heading: str
    before: Decimal | None  # the period before `now`, if there is one to look at
    now: Decimal
    starts: Sequence[Decimal]  # one for each of `Planning.starts`
    chosen: Decimal | None = None  # what a person set, in the plan that is saved
    question: str | None = None  # what `now` is made of


@dataclass(frozen=True)
class PlanGoal:
    name: str
    size: Decimal
    by: int  # which of `Planning.months`, from 1


@dataclass(frozen=True)
class PlanStart:
    """Where the amounts come from that nobody set."""

    label: str
    said: str  # a sentence about it, with no full stop: more can follow


@dataclass(frozen=True)
class PlanWords:
    """The pack's words around the sums. The page adds the amounts, and says nothing about whether
    a plan is a good one."""

    title: str  # before what the plan comes to, such as "The plan for 2027 spends"
    left: str  # after what is left, such as "of the money that comes in"
    short: str  # after what is missing
    none: str  # the title before there is a plan
    ask: str  # under that one: what it can start from


@dataclass(frozen=True)
class Planning:
    """Amounts for the next period beside those of this one. The person can change each, and the
    page only adds up. Nothing is sent until they press Save. Then `form` gets all of it, and the
    page approves its proposal when the person confirms. Two steps can show one plan: `goals` is
    the one where single amounts are chosen, and the page keeps what was typed between the two."""

    label: str
    goals: bool
    periods: tuple[str, str, str]  # what the one before, this one and the next are called
    thing: str  # what a row is, such as "category"
    rows: Sequence[PlanRow]
    starts: Sequence[PlanStart]  # the first one is used, and the last one is nothing at all
    into: str  # what comes in, against which all of it is held
    into_next: Decimal
    total: str  # what the sum of the rows is
    months: Sequence[str]
    unit: str  # stands before each amount
    form: str
    question: str
    words: PlanWords
    whole: str  # the `pick` of the step that has all of the plan, and saves it
    goal: PlanGoal | None = None
    was: str = ""  # names the saved plan, and is sent back
    note: str = ""
    each: Literal["month", "year"] = "year"  # how amounts are shown and typed. All here are a year
    into_now: Decimal | None = None  # what came in this period, to draw what was left of it
    aside: Point | None = None  # what is in this period and in no row

    def __post_init__(self) -> None:
        if any(len(row.starts) != len(self.starts) for row in self.rows) or not self.starts:
            raise ValueError("a row of a plan needs an amount for each way to start")


@dataclass(frozen=True)
class Held:
    """One thing in a `Side`. One with no `size` is only a line to fill in."""

    name: str
    size: Decimal | None
    value: str  # its size, as the person reads it
    before: Decimal | None  # a period ago
    gap: str = ""  # how much it differs from then, as the person reads it
    source: str = ""  # one of `Balance.sources`
    gap_percent: str = ""  # the same as a percent of then, or words where there is none


@dataclass(frozen=True)
class Side:
    key: str  # what the form gets for it
    label: str
    total: str
    add: str  # the button that adds a line
    rows: Sequence[Held]
    before: str = ""  # its total a period ago
    gap: str = ""
    gap_percent: str = ""


@dataclass(frozen=True)
class Balance:
    """Two lists of amounts for one day that people type, such as what they own and what they owe.
    The page shows what is saved, and a form for all of it. Nothing is sent until they press Save.
    Then `form` gets `values`, and in `rows` a line for each amount: the key of its side, its name,
    the amount and its source, with tabs between. The page approves the proposal when the person
    confirms. A line with no amount is not sent."""

    label: str  # what the amounts are, and of which day
    prompt: str
    sides: tuple[Side, Side]
    before: str  # what a period ago is called, or nothing if there are no amounts from then
    now: str
    sources: Sequence[str]  # where an amount can be from
    unit: str  # stands before each amount
    action: str  # opens the form
    save: str
    form: str
    values: Mapping[str, str]
    typed: bool  # there are amounts of that day. Without any, the form is open
    question: str
    past: Sequence[Point] = ()  # the first side less the second, each period, oldest first
    past_label: str = ""
    past_question: str = ""  # what `past` is made of
    note: str = ""


@dataclass(frozen=True)
class Pair:
    """A row of a `Beside`: an amount, the one it is set beside, and the difference."""

    label: str
    now: str
    usual: str
    gap: str  # with its sign, or a word when there is none
    size: Decimal  # the difference as a number, below zero for less
    question: str | None = None  # whose rows come to `now`
    part: Decimal = Decimal(0)  # how much of the whole it is, for a `Beside` that draws that


@dataclass(frozen=True)
class Beside:
    """Each part of a total beside the same part of another one, in one table. The rows add up to
    `whole`, so a part that is left out is refused here, and not found by a person."""

    label: str
    names: tuple[str, str, str, str]  # what each column holds
    rows: Sequence[Pair]  # the largest amount first
    whole: Pair
    question: str
    every: str  # the button that shows the rest, when there are more rows than fit
    note: str = ""
    # What stands before each amount of the third column on a phone, where that has no heading.
    # Empty: its name.
    before: str = ""
    # The heading of a column that draws each row's `part`. Then no column draws the difference, and
    # `whole` has no row: the headline says it. With no third and fourth name, nothing is beside it.
    part: str = ""

    def __post_init__(self) -> None:
        if sum((row.size for row in self.rows), Decimal(0)) != self.whole.size:
            raise ValueError("the differences don't add up to the one under them")


Block = (
    Figure
    | Series
    | Past
    | StandsOut
    | Listing
    | Lines
    | Buildup
    | Notices
    | Asking
    | Differences
    | Choice
    | QueueLink
    | Paragraph
    | Sentence
    | Filters
    | Sheet
    | Opened
    | Adding
    | Typing
    | Check
    | Merging
    | Steps
    | Columns
    | Flow
    | Swings
    | Findings
    | Inquiry
    | Suggestions
    | Prompts
    | Invite
    | NamedThings
    | Planning
    | Balance
    | Beside
)
BLOCK_NAMES: dict[type[Any], str] = {
    Figure: "figure",
    Series: "series",
    Past: "past",
    StandsOut: "stands_out",
    Listing: "listing",
    Lines: "lines",
    Buildup: "buildup",
    Notices: "notices",
    Asking: "asking",
    Differences: "differences",
    Choice: "choice",
    QueueLink: "queue_link",
    Paragraph: "paragraph",
    Sentence: "sentence",
    Filters: "filters",
    Sheet: "sheet",
    Opened: "opened",
    Adding: "adding",
    Typing: "typing",
    Check: "check",
    Merging: "merging",
    Steps: "steps",
    Columns: "columns",
    Flow: "flow",
    Swings: "swings",
    Findings: "findings",
    Inquiry: "inquiry",
    Suggestions: "suggestions",
    Prompts: "prompts",
    Invite: "invite",
    NamedThings: "named_things",
    Planning: "planning",
    Balance: "balance",
    Beside: "beside",
}


@dataclass(frozen=True)
class ScreenView:
    headline: str
    summary: str
    blocks: Sequence[Block]
    limits: Sequence[str] = ()  # what the figures leave out, always shown
    # Questions known only once the others were answered, such as one for each line of a list. They
    # are not run when the screen opens: only their rows can be asked for, through `Finds`.
    behind: Sequence[Question] = ()
    starts: bool = False  # there is nothing here yet, and adding a file is what changes that
    # In place of `summary` for someone who can only look, where that says how to change something.
    viewer: str = ""
    # The headline once more, with the numbers in it that can be pressed. Each `Fact` with a `pick`
    # opens the screen that `Picks` gives for it, in place of this one.
    title: Paragraph | None = None


# A question's result, or None if it could not be answered. None is never drawn as a zero.
Answers = Mapping[str, ToolResult | None]


class Screen(Protocol):
    """Figures from fixed questions. The harness runs the questions, as the pack's read role, and
    the pack turns the answers into words and blocks."""

    @property
    def name(self) -> str: ...
    @property
    def title(self) -> str: ...
    def questions(self) -> Sequence[Question]:
        """Raises ReadingUnavailable when the pack's own data can't be read."""
        ...

    def run(self, sql: str) -> ToolResult:
        """Run one question's SQL, as `Reader.run` does: as the pack's read role, through query
        isolation. Raises redoubt.tools.ToolError when the query fails."""
        ...

    def rows(self, sql: str) -> ToolResult:
        """The same for `rows_sql`, with more rows than an answer has."""
        ...

    def draw(self, answers: Answers) -> ScreenView: ...


@runtime_checkable
class Picks(Protocol):
    """A screen with something on it to look at more closely: a `Choice`, `Filters`, or a `Fact` or
    `Row` with a `pick`."""

    def picked(self, pick: str) -> Screen | None:
        """The closer look at one of its options, or None if there is no such option. `pick` comes
        from the browser, so it is only ever compared with what the pack knows."""
        ...


@runtime_checkable
class Finds(Protocol):
    """A screen whose view has questions `behind` it."""

    def find(self, question_id: str) -> Question | None:
        """The question with this id, without drawing the screen again, or None. The id comes from
        the browser, as `pick` does."""
        ...


@dataclass(frozen=True)
class Elsewhere:
    """Where typed words belong, when it is not here. The page offers to take them there."""

    screen: str  # the name of a screen that `Hears`, or "" for the place where questions are asked
    label: str


@dataclass(frozen=True)
class Heard:
    """What typed words came to, as lists: a sentence, or a change to check."""

    pick: str | None  # the sentence it filled in, or None if none comes close
    said: str = ""  # that sentence in words, for the trace
    note: str = ""  # what was assumed, or why it was declined
    # The sentence is only the nearest thing: what was typed is not answered, and `note` says why.
    declined: bool = False
    title: str = ""  # why it was declined, in a few words
    instead: Sequence[Option] = ()  # what may have been meant. `pick` is all the text to type then
    elsewhere: Elsewhere | None = None
    # Only the wording was the trouble, so the page may offer to have the local model read it.
    model: bool = False
    # The `pick` that looks for the words as they are. A page offers it beside anything else that
    # they may mean, and for someone who can only look it is all that the words can do.
    search: str | None = None
    opens: str = "Choose from lists"  # what the button for `pick` says, when it is declined
    # The typed words that each list was filled in from, by the list's name. A list that nothing was
    # said about has none.
    heard: Mapping[str, str] = field(default_factory=dict[str, str])
    final: bool = False  # it is declined, and must not be answered in another way either


@runtime_checkable
class Hears(Screen, Protocol):
    """A screen with lists that typed words can fill in: a `Sentence`, or a `Check`."""

    def hear(self, text: str) -> Heard:
        """No model may run here. Words that the lists have no place for are never dropped: then
        it is declined. Raises ReadingUnavailable when the pack's own data can't be read."""
        ...


@runtime_checkable
class Reads(Hears, Protocol):
    """A screen that can have the local model read what `hear` couldn't."""

    def read(
        self,
        text: str,
        conn: Connection,
        caller: "Caller",
        trace_root: Path,
        pack: "PackSpec",
        provider: ModelProvider,
        master_key: bytes,
    ) -> Heard:
        """The lists that the model says the words fill in, checked as typed words are. The model
        changes nothing and gets one try. Must not send the text to it unless `hear` says that it
        may."""
        ...


def screen_json(view: ScreenView, asked: Sequence[Question]) -> dict[str, Any]:
    """What the browser gets. Refuses a figure whose question was not asked: a number with no
    question behind it can't be checked, so it must not be shown."""
    known = {question.id for question in asked}
    blocks: list[dict[str, Any]] = []
    for block in view.blocks:
        if isinstance(block, Lines):
            ends = {end for line in block.lines for end in (line.first, line.last) if end}
            named = ends.union(line.question for line in block.lines)
        elif isinstance(block, StandsOut):
            named = set[str]().union(*(_named(Paragraph(item.said)) for item in block.items))
        elif isinstance(block, Notices | Findings):
            named = {item.question for item in block.items}
        elif isinstance(block, Swings):
            named = {block.question, *(row.question for row in block.rows)}
        elif isinstance(block, Differences):
            named = {block.question, *(item.question for item in block.items)}
        elif isinstance(block, Listing | Beside | Planning):
            named = {block.question, *(row.question for row in block.rows if row.question)}
        elif isinstance(block, Balance):
            named = {one for one in (block.question, block.past_question) if one}
        elif isinstance(block, Sheet):
            named = {block.question, *(entry.rows for entry in block.entries if entry.rows)}
        elif isinstance(block, NamedThings):
            named = {block.question, *(one.question for one in block.items if one.question)}
        elif isinstance(block, Paragraph):
            named = _named(block)
        elif isinstance(block, Inquiry):
            named = _named(block.about)
        elif isinstance(block, Suggestions):
            _named(Paragraph([block.none, *(item.action for item in block.items)]))
            named = _named(block.state).union(*(_named(item.about) for item in block.items))
        else:
            unasked = isinstance(
                block,
                QueueLink
                | Choice
                | Sentence
                | Filters
                | Typing
                | Steps
                | Prompts
                | Invite
                | Adding,
            )
            named = set[str]() if unasked else {block.question}
        if not named <= known:
            raise SurfaceError(f"the screen shows a figure for a question it did not ask: {block}")
        blocks.append({"type": BLOCK_NAMES[type(block)], **asdict(block, dict_factory=_numbers)})
    if view.title is not None and not _named(view.title) <= known:
        raise SurfaceError(f"the headline has a figure for a question it did not ask: {view.title}")
    return {
        "headline": view.headline,
        "title": None if view.title is None else asdict(view.title, dict_factory=_numbers),
        "summary": view.summary,
        "blocks": blocks,
        "limits": list(view.limits),
        "starts": view.starts,
    }


def _named(paragraph: Paragraph) -> set[str]:
    """The questions its facts came from. A number anywhere else in it is refused."""
    plain = [paragraph.start, *(piece for piece in paragraph.said if isinstance(piece, str))]
    if any(char.isdigit() for text in plain for char in text):
        raise SurfaceError(f"a sentence holds a number that names no question: {paragraph}")
    return {piece.question for piece in paragraph.said if isinstance(piece, Fact)}


def _numbers(fields: list[tuple[str, Any]]) -> dict[str, Any]:
    """Sizes as plain numbers. They set how long a bar is, where `value` holds the exact text, or
    are money in cents and dollars, which the page rounds to whole cents before it adds them up."""

    def plain(value: Any) -> Any:
        if isinstance(value, Decimal):
            return float(value)
        if isinstance(value, tuple):
            return tuple(plain(one) for one in value)  # pyright: ignore[reportUnknownVariableType]
        if isinstance(value, list):
            return [plain(one) for one in value]  # pyright: ignore[reportUnknownVariableType]
        return value

    return {name: plain(value) for name, value in fields}


# --- a question that an agent looks into ---


@dataclass(frozen=True)
class LookedAt:
    """One check that ran. Code did it, and wrote both sentences."""

    check: str
    found: str
    chosen: bool  # the agent chose to run it. False: it always runs
    guess: bool = False  # `found` is the agent's own judgement, which code only added up


@dataclass(frozen=True)
class Cause:
    said: str
    size: Decimal
    value: str  # the same, as the person reads it
    guess: bool = False  # the agent's own judgement, which no rule checked
    rows: Sequence[str] = ()  # what it rests on


@dataclass(frozen=True)
class Found:
    """What came of it. The sizes of the causes and of `left` make up the whole bar."""

    run_id: UUID
    headline: str
    causes: Sequence[Cause]
    left: Cause  # what nothing found explains. Always shown
    sums: Sequence[tuple[str, str]]  # what else it takes to add up to the total, which is last
    by_agent: bool
    basis: str = ""  # how the amounts were worked out
    note: str = ""  # why the agent didn't choose, when it didn't
    tried: UUID | None = None  # the agent's own run, when it did not finish
    rest: Sequence[Cause] = ()  # what `left` is made of. Their sizes add up to it
    summary: str = ""  # the figure that the causes explain, in a sentence
    covers: Sequence[str] = ()  # the periods it is about, by the pack's own names for them


@dataclass(frozen=True)
class Told:
    """The answer to a question that follows an analysis. Code wrote and worked out all of it."""

    run_id: UUID
    said: str
    lines: Sequence[tuple[str, str]]  # what stands behind it: a name, and an amount
    read: str  # how the question was understood, so that a person can see a wrong reading
    by_agent: bool  # a model read the question. False: rules did
    kept: Any = None  # the pack's own, for the question after this one. The page never gets it


def told_json(told: Told) -> dict[str, Any]:
    return {
        "run_id": str(told.run_id),
        "said": told.said,
        "lines": [list(line) for line in told.lines],
        "read": told.read,
        "by_agent": told.by_agent,
    }


class Inquirer(Protocol):
    """The pack's agent for questions that take several looks. The page shows each check as it is
    done, and marks what the agent chose apart from what code worked out."""

    @property
    def title(self) -> str: ...
    @property
    def about(self) -> str: ...
    @property
    def checks(self) -> Sequence[tuple[str, str]]:
        """What it can choose from: a name, and what it finds."""
        ...

    @property
    def suite(self) -> str:
        """The suite of `redoubt evals` that measures it."""
        ...

    def asks(self, pick: str) -> str | None:
        """The question that `pick` stands for, or None if there is none. `pick` comes from the
        browser, so it is only ever compared with what the pack knows."""
        ...

    def ways(self, pick: str) -> Sequence[Option]:
        """Every way to ask about the same thing, `pick` among them, the usual one first. None if
        there is one way only."""
        ...

    def opens(self, pick: str) -> Opens | None:
        """One of the pack's screens that has this question on it, with an `Inquiry` that stands
        there (`here`). None: it is shown on a page of its own."""
        ...

    def hears(self, text: str) -> str | None:
        """The `pick` for typed words, or None if this is not its question. No model may run, and
        a word that the question has no place for makes it None."""
        ...

    def look_into(
        self,
        pick: str,
        conn: Connection,
        caller: "Caller",
        trace_root: Path,
        pack: "PackSpec",
        provider: ModelProvider | None,
        master_key: bytes,
        tell: Callable[[Sequence[LookedAt]], None],
        stopped: Callable[[], bool],
    ) -> Found | None:
        """Changes nothing. `tell` gets every check so far, each time there is one more. With no
        `provider` there is no model, and code does what it can. None: it was stopped. Raises
        SurfaceError if it can't be looked into."""
        ...

    def suggests(self, pick: str) -> Sequence[str]:
        """Questions that can follow that analysis. Each is one that rules can read."""
        ...

    def follow(
        self,
        pick: str,
        about: Found,
        earlier: Sequence[Told],
        text: str,
        conn: Connection,
        caller: "Caller",
        trace_root: Path,
        pack: "PackSpec",
        provider: ModelProvider | None,
        master_key: bytes,
        stopped: Callable[[], bool],
    ) -> Told | None:
        """Answer a typed question about an analysis, with the ones before it in mind. Changes
        nothing. A model is asked only when rules can't read it. None: it was stopped. Raises
        SurfaceError if it can't be answered."""
        ...


def found_json(found: Found) -> dict[str, Any]:
    ids = {"run_id": str(found.run_id), "tried": str(found.tried) if found.tried else None}
    return {**asdict(found, dict_factory=_numbers), **ids}


# --- the agent's own record ---


@dataclass(frozen=True)
class Tally:
    """What people decided about one month's suggestions from one source."""

    month: str  # as the person reads it, with its year
    kept: int
    changed: int  # another choice was made instead, then or since
    dropped: int  # rejected, with no choice made


@dataclass(frozen=True)
class Source:
    """One way suggestions are made. Each is counted apart: a rule a person approved and a model's
    guess are not the same skill."""

    label: str
    months: Sequence[Tally]  # oldest first


@dataclass(frozen=True)
class Taught:
    """Something a person taught the agent. Taking it back is a change like any other, so it names
    the pack's form that proposes it, and what to put in it."""

    label: str
    detail: str
    form: str
    values: Mapping[str, str]
    under: str = ""  # a heading for it and those after it, in a long list


@dataclass(frozen=True)
class Record:
    sources: Sequence[Source] = ()
    taught: Sequence[Taught] = ()
    limits: Sequence[tuple[str, str]] = ()  # what the pack adds to the harness's own


class TrackRecord(Protocol):
    def read(self, conn: Connection) -> Record:
        """Counted from what is stored now. Reads only."""
        ...


# --- since the person last looked ---


@dataclass(frozen=True)
class Happened:
    label: str
    detail: str


class News(Protocol):
    def since(
        self, conn: Connection, member: UUID, seen: datetime, started: datetime
    ) -> Sequence[Happened]:
        """What changed after `seen`, for this member, in the pack's words. `started` is when this
        visit began: what they did since then is not news to them. Reads only."""
        ...


@dataclass(frozen=True)
class Need:
    """Some things that wait for a person."""

    count: int
    said: str  # what they are, in a whole sentence with the number in it


class Needs(Protocol):
    def now(self) -> Sequence[Need] | None:
        """What waits in the pack's own data. The changes that wait for approval are not in it: the
        harness counts them. None when it can't be told, and never an empty list for that."""
        ...


# --- all of it ---


@dataclass(frozen=True)
class Wording:
    """What the pack calls things, where the page has to name them. The defaults name nothing."""

    example: str = "What would you like to know?"  # in the empty question box
    item: str = "item"  # one thing in the review queue
    group: str = "group"  # what a group of them has in common
    choice: str = "choice"  # what one of them gets there
    guarded: str = "choice or rule"  # "No ... changes without approval"
    detail: str = "detail"  # one row under a reason that the pack's agent gives
    guess: str = "Its own guess."  # beside a `Cause` that is a guess
    ask: str = "Ask a question"  # above the empty question box
    examples: Sequence[str] = ()  # a few more questions that it can answer
    taught: str = "A rule does the same thing each time."  # what its rules are, in a sentence


@dataclass(frozen=True)
class ColumnName:
    """What a column of an answer is called on the page. Its name in the query is for the query."""

    label: str
    unit: str = ""  # before an amount, such as "$". The page writes it only before one with cents
    # Under the rows behind a number, this column is added up, so that a person can see that they
    # come to that number.
    adds: bool = False


@dataclass(frozen=True)
class Tab:
    """The way to one of the pack's `screens`, from one of the frame's own places. A place
    with several gets a row of tabs, in this order. See docs/adr/0110-a-screen-has-a-place.md."""

    place: Literal["items", "back", "plan"]
    screen: str  # its name
    title: str  # short: it stands in a row, or names the place for `items`
    # When a place gets only some steps of a screen: words of a `pick`, between dots. The page opens
    # the first of them, so the screen's `picked` has to know it alone.
    parts: tuple[str, ...] = ()


@dataclass(frozen=True)
class PackSurface:
    # What the page and the browser's tab call the app, and which colors it has. An app picks them
    # and can't bring its own. See docs/adr/0147-a-name-and-a-theme-for-each-app.md.
    called: str = "Redoubt"
    theme: Theme = "aubergine"
    # A page of sentences that says what matters now. It opens the app, and `screens` come with it,
    # closed until the person opens one. See docs/adr/0048-a-page-of-sentences.md.
    letter: Screen | None = None
    # Beside the letter: a question to change word by word. Its screen draws a `Sentence`.
    asking: Screen | None = None
    # What To do shows beside the queue: `Notices` to settle, and `Suggestions` that nobody has to.
    to_do: Screen | None = None
    queue: ReviewQueue | None = None
    forms: Sequence[Form] = ()
    importer: FileImporter | None = None
    starting: Starting | None = None
    screens: Sequence[Screen] = ()
    # Screens for arranging what the others show. The way to them is under Settings.
    setup: Sequence[Screen] = ()
    # Those of `setup` that have no tab, each with the one that has a way to it (`Goes`).
    within: Mapping[str, str] = field(default_factory=dict[str, str])
    # The `forms` that teach it something, by name. They stand at the end of its rules.
    teaches: Sequence[str] = ()
    # Where each of `screens` belongs. With none, each is a place of its own.
    tabs: Sequence[Tab] = ()
    record: TrackRecord | None = None
    inquirer: Inquirer | None = None
    # False: the page has no place to ask about an answer of `inquirer`, and `follow` is not called.
    follow_ups: bool = True
    news: News | None = None
    needs: Needs | None = None
    # The kinds of change that settle what is counted, to say who settled the last of it.
    settles: Sequence[str] = ()
    wording: Wording = Wording()
    # By their name in a query. One that is not here is shown as it came.
    columns: Mapping[str, ColumnName] = field(default_factory=dict[str, ColumnName])
    # Where words belong that were typed as a question and are none, or None. No model may run.
    elsewhere: Callable[[str], Elsewhere | None] | None = None

    def __post_init__(self) -> None:
        if self.theme not in THEMES:
            raise ValueError(f"the page has no theme {self.theme!r}. It has {', '.join(THEMES)}")
        if self.called != self.called.strip() or not self.called.isprintable():
            raise ValueError("the name of an app has to be plain words on one line")
        if not 0 < len(self.called) <= MAX_CALLED:
            raise ValueError(f"the name of an app has 1 to {MAX_CALLED} letters")
        names = [screen.name for screen in self.every_screen()]
        if len(set(names)) != len(names):
            raise ValueError("two screens of a pack have the same name")
        if self.tabs and {tab.screen for tab in self.tabs} != {s.name for s in self.screens}:
            raise ValueError("a screen of a pack has no place, or a place has no such screen")
        settings = {screen.name for screen in self.setup}
        if not {*self.within, *self.within.values()} <= settings or (
            {*self.within} & {*self.within.values()}
        ):
            raise ValueError("a screen without a tab has no way to it under Settings")
        if not {*self.teaches} <= {form.name for form in self.forms}:
            raise ValueError("what teaches it something is no form of the pack")
        ways = [(tab.screen, part) for tab in self.tabs for part in tab.parts or ("",)]
        if len(set(ways)) != len(ways):
            raise ValueError("two tabs open the same thing")

    def every_screen(self) -> Sequence[Screen]:
        beside = (self.letter, self.asking, self.to_do)
        return (*(screen for screen in beside if screen is not None), *self.screens, *self.setup)
