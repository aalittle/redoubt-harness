"""Blocks of a screen: figures, lists, sentences and filters."""

import re
from base64 import urlsafe_b64decode, urlsafe_b64encode
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from unicodedata import category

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
    under: Decimal = Decimal(0)  # a column of its own under zero, for the other side of `size`
    under_value: str = ""
    line: Decimal | None = None  # drawn across the column, on the same scale. It can be below zero
    line_value: str = ""
    line_over: str = ""  # and rounded, on the line itself. Only where a page has few steps


@dataclass(frozen=True)
class Past:
    """The same thing over time, a column for each step, oldest first. A press on one opens it."""

    label: str
    steps: Sequence[Step]
    above: str  # what is drawn on top of a column, where a step has some
    question: str
    note: str = ""
    columns: str = ""  # what a column is. Needed beside either of the next two
    under: str = ""  # what is drawn under zero, where a step has some
    line: str = ""  # what the line is

    def __post_init__(self) -> None:
        if any(step.under < 0 for step in self.steps):
            raise ValueError(f"what is under zero is given as its size: {self.label}")
        if any(
            (step.under and not step.under_value) or (step.line is not None and not step.line_value)
            for step in self.steps
        ):
            raise ValueError(f"what is drawn needs its amount as text too: {self.label}")
        for name, has in (
            (self.under, any(step.under or step.under_value for step in self.steps)),
            (self.line, any(step.line is not None for step in self.steps)),
        ):
            if has and not (name and self.columns):
                raise ValueError(f"a drawing of two things has to name both: {self.label}")


@dataclass(frozen=True)
class Row:
    label: str
    size: Decimal  # the low end, when it is a range
    value: str  # the same, as the person reads it, with both ends when it is a range
    high: Decimal | None = None  # the most it could be, while that isn't settled
    question: str | None = None  # when this row has rows of its own to open
    details: Sequence[str] = ()  # what there is to know about it, a sentence each
    # Or a closer look at it, which `Picks` gives. It comes before `question`.
    pick: str | None = None


@dataclass(frozen=True)
class Branch:
    """One part of a `Flow`, and what it is made of."""

    label: str
    size: Decimal
    value: str  # the same, as the person reads it
    parts: Sequence[Row] = ()  # they come to `size`. Only their label, size and value are drawn
    rest: bool = False  # what is left when all the others are taken away


@dataclass(frozen=True)
class Flow:
    """One amount that divides into parts, and those into theirs. A band is as thick as its amount.
    So nothing in it is below zero, and the parts come to the whole. Seven or fewer can be told
    apart: put the small ones together. No parts at all means that there is nothing to draw."""

    label: str
    whole: str  # what is divided, such as "Hours in all"
    size: Decimal
    value: str
    branches: Sequence[Branch]
    question: str
    note: str = ""

    def __post_init__(self) -> None:
        sizes = [one.size for one in self.branches]
        inside = [part.size for one in self.branches for part in one.parts]
        if any(size < 0 for size in (self.size, *sizes, *inside)):
            raise ValueError(f"a band can't be thinner than nothing: {self.label}")
        if sum(sizes, Decimal(0)) != self.size:
            raise ValueError(f"the parts don't come to the whole: {self.label}")
        for one in self.branches:
            if one.parts and sum((part.size for part in one.parts), Decimal(0)) != one.size:
                raise ValueError(f"the parts don't come to the whole: {self.label}, {one.label}")


@dataclass(frozen=True)
class Bar:
    """One whole of `Bars`. Only the label, size, value and `rest` of its parts are used."""

    label: str
    value: str  # what stands at its end, such as "40 hours planned"
    parts: Sequence[Branch]


COLORS = 8  # that can be told apart. What is left over has one of its own


@dataclass(frozen=True)
class Bars:
    """A few wholes beside each other on one scale, each divided into its parts. A part with the
    same label has the same color in every bar, in the order that the labels first come."""

    label: str
    bars: Sequence[Bar]
    question: str
    note: str = ""

    def __post_init__(self) -> None:
        for bar in self.bars:
            labels = [part.label for part in bar.parts]
            if len(labels) != len(set(labels)):
                raise ValueError(f"two parts have the same name: {self.label}, {bar.label}")
        parts = [part for bar in self.bars for part in bar.parts]
        if any(part.size < 0 for part in parts):
            raise ValueError(f"a part can't be less than nothing: {self.label}")
        if len({part.label for part in parts if not part.rest}) > COLORS:
            raise ValueError(f"too many parts to tell apart, so put some together: {self.label}")


@dataclass(frozen=True)
class Listing:
    """Parts beside each other, largest first or in whatever order the pack gives."""

    label: str
    rows: Sequence[Row]
    question: str
    note: str = ""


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
class Option:
    pick: str  # sent back when it is chosen
    label: str
    under: str = ""  # a heading for it and those after it, in a long list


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


LONGEST_TYPED = 100  # characters, in a field of `Filters`
_UNSEEN = {"Cc", "Cf", "Co", "Cs", "Zl", "Zp"}  # controls, line ends and others that show nothing


def typed_part(text: str) -> str:
    """What was typed, as one part of a `pick`, whose parts are held apart by full stops."""
    return urlsafe_b64encode(text.encode()).decode().rstrip("=")


def typed_in(part: str) -> str | None:
    """What was typed, or None if the page can't have sent this part. It is a person's own text:
    only ever compare it with something, or show it."""
    if re.fullmatch("[A-Za-z0-9_-]*", part) is None:
        return None
    try:
        text = urlsafe_b64decode(part + "=" * (-len(part) % 4)).decode()
    except ValueError:  # it is no base64, or no text
        return None
    # Not `isprintable`: a browser can know letters that this Python's tables don't have yet.
    seen = not any(category(one) in _UNSEEN for one in text)
    fits = seen and text == " ".join(text.split()) and len(text) <= LONGEST_TYPED
    return text if fits and typed_part(text) == part else None


@dataclass(frozen=True)
class Word:
    """One list of `Filters`. With no options it is not shown, and `chosen` is
    still sent back. With a `text` it is a field to type in, and has no options."""

    name: str  # what the list is
    options: Sequence[Option]
    chosen: str  # the `pick` of one of its options, or the `typed_part` of `text`
    text: str | None = None  # what was typed. Empty: a field with nothing in it yet
    example: str = ""  # in an empty field


def typed(name: str, text: str = "", example: str = "") -> Word:
    """A field of `Filters`, with what was typed in it."""
    return Word(name, (), typed_part(text), text, example)


@dataclass(frozen=True)
class Filters:
    """Lists beside each other that narrow what the rest of the screen shows. Each has its name
    above it, like the fields of a form. Choosing from one opens what `Picks` gives for the `chosen`
    of all of them, with a full stop between."""

    words: Sequence[Word]

    def __post_init__(self) -> None:
        check_words(self.words)


def check_words(words: Sequence[Word]) -> None:
    picks = [word.chosen for word in words]
    picks += [option.pick for word in words for option in word.options]
    if any("." in pick for pick in picks):
        raise ValueError("a filter has a full stop in what is sent back")
    for word in words:
        if word.text is not None and (word.options or typed_in(word.chosen) != word.text):
            raise ValueError(f"{word.name!r} is a field, and doesn't send back what is in it")
        if word.options and word.chosen not in {option.pick for option in word.options}:
            raise ValueError(f"what is chosen for {word.name!r} is not in its list")
