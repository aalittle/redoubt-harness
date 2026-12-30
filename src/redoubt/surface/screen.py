"""A screen: its blocks, what may be typed on it, and how it reaches the browser."""

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from redoubt.providers.base import ModelProvider
from redoubt.surface.base import Connection, SurfaceError
from redoubt.surface.figures import (
    Asking,
    Buildup,
    Choice,
    Differences,
    Fact,
    Figure,
    Filters,
    Lines,
    Listing,
    Notices,
    Option,
    Paragraph,
    Past,
    Question,
    QueueLink,
    Sentence,
    Series,
)
from redoubt.surface.plans import (
    Balance,
    Beside,
    Columns,
    Findings,
    Flow,
    Inquiry,
    Invite,
    NamedThings,
    Planning,
    Prompts,
    StandsOut,
    Steps,
    Suggestions,
    Swings,
)
from redoubt.surface.sheets import Adding, Check, Merging, Opened, Sheet, Typing
from redoubt.tools import ToolResult

if TYPE_CHECKING:  # agents.py imports this package
    from redoubt.agents import PackSpec
    from redoubt.ask import Caller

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
        blocks.append(
            {"type": BLOCK_NAMES[type(block)], **asdict(block, dict_factory=plain_numbers)}
        )
    if view.title is not None and not _named(view.title) <= known:
        raise SurfaceError(f"the headline has a figure for a question it did not ask: {view.title}")
    return {
        "headline": view.headline,
        "title": None if view.title is None else asdict(view.title, dict_factory=plain_numbers),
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
