"""Blocks of a screen for its rows: tables, and what can be done with the rows."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from redoubt.surface.figures import Goes, Option, Word, check_words
from redoubt.surface.forms import Act, FormField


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
        check_words([*self.which, *self.change])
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
