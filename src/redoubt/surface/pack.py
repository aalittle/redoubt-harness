"""`PackSurface`: all that an app offers the page."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal, get_args

from redoubt.surface.agent import Inquirer, Needs, News, TrackRecord
from redoubt.surface.forms import Form, Starting
from redoubt.surface.imports import FileImporter
from redoubt.surface.queue import ReviewQueue
from redoubt.surface.screen import Elsewhere, Screen

# The sets of colors the page has, by the color of the side. The styles have the same names.
Theme = Literal["aubergine", "pine"]


THEMES: tuple[Theme, ...] = get_args(Theme)


MAX_CALLED = 24  # letters. The side has room for about 16 on one line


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
