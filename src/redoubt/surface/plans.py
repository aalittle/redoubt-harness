"""Blocks of a screen that compare, suggest and plan."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from redoubt.surface.figures import Fact, Option, Paragraph, Point, Row
from redoubt.surface.forms import Act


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
