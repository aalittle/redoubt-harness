"""What an agent looks into, its record, and what the app says has changed or needs a person."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol
from uuid import UUID

from redoubt.providers.base import ModelProvider
from redoubt.surface.base import Connection
from redoubt.surface.figures import Opens, Option
from redoubt.surface.screen import plain_numbers
from redoubt.surface.sheets import Adding

if TYPE_CHECKING:  # agents.py imports this package
    from redoubt.agents import PackSpec
    from redoubt.ask import Caller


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
class Drafted:
    """A form that code filled in from an answer. It changes nothing: a person looks at it, and can
    change it, and what they send is a proposal like any other."""

    adding: Adding
    point: int | None = None  # which of `general` it came from. None: the question itself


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
    tried: UUID | None = (
        None  # the run before this one: it had no answer, or passed the question on
    )
    rest: Sequence[Cause] = ()  # what `left` is made of. Their sizes add up to it
    summary: str = ""  # the figure that the causes explain, in a sentence
    covers: Sequence[str] = ()  # the periods it is about, by the pack's own names for them
    # What the model knows in general, in its own words, from `general_knowledge`. The page keeps it
    # apart from the records. With it, `headline` is the model's too, unless `records_first`.
    general: Sequence[str] = ()
    missing: str = ""  # what was left out of it
    instead: str = ""  # a better question, when the app can't answer this one
    # Forms filled in from this answer, each for a change that a person can ask for. Only an owner
    # may, so an app gives nobody else any.
    drafts: Sequence[Drafted] = ()
    # Code wrote `headline`, and what the records say is drawn before what is in `general`.
    records_first: bool = False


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
    return {**asdict(found, dict_factory=plain_numbers), **ids}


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
