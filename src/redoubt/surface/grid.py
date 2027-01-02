"""The block of a screen where a person puts rows in order and edits them in place."""

from collections.abc import Sequence
from dataclasses import dataclass

from redoubt.surface.figures import Opens
from redoubt.surface.forms import FormField
from redoubt.surface.sheets import Adding


@dataclass(frozen=True)
class GridColumn:
    name: str  # of the `GridCell` of each row that stands in it
    label: str
    about: str = ""  # a few words under the label, always shown
    means: str = ""  # all of it, behind "What the columns mean"
    amount: bool = False  # it stands at the right
    # A row is a card on a narrow screen, with its fields in the opened row. This one is on the card
    on_card: bool = False


@dataclass(frozen=True)
class GridCell:
    """One thing about a row. If `edits`, the grid's `edits` form gets the row, this name and what
    was typed or chosen."""

    name: str
    value: str
    label: str = ""  # in an opened row, where no column says it
    note: str = ""  # under it
    edits: bool = False
    options: tuple[str, ...] = ()  # empty: free text
    long: bool = False  # more than a line
    example: str = ""  # in an empty field


@dataclass(frozen=True)
class GridRow:
    id: str  # what the forms get as `row`
    name: str
    note: str = ""
    group: str = ""  # the label of its `GridGroup`
    cells: Sequence[GridCell] = ()  # one for a column, in any order
    more: Sequence[GridCell] = ()  # what opening the row shows. Empty: it doesn't open
    said: Sequence[tuple[str, str]] = ()  # (heading, line) under those, which can't be changed
    line: str = ""  # the cells in one line, for a narrow screen
    kind: str = ""  # one of `Grid.kinds`
    later: bool = False  # left out until the person asks for these
    removable: bool = False  # opening it shows the grid's `removes`
    # Those of `Grid.forms` that opening it offers, for what takes more than one answer
    forms: Sequence[str] = ()
    ways: Sequence[tuple[str, Opens]] = ()  # other screens about it, each in words for the button
    # Where a query finds it, such as "home.jobs, id 3". The chat is told when it is asked about it
    record: str = ""


@dataclass(frozen=True)
class GridGroup:
    label: str  # what a person chooses to put a row in it
    about: str = ""
    note: str = ""  # such as a sum
    note_later: str = ""  # the same, once the rows that are for later are shown too
    # Its heading, after the number of its rows, for one and for more. Empty: the label, and then
    # the number.
    counted: tuple[str, str] = ("", "")
    waits: bool = False  # its rows wait for a choice, which is then one press for each


@dataclass(frozen=True)
class Together:
    """One change to all the rows that a person ticks, saved on the press and with one Undo. The
    form gets `rows`, their ids with one to a line, and `field` and `value`."""

    form: str
    fields: Sequence[FormField]  # what can be changed, each with its options

    def __post_init__(self) -> None:
        if not self.fields:
            raise ValueError("rows that can be ticked need something to change")


@dataclass(frozen=True)
class Grid:
    """Rows in groups that a person puts in order. Two on one screen are two tabs.

    A form gets `row`, the id of a row. `edits` also gets `field` and `value`, and `was`, the value
    that the person saw, to refuse to write over a change that they didn't see. `places` gets
    `group`, the label of a group, and `before`, the id of the row to stand before, or nothing for
    the end. Each form's change needs an `undo`, because what is changed here is saved at once.
    Someone who may only look sees the same rows as text."""

    label: str
    questions: tuple[str, ...]  # that the rows came from
    columns: Sequence[GridColumn]  # the first is the row's name. One with the name `group` moves it
    rows: Sequence[GridRow]
    groups: Sequence[GridGroup] = ()  # empty: one list, whose order can't be changed
    none: str = ""  # what it says with no rows
    find: str = ""  # the label of the field that finds a row, or "" for none
    kinds: Sequence[tuple[str, str]] = ()  # (kind, "Only repairs") to show rows of one kind
    every_kind: str = ""  # what shows all of them, such as "All work"
    later: tuple[str, str] = ("", "")  # after the number of rows left out, for one and for more
    edits: str = ""  # forms
    places: str = ""
    ends: str = ""  # a press on a row that takes it off this list, and its words
    ends_label: str = ""
    removes: str = ""  # a press in an opened row that takes it out for good, and its words
    removes_label: str = ""
    adding: Adding | None = None
    # What else is added from the same place, each with a button of its own. It may become no row,
    # such as a note about something.
    also: Sequence[Adding] = ()
    # What an opened row can offer. The form also gets `row`. It is saved on the press, with Undo.
    forms: Sequence[Adding] = ()
    together: Together | None = None  # a tick box on each row, to change several at once
