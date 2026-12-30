"""Blocks of a screen that compare and suggest."""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from redoubt.surface.figures import Option, Paragraph, Point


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
