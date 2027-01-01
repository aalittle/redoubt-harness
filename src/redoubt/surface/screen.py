"""A screen: its blocks, and how it reaches the browser."""

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from redoubt.surface.base import SurfaceError
from redoubt.surface.figures import (
    Bars,
    Fact,
    Figure,
    Filters,
    Flow,
    Listing,
    Notices,
    Paragraph,
    Past,
    Question,
)
from redoubt.surface.grid import Grid
from redoubt.surface.plans import (
    Inquiry,
    Suggestions,
)
from redoubt.surface.sheets import Adding
from redoubt.tools import ToolResult

if TYPE_CHECKING:  # agents.py imports this package
    pass

Block = (
    Figure
    | Past
    | Flow
    | Bars
    | Listing
    | Notices
    | Paragraph
    | Filters
    | Adding
    | Inquiry
    | Suggestions
    | Grid
)


BLOCK_NAMES: dict[type[Any], str] = {
    Figure: "figure",
    Past: "past",
    Flow: "flow",
    Bars: "bars",
    Listing: "listing",
    Notices: "notices",
    Paragraph: "paragraph",
    Filters: "filters",
    Adding: "adding",
    Inquiry: "inquiry",
    Suggestions: "suggestions",
    Grid: "grid",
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
    """A screen with something on it to look at more closely: `Filters`, or a `Fact` or `Row` with a
    `pick`."""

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


# What the page of sentences draws, `PackSurface.letter`. See `Part` in web/src/Letter.tsx.
ON_LETTER = (Paragraph, Listing, Past, Inquiry)


def screen_json(
    view: ScreenView, asked: Sequence[Question], *, letter: bool = False
) -> dict[str, Any]:
    """What the browser gets. Refuses a figure whose question was not asked: a number with no
    question behind it can't be checked, so it must not be shown. Refuses also a block that the page
    of sentences has no way to draw, which would be missing without a word."""
    known = {question.id for question in asked}
    if letter and (lost := [b for b in view.blocks if not isinstance(b, ON_LETTER)]):
        names = ", ".join(sorted({type(block).__name__ for block in lost}))
        raise SurfaceError(f"the page of sentences can't draw: {names}")
    blocks: list[dict[str, Any]] = []
    for block in view.blocks:
        if isinstance(block, Notices):
            named = {item.question for item in block.items}
        elif isinstance(block, Listing):
            named = {block.question, *(row.question for row in block.rows if row.question)}
        elif isinstance(block, Paragraph):
            named = _named(block)
        elif isinstance(block, Inquiry):
            named = _named(block.about)
        elif isinstance(block, Suggestions):
            _named(Paragraph([block.none, *(item.action for item in block.items)]))
            named = _named(block.state).union(*(_named(item.about) for item in block.items))
        elif isinstance(block, Grid):
            _fits(block)
            named = set(block.questions)
        elif isinstance(block, Filters | Adding):
            named = set[str]()  # no figure in them
        else:
            named = {block.question}
        if not named <= known:
            raise SurfaceError(f"the screen shows a figure for a question it did not ask: {block}")
        blocks.append(
            {"type": BLOCK_NAMES[type(block)], **asdict(block, dict_factory=plain_numbers)}
        )
    if view.title is not None and not _named(view.title) <= known:
        raise SurfaceError(f"the headline has a figure for a question it did not ask: {view.title}")
    if view.title is not None and (view.title.start or view.title.ways):
        raise SurfaceError("a headline has no first words and no buttons: put them in a paragraph")
    return {
        "headline": view.headline,
        "title": None if view.title is None else asdict(view.title, dict_factory=plain_numbers),
        "summary": view.summary,
        "blocks": blocks,
        "limits": list(view.limits),
        "starts": view.starts,
    }


def _fits(grid: Grid) -> None:
    """Refuses a grid that the page would draw with a row missing, or a choice that goes nowhere."""
    ids, groups = [row.id for row in grid.rows], {group.label for group in grid.groups}
    if len(ids) != len(set(ids)):
        raise SurfaceError(f"two rows have the same id: {grid.label}")
    if lost := [row.id for row in grid.rows if groups and row.group not in groups]:
        raise SurfaceError(f"these rows are in no group: {', '.join(lost)}")
    forms = {one.form for one in grid.forms}
    if lost := [row.id for row in grid.rows if not forms.issuperset(row.forms)]:
        raise SurfaceError(f"rows offer a form that the grid doesn't have: {', '.join(lost)}")
    if not grid.questions:
        raise SurfaceError(f"the rows name no question: {grid.label}")


def _named(paragraph: Paragraph) -> set[str]:
    """The questions its facts came from. A number anywhere else in it is refused."""
    plain = [paragraph.start, *(piece for piece in paragraph.said if isinstance(piece, str))]
    if any(char.isdigit() for text in plain for char in text):
        raise SurfaceError(f"a sentence holds a number that names no question: {paragraph}")
    return {piece.question for piece in paragraph.said if isinstance(piece, Fact)}


def plain_numbers(fields: list[tuple[str, Any]]) -> dict[str, Any]:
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
