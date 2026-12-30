"""Blocks of a screen: figures, lists, sentences and choices."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from redoubt.reading import Reading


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
        check_words(self.words)


@dataclass(frozen=True)
class Filters:
    """Lists beside each other that narrow what the rest of the screen shows. They work as the words
    of a `Sentence` do, and look like the fields of a form: each list has its name above it."""

    words: Sequence[Word]

    def __post_init__(self) -> None:
        check_words(self.words)


def check_words(words: Sequence[Word]) -> None:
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
