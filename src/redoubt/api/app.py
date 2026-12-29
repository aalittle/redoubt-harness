"""The JSON API behind the web UI.

Endpoints are plain `def`, so FastAPI runs each on a worker thread and the synchronous database
code can't block the server. Every request opens its own connection, as the CLI does.

Every value sent to the browser is data. The frontend shows it as text and nothing else.
"""

import base64
import binascii
import hashlib
import json
import secrets
import threading
from collections import Counter
from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, date, datetime
from functools import partial
from pathlib import Path
from typing import Annotated, Any, Literal, cast
from uuid import UUID, uuid4

import psycopg
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import AfterValidator, BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException

from redoubt.agents import AgentSpec, PackSpec
from redoubt.api.agent import agent_json
from redoubt.api.guard import COOKIE, Guard, csrf_token, policy, read_cookies
from redoubt.api.promises import NO_MORE, report, start_of_today
from redoubt.api.runs import list_runs, may_correct, one_run, show_run
from redoubt.api.session import LIFETIME, Session, new_cookie, read_session
from redoubt.api.static import StaticFile
from redoubt.approvals import (
    Connection,
    How,
    Kinds,
    Outcome,
    PendingProposal,
    ProposalError,
    approve,
    create_proposal,
    decided_by,
    list_pending,
    reject,
    saved_changes,
    take_place_of,
)
from redoubt.ask import Caller, ReadingResult, identify, run_reading
from redoubt.db.bootstrap import APP_ROLE
from redoubt.db.errors import (
    LOST,
    LOST_WHILE_SAVING,
    database_errors_traced,
    describe,
    is_lost,
)
from redoubt.db.settings import DbSettings
from redoubt.folder import FolderError, make, read_folder
from redoubt.history import last_settled
from redoubt.imports import files_added
from redoubt.injection import strip_controls, strip_controls_value
from redoubt.members import Member, list_members
from redoubt.memory import MAX_TEXT, Entry, MemberMemory, MemorySetup, MemoryUnavailable
from redoubt.people import ADD_MEMBER, CHANGE_ROLE, asked_for, role_asked_for
from redoubt.providers.base import ModelProvider, ProviderError
from redoubt.providers.built_in import BUILT_IN, command_to_get
from redoubt.providers.one_thread import OTHER, ModelNotChanged, Models
from redoubt.reading import Reader, retold
from redoubt.screens import hear, open_rows, open_screen
from redoubt.sessions import SessionError
from redoubt.signing import derive_key
from redoubt.surface import (
    FileAdded,
    FilePreview,
    FileQuestion,
    Found,
    Gathers,
    Heard,
    Hears,
    Inquirer,
    LastSigned,
    LookedAt,
    PackSurface,
    Picks,
    Previews,
    QueueChoice,
    Reads,
    Record,
    Screen,
    SignedChoices,
    SurfaceError,
    TakesBack,
    Told,
    found_json,
    told_json,
)
from redoubt.tools import Role
from redoubt.trace import (
    Blocked,
    ErrorEvent,
    Notice,
    SavedWithoutTrace,
    TraceError,
    TraceWriter,
    trace_path,
)
from redoubt.visits import look

MAX_BLOCKS_TRACED = 200  # for each reason: a page that keeps trying must not fill the disk
MAX_FOLLOWS = 20  # questions about one of them
MAX_LOOKS = 20  # answers of the agent that are kept, for all members together
MAX_ERRORS_TRACED = 20  # for each endpoint and reason, each day


@dataclass(frozen=True)
class Services:
    """Everything the server needs, passed in rather than looked up, so tests can supply it."""

    settings: DbSettings
    kinds: Kinds
    surface: PackSurface
    # Built for each question, because it holds the names in the data and an import adds some.
    asker: Callable[[], tuple[AgentSpec, Reader]]
    trace_root: Path
    master_key: bytes
    port: int
    static: Mapping[str, StaticFile]
    memory: MemorySetup = field(default_factory=MemorySetup)
    # The pack's name, its screens and its letter. Built each time one is opened, for the same
    # reason.
    screens: Callable[[], tuple[str, Sequence[Screen]]] = lambda: ("", ())
    tests: Path | None = None  # where `redoubt evals` saves its results
    # The model on this Mac, which loads when it is first asked, and the pack it is asked for.
    # `Models` when a person can change it on the page.
    local: ModelProvider | Models | None = None
    pack: Callable[[], PackSpec] | None = None
    # The secret in the link that opens the page. A new one each time, so nothing can forget it.
    door: str = field(default_factory=lambda: secrets.token_urlsafe(32), repr=False)
    # Why that model can't be asked, or None if nothing is known to be wrong with it.
    no_model: Callable[[], str | None] = lambda: None
    # Whether it is in memory, so that the page can tell loading from working.
    model_loaded: Callable[[], bool] = lambda: True
    model_about: Callable[[], str] = lambda: ""  # which model it is and what runs it
    model_fix: Callable[[], str] = lambda: ""  # what to do when `no_model` gives a reason
    # Why there is nothing to import or ask about, or None if an app offers screens.
    no_app: str | None = None
    folder: Path | None = None  # where the person saves files for the page to offer


def _storable(text: str) -> str:
    """Postgres can't store NUL, and half a surrogate pair can't be encoded at all."""
    if "\0" in text or any("\ud800" <= char <= "\udfff" for char in text):
        raise ValueError("the text holds a character that can't be stored")
    return text


Text = Annotated[str, AfterValidator(_storable)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ChooseMember(_Body):
    member: UUID


class PersonBody(_Body):
    name: Text = Field(max_length=200)
    role: Role


class RoleBody(_Body):
    person: UUID
    was: Role  # as the page showed it
    role: Role


class ModelBody(_Body):
    was: str = Field(max_length=40)  # as the page showed it
    to: str = Field(max_length=40)


class Decision(_Body):
    note: Text | None = Field(default=None, max_length=500)


class ChoiceBody(_Body):
    id: Text = Field(max_length=100)
    current: Text | None = Field(max_length=200)
    choice: Text = Field(max_length=200)

    def value(self) -> QueueChoice:
        return QueueChoice(self.id, self.current, self.choice)


class DecideQueue(_Body):
    items: list[ChoiceBody] = Field(min_length=1, max_length=20_000)


class DecideForNextTime(DecideQueue):
    values: dict[Text, Text]


class SignedBody(DecideQueue):
    how: How
    values: dict[Text, Text] | None = None

    def signed(self) -> SignedChoices:
        return SignedChoices(self.how, [item.value() for item in self.items], self.values)


class SignQueue(_Body):
    signature: UUID  # made by the page, so that it can ask about it if the reply is lost
    signed: list[SignedBody] = Field(min_length=1, max_length=5000)
    changes: int = Field(ge=1)  # the number on the button


class TakeBack(_Body):
    signature: UUID
    changes: int = Field(ge=1)  # as the page showed it


class GuessQueue(_Body):
    asked: list[Text] = Field(max_length=20_000)


class RejectQueue(_Body):
    ids: list[Text] = Field(min_length=1, max_length=20_000)


class FormBody(_Body):
    values: dict[Text, Text]


class ImportBody(_Body):
    values: dict[Text, Text]
    data: str = ""  # base64
    sure: bool = False  # the person has seen how their answers read this file
    name: Text = Field(default="", max_length=255)  # what the file is called
    on: int = 0  # the question they are at
    folder: Text = Field(default="", max_length=64)  # or the SHA-256 of a file in the folder
    seal: Text = Field(default="", max_length=64)  # of what they were shown is new in it


def _seal(shown: FilePreview) -> str:
    """The same only for what reads the same. Not the fields: they are not what is added."""
    seen = [shown.title, list(shown.lines), [list(row) for row in shown.rows], shown.more]
    return hashlib.sha256(json.dumps(seen).encode()).hexdigest()


class Typed(_Body):
    text: Text = Field(min_length=1, max_length=500)
    ask: bool = False  # the person asked it, and it isn't only to fill in lists


class LookBody(_Body):
    pick: Text = Field(min_length=1, max_length=300)  # it can hold a question as it was typed


class FollowBody(LookBody):
    text: Text = Field(min_length=1, max_length=300)


class AskBody(_Body):
    question: Text = Field(min_length=1, max_length=2000)
    corrections: dict[Text, Text] = Field(default_factory=dict[str, str])
    corrects: UUID | None = None  # the run these corrections are for


class NoteBody(_Body):
    type: Text = Field(max_length=100)
    text: Text = Field(min_length=1, max_length=MAX_TEXT)
    private: bool = False  # for one agent only


@dataclass(frozen=True)
class Work:
    """How a piece of work in the background is going."""

    state: Literal["idle", "working", "done"] = "idle"
    asked: int = 0
    of: int = 0
    message: str = ""  # once done: what the person should know


class Background:
    """One piece of work at a time, in a thread of its own, which the page asks after."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._work = Work()
        self._stop = False

    def now(self) -> Work:
        with self._lock:
            return self._work

    def stop(self, mine: Callable[[], bool] = lambda: True) -> bool:
        """False if it is not `mine`, which is asked while no other work can start."""
        with self._lock:
            if not mine():
                return False
            self._stop = True
            return True

    def start(
        self,
        work: Callable[[Callable[[int, int], bool]], str],
        begin: Callable[[], None] = lambda: None,
    ) -> bool:
        """False if something is being done already. `begin` is called once it is sure to start,
        before anyone can ask how it is going."""
        with self._lock:
            if self._work.state == "working":
                return False
            begin()
            self._work, self._stop = Work("working"), False

        def watch(asked: int, of: int) -> bool:
            with self._lock:
                self._work = Work("working", asked, of)
                return not self._stop

        def run() -> None:
            message = "It could not finish."
            try:
                message = work(watch)
            finally:
                with self._lock:
                    self._work = Work("done", message=message)

        # A daemon, so that Ctrl-C ends the server without waiting for the model.
        threading.Thread(target=run, daemon=True, name="starting list").start()
        return True


# When the connection or the trace is lost at the end, the rows may be in.
CHANGED = "What this file adds has changed since you looked, so nothing was added. Check it again."
NOT_KNOWN = (
    "it stopped before it could say whether the rows are in. Add the file again: rows that are in"
    " already are left out"
)


@dataclass(frozen=True)
class Adding:
    """The file that is being added, or was last."""

    state: Literal["idle", "working", "done"] = "idle"
    name: str = ""
    done: int = 0  # rows in so far
    of: int = 0
    added: FileAdded | None = None  # once done: what came of it
    problem: str = ""  # or why it did nothing


class OneFile:
    """One file is added at a time. The request that adds it goes on when its page is left, so this
    is how a page finds it again. Kept only while the server runs, and shown only to the member who
    added it: the household has the record of it."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._now = Adding()
        self._by: UUID | None = None  # nobody, for the file that made the household

    def start(self, by: UUID | None, name: str) -> bool:
        with self._lock:
            if self._now.state == "working":
                return False
            self._now, self._by = Adding("working", name), by
            return True

    def watch(self, done: int, of: int) -> None:
        with self._lock:
            self._now = replace(self._now, done=done, of=of)

    def end(self, how: Adding) -> None:
        with self._lock:
            now = self._now
            self._now = replace(how, name=now.name, done=now.done, of=now.of)

    def seen_by(self, member: UUID | None, alone: bool) -> Adding:
        """`alone`: there is nobody else in the household, so its first file was theirs."""
        with self._lock:
            return self._now if self._mine(member, alone) else Adding()

    def close(self, member: UUID | None, alone: bool) -> None:
        """The person has seen how it went."""
        with self._lock:
            if self._mine(member, alone) and self._now.state == "done":
                self._now = Adding()

    def _mine(self, member: UUID | None, alone: bool) -> bool:
        return self._by == member or (self._by is None and alone)


@dataclass
class Followed:
    """A question that a person asked about an analysis, and what came of it."""

    asked: str
    told: Told | None = None
    stopped: bool = False
    problem: str = ""

    @property
    def ended(self) -> bool:
        return self.told is not None or self.stopped or bool(self.problem)


@dataclass
class Looked:
    """What an agent was asked to look into, and how far it is. Kept only while the server runs, and
    only for the member who asked: the trace has the steps for good."""

    at: datetime
    steps: Sequence[LookedAt] = ()
    found: Found | None = None
    stopped: bool = False
    problem: str = ""  # why there is no answer
    follows: list[Followed] = field(default_factory=list[Followed])


class _NoDatabase(Exception):
    """Internal: a request could not connect to the database, so it did nothing."""


class ServerLog:
    """One trace file for what happened outside a run: refusals, profile switches, and requests
    that failed because of the database."""

    def __init__(self, root: Path) -> None:
        self.id = uuid4()
        self._root = root
        self._lock = threading.Lock()
        self._writer: TraceWriter | None = None
        self._counts: Counter[str] = Counter()
        self._errors: Counter[tuple[date, str, str]] = Counter()
        self._last_lost: datetime | None = None

    def lost_since(self, since: datetime) -> bool:
        """Was anything refused since then that is not in the trace?"""
        with self._lock:
            return self._last_lost is not None and self._last_lost >= since

    def lost(self) -> None:
        """Something was refused or failed, and the trace of it could not be written."""
        with self._lock:
            self._last_lost = datetime.now(UTC)

    def blocked(self, why: str) -> None:
        """Counted per reason, so that a page sending one kind of junk can't hide the others."""
        with self._lock:
            self._counts[why] += 1
            count = self._counts[why]
            if count > MAX_BLOCKS_TRACED:
                self._last_lost = datetime.now(UTC)
                return
            last = NO_MORE if count == MAX_BLOCKS_TRACED else ""
            # The request is refused either way, so a failed trace is no reason to let it through.
            try:
                self._open().emit(Blocked, what="web", detail=f"{why}{last}")
            except TraceError:
                self._last_lost = datetime.now(UTC)

    def failed(self, where: str, why: str) -> None:
        """A request that failed. Limited by day, not for good, or one long outage would use up
        the limit and every later one would leave nothing."""
        with self._lock:
            today = datetime.now(UTC).date()
            count = self._errors[today, where, why] + 1
            if count > MAX_ERRORS_TRACED:
                return
            last = " (no more of these are recorded today)" if count == MAX_ERRORS_TRACED else ""
            # The person gets the message about the database either way.
            with suppress(TraceError):
                self._open().emit(ErrorEvent, where=where, message=f"{why}{last}", recoverable=True)
                self._errors[today, where, why] = count  # only what was really written counts

    def switched(self, member: Member) -> None:
        with self._lock:
            self._open().emit(Notice, text=f"this browser is now {member.id} ({member.role})")

    def sent_on(self, member: Member, pick: str) -> None:
        """A typed question that the agent gets, and not the reader. What the agent does with it is
        a run of its own."""
        with self._lock:
            self._open().emit(Notice, text=f"a question of {member.id} goes to the agent: {pick}")

    def _open(self) -> TraceWriter:
        if self._writer is not None and not _readable(self._writer.path):
            # Deleted or closed off while open. Writes would still succeed, and nobody could read
            # them.
            self._last_lost = datetime.now(UTC)
            self._writer.close()
            self._writer = None
        if self._writer is None:
            path = trace_path(self._root, self.id, datetime.now(UTC).date())
            self._writer = TraceWriter(path, self.id)
        return self._writer


def _readable(path: Path) -> bool:
    try:
        return path.exists()
    except OSError:  # its folder can't be opened. An error handler asks this, so it must not fail
        return False


# What the page says at the top until it is over, and not only beside what was pressed. "database":
# nothing was done. "unsure": it may have been saved.
Trouble = Literal["database", "unsure"]


def _error(status: int, message: str, trouble: Trouble | None = None) -> JSONResponse:
    body = {"error": strip_controls(message)}
    if trouble is not None:
        body["trouble"] = trouble
    return JSONResponse(body, status_code=status)


def create_app(services: Services) -> Guard:
    """The whole server. Returns the guard, not the app inside it, so nothing can run it bare."""
    cookie_key = derive_key(services.master_key, "redoubt/cookie/v1")
    csrf_key = derive_key(services.master_key, "redoubt/csrf/v1")
    # FastAPI's own docs pages load scripts from a CDN, so they are off.
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    surface = services.surface
    types = services.memory.types
    log = ServerLog(services.trace_root)
    models = services.local if isinstance(services.local, Models) else None
    if models is not None:
        services = replace(
            services,
            no_model=models.missing,
            model_loaded=models.loaded,
            model_about=models.about,
            model_fix=models.fix,
        )

    def local_now() -> ModelProvider | None:
        """What a run asks from its start to its end, also if the model is changed meanwhile."""
        return models.now() if models is not None else cast(ModelProvider | None, services.local)

    @contextmanager
    def database() -> Generator[Connection]:
        try:
            conn = services.settings.connect(APP_ROLE, autocommit=True)
        except psycopg.OperationalError as error:
            raise _NoDatabase from error  # nothing was done yet, unlike an error further on
        with conn:
            yield conn

    def session_of(request: Request) -> tuple[str | None, Session | None]:
        """The first cookie that we signed, whatever else came with it."""
        for cookie in read_cookies(request.headers.get("cookie", "")):
            session = read_session(cookie_key, cookie)
            if session is not None:
                return cookie, session
        return None, None

    def owner_of(conn: Connection, request: Request, action: str) -> Member:
        member = member_of(conn, request)
        if member.role != "owner":
            raise HTTPException(403, f"only an owner may {action}")
        return member

    def member_of(conn: Connection, request: Request) -> Member:
        """The member this browser chose, with the role the database gives them now."""
        _, session = session_of(request)
        if session is not None and session.member is not None:
            for member in list_members(conn):
                if member.id == session.member:
                    return member
        raise HTTPException(401, "choose who you are first")

    def set_cookie(response: Response, value: str) -> None:
        # Not `secure`: that needs https, and this never leaves the machine.
        response.set_cookie(
            COOKIE, value, max_age=LIFETIME, httponly=True, samesite="strict", path="/"
        )

    # --- who is this ---

    @app.get("/api/session")
    def get_session(request: Request, response: Response) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        cookie, session = session_of(request)
        with database() as conn:
            members = list_members(conn)
        chosen = None if session is None else session.member
        current = next((m for m in members if m.id == chosen), None)
        if cookie is None or session is None or (current is None and len(members) == 1):
            current = members[0] if len(members) == 1 else None  # only one person it could be
            cookie = new_cookie(cookie_key, None if current is None else current.id)
            set_cookie(response, cookie)
        return {
            "members": [_member(m) for m in members],
            "member": None if current is None else _member(current),
            "csrf": csrf_token(csrf_key, cookie),
        }

    @app.post("/api/session")
    def choose_member(body: ChooseMember, response: Response) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        with database() as conn:
            member = next((m for m in list_members(conn) if m.id == body.member), None)
        if member is None:
            raise HTTPException(404, "no such member")
        log.switched(member)
        cookie = new_cookie(cookie_key, member.id)
        set_cookie(response, cookie)
        return {"member": _member(member), "csrf": csrf_token(csrf_key, cookie)}

    @app.post("/api/people")
    def add_person(body: PersonBody, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """Only asks. The person is added when an owner approves it, as with any other change."""
        with database() as conn:
            member = owner_of(conn, request, "add a person")
            wanted = asked_for(conn, body.name, body.role)
            # Two rows: the person, and their place in the household.
            return _of_people(conn, member, ADD_MEMBER.name, wanted, "added by hand", 2)

    @app.post("/api/people/role")
    def change_role(body: RoleBody, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """Only asks, too. What each person may do is read from the database at every request, so
        the change counts for whoever they are as soon as it is approved."""
        with database() as conn:
            member = owner_of(conn, request, "change what a person may do")
            wanted = role_asked_for(conn, body.person, body.was, body.role)
            return _of_people(conn, member, CHANGE_ROLE.name, wanted, "changed by hand", 1)

    def _of_people(
        conn: Connection, member: Member, kind: str, wanted: BaseModel, reason: str, rows: int
    ) -> dict[str, Any]:
        trace_id = uuid4()
        path = trace_path(services.trace_root, trace_id, datetime.now(UTC).date())
        with (
            TraceWriter(path, trace_id) as trace,
            database_errors_traced(trace, f"propose {kind}"),
        ):
            proposal = create_proposal(
                conn,
                services.kinds,
                trace,
                kind=kind,
                payload=wanted.model_dump(mode="json"),
                reason=reason,
                proposed_by=member.id,
                source="web form: people",
                affected_rows=rows,
            )
        return {"proposal": str(proposal)}

    # --- proposals ---

    @app.get("/api/proposals")
    def proposals(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        with database() as conn:
            member = member_of(conn, request)
            pending = list_pending(conn, services.kinds, member.id)
        return {"proposals": [_proposal(p) for p in pending]}

    @app.get("/api/proposals/{proposal_id}")
    def who_decided(proposal_id: UUID, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """For a page that finds something newer than it had, to say whose it is."""
        with database() as conn:
            member = member_of(conn, request)
            found = decided_by(conn, services.kinds, proposal_id, member.id)
        if found is None:
            raise HTTPException(404, "no such change")
        return {"by": found.name, "at": found.at.isoformat(), "mine": found.themselves}

    @app.post("/api/proposals/{proposal_id}/{action}")
    def decide(  # pyright: ignore[reportUnusedFunction]
        proposal_id: UUID, action: Literal["approve", "reject"], body: Decision, request: Request
    ) -> JSONResponse:
        run = approve if action == "approve" else reject
        with database() as conn:
            member = member_of(conn, request)
            root = services.trace_root
            return _outcome(run(conn, services.kinds, proposal_id, member.id, root, body.note))

    # --- the pack's queue, forms and importer ---

    @app.get("/api/pack")
    def pack(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        importer = surface.importer
        with database() as conn:
            if list_members(conn):
                member_of(conn, request)
            result = {
                "called": surface.called,
                "queue": None if surface.queue is None else {"title": surface.queue.title},
                "forms": [
                    {
                        "name": form.name,
                        "title": form.title,
                        "fields": [asdict(f) for f in form.fields(conn)],
                    }
                    for form in surface.forms
                ],
                "importer": None
                if importer is None
                else {
                    "title": importer.title,
                    "intro": importer.intro,
                    "questions": importer.questions(conn),
                },
                "starting": surface.starting is not None,
                "screens": [{"name": s.name, "title": s.title} for s in surface.screens],
                "setup": [
                    {"name": s.name, "title": s.title, "within": surface.within.get(s.name)}
                    for s in surface.setup
                ],
                "teaches": list(surface.teaches),
                "tabs": [asdict(tab) for tab in surface.tabs],
                "letter": None if surface.letter is None else {"name": surface.letter.name},
                "asking": None if surface.asking is None else surface.asking.name,
                "to_do": None if surface.to_do is None else surface.to_do.name,
                "inquirer": None if surface.inquirer is None else {"title": surface.inquirer.title},
                "wording": asdict(surface.wording),
                "columns": {name: asdict(column) for name, column in surface.columns.items()},
                "no_model": services.no_model(),
                "model_fix": services.model_fix(),
                "no_app": services.no_app,
            }
        return strip_controls_value(result)

    def screen_for(name: str, pick: str | None, request: Request) -> tuple[Screen, str, Caller]:
        with database() as conn:
            member = member_of(conn, request)
            try:
                caller = identify(conn, member, "web")
            except SessionError as error:
                raise HTTPException(503, str(error)) from None
        pack, screens = services.screens()
        found = next((s for s in screens if s.name == name), None)
        if found is None:
            raise HTTPException(404, "no such screen")
        if pick is not None:
            found = found.picked(pick) if isinstance(found, Picks) else None
            if found is None:
                raise HTTPException(404, "no such choice on this screen")
        return found, pack, caller

    @app.get("/api/screens/{name}")
    def screen(  # pyright: ignore[reportUnusedFunction]
        name: str, request: Request, pick: str | None = None
    ) -> dict[str, Any]:
        found, pack, caller = screen_for(name, pick, request)
        return strip_controls_value(open_screen(found, pack, services.trace_root, caller=caller))

    @app.get("/api/screens/{name}/{question}")
    def screen_rows(  # pyright: ignore[reportUnusedFunction]
        name: str, question: str, request: Request, pick: str | None = None
    ) -> dict[str, Any]:
        found, pack, caller = screen_for(name, pick, request)
        adds = {column for column, name in surface.columns.items() if name.adds}
        shown = open_rows(found, pack, question, services.trace_root, caller=caller, adds=adds)
        if shown is None:
            raise HTTPException(404, "no such question on this screen")
        return strip_controls_value(shown)

    @app.post("/api/screens/{name}/typed")
    def typed(  # pyright: ignore[reportUnusedFunction]
        name: str, body: Typed, request: Request
    ) -> dict[str, Any]:
        """Which lists the typed words fill in. No model runs, and nothing is changed. With `ask`
        it is a question, which has an address of its own."""
        found, pack, caller = screen_for(name, None, request)
        asks = surface.asking is not None and name == surface.asking.name
        if not isinstance(found, Hears) or (body.ask and not asks):
            raise HTTPException(404, "nothing can be typed on this screen")
        inquiry = inquiry_in(body.text)
        agent = inquiry["pick"] if body.ask and inquiry is not None else None
        reply = hear(
            found, pack, body.text, services.trace_root, caller=caller, ask=body.ask, agent=agent
        )
        # Offered only to someone who may ask it, and where there is one.
        can = caller.role == "owner" and isinstance(found, Reads) and services.local is not None
        reply["model"] = reply["model"] and can and services.no_model() is None
        reply["inquiry"] = inquiry
        return strip_controls_value(reply)

    def inquiry_in(text: str) -> dict[str, str] | None:
        """The question that the agent could look into, if that is what was typed."""
        inquirer = surface.inquirer
        pick = None if inquirer is None else inquirer.hears(text)
        label = None if inquirer is None or pick is None else inquirer.asks(pick)
        return None if pick is None or label is None else {"pick": pick, "label": label}

    # Typed words that the model on this computer reads: one at a time, for the member who asked.
    reading, read_last = Background(), dict[str, Any]()

    @app.post("/api/screens/{name}/read")
    def read_typed(  # pyright: ignore[reportUnusedFunction]
        name: str, body: Typed, request: Request
    ) -> dict[str, Any]:
        """Start the model on words that `typed` could not read, and answer at once: loading it can
        take longer than a browser waits. Nothing is changed."""
        with database() as conn:
            member = owner_of(conn, request, "ask the model to read this")
        found, pack_name, caller = screen_for(name, None, request)
        if not isinstance(found, Reads):
            raise HTTPException(404, "the model reads nothing on this screen")
        local, pack = local_now(), services.pack
        if local is None or pack is None:
            raise HTTPException(409, "there is no local model to ask")
        mine = str(uuid4())

        def work(watch: Callable[[int, int], bool]) -> str:
            root, key = services.trace_root, services.master_key

            def ask() -> Heard:
                with database() as conn:
                    return found.read(body.text, conn, caller, root, pack(), local, key)

            try:
                reply = hear(found, pack_name, body.text, root, caller=caller, read=ask)
            except Exception as error:  # nobody else hears of it, and its words can quote anything
                log.failed("POST /api/screens/read", f"unexpected {type(error).__name__}")
                return "It could not finish. The terminal and the trace say more."
            if watch(1, 1):  # after a stop, what it read is dropped
                last = {"id": mine, "member": member.id, "reply": strip_controls_value(reply)}
                read_last.update(last)
            return ""

        if not reading.start(work):
            raise HTTPException(409, "the model is still busy with the last one; try again soon")
        return {"id": mine}

    @app.get("/api/read/{mine}")
    def read_reply(mine: str, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """What the model made of it. The page asks for this while it waits."""
        now = reading.now()  # first, so that a reply made in between is not called missing
        with database() as conn:
            member = member_of(conn, request)
        done = read_last.get("id") == mine and read_last.get("member") == member.id
        return {
            "working": now.state == "working" and not done,
            "reply": read_last["reply"] if done else None,
            "message": now.message,
        }

    @app.post("/api/read/stop")
    def stop_reading(body: _Body, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        with database() as conn:
            owner_of(conn, request, "stop the model")
        reading.stop()
        return {"stopping": True}

    @app.post("/api/visit")
    def visit(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """What changed since this member last looked. It also notes that they are looking now, so
        it is a post: opening an address must change nothing."""
        with database() as conn:
            member = member_of(conn, request)
            this = look(conn, member.id)
            if this.since is None or surface.news is None:
                return {"since": None, "items": []}
            items = surface.news.since(conn, member.id, this.since, this.started)
        found = {"since": this.since.isoformat(), "items": [asdict(item) for item in items]}
        return strip_controls_value(found)

    @app.get("/api/needs")
    def needs(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """How much waits for a person: one number for every place that shows it. None when a part
        of it can't be told, because a part would look like all of it."""
        with database() as conn:
            member = member_of(conn, request)
            waiting = len(list_pending(conn, services.kinds, member.id))
            last = last_settled(conn, surface.settles)
        asked = surface.needs
        if asked is not None and services.pack is not None:  # built again, as for a screen
            now = services.pack().surface
            asked = None if now is None else now.needs
        found = () if asked is None else asked.now()
        if found is None:
            return {"count": None, "said": [], "last": None}
        changes = "1 change waits" if waiting == 1 else f"{waiting} changes wait"
        count = sum(one.count for one in found) + waiting
        settled = None  # who settled the last of it, also after a reload
        if count == 0 and last is not None:
            settled = {"at": last[0].isoformat(), "by": strip_controls(last[1])}
        return {
            "last": settled,
            "count": count,
            "said": [
                *(strip_controls(one.said) for one in found),
                *([f"{changes} for approval."] if waiting else []),
            ],
        }

    @app.get("/api/agent")
    def agent(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        with database() as conn:
            member = member_of(conn, request)
            record = Record() if surface.record is None else surface.record.read(conn)
            return strip_controls_value(
                agent_json(
                    conn,
                    record,
                    member.id,
                    services.tests,
                    surface.inquirer,
                    services.model_about(),
                )
            )

    # --- the first list of groups ---

    @app.get("/api/model")
    def model(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """The page asks this each second while it waits for the model."""
        with database() as conn:
            member_of(conn, request)
        return {"loaded": services.model_loaded()}

    @app.get("/api/models")
    def model_choices(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """Which model answers, and which others there are. Everyone here may know."""
        with database() as conn:
            member_of(conn, request)
        if models is None:
            raise HTTPException(404, "the model can't be chosen here")
        rows = [
            {
                "id": one.id,
                "label": one.label,
                "lines": [
                    one.known_for,
                    one.licence,
                    f"Uses {one.memory} of memory while it runs.",
                ],
                "ready": one.downloaded,
                "size": one.download,
                "get": command_to_get(one),
            }
            for one in BUILT_IN.values()
        ]
        if models.other is not None:
            by = f"Run by another program on this computer, on port {models.other.port}."
            unknown = "Redoubt cannot see whether that program keeps or passes on what it gets."
            rows.append(
                {
                    "id": OTHER,
                    "label": models.other.model,
                    "lines": [by, unknown],
                    "ready": True,  # asked only when it is chosen
                    "size": "",
                    "get": "",
                }
            )
        why = models.missing()
        problem = "" if why is None else f"{why[:1].upper()}{why[1:]}. {models.fix()}"
        shown = {"chosen": models.chosen, "problem": problem, "models": rows}
        return strip_controls_value(shown)

    @app.post("/api/models")
    def change_model(body: ModelBody, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """Saved on the press. It is a setting of this computer and no data of the household, so
        there is no proposal: an owner, a trace, and the same call as the way back. See ADR 0144."""
        with database() as conn:
            member = owner_of(conn, request, "change the model")
        if models is None:
            raise HTTPException(404, "the model can't be chosen here")
        try:
            label = models.change(body.was, body.to, services.trace_root, str(member.id))
        except (ModelNotChanged, ProviderError) as error:
            raise HTTPException(409, strip_controls(str(error))) from None
        except TraceError:
            raise  # it has an answer of its own
        except OSError as error:
            raise HTTPException(500, f"the choice can't be saved ({error.strerror})") from None
        return {"label": strip_controls(label)}

    first_list = Background()

    @app.get("/api/starting")
    def starting(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        if surface.starting is None:
            raise HTTPException(404, "the installed packs have no starting list")
        now = first_list.now()  # first, so that a list made in between is not called missing
        with database() as conn:
            member_of(conn, request)
            view = surface.starting.view(conn)
        # A group's name comes back when it is saved, so it is sent as stored.
        shown = None
        if view is not None:
            groups = [{"name": g.name, "holds": strip_controls(g.holds)} for g in view.groups]
            shown = {**strip_controls_value(asdict(view)), "groups": groups}
        return {
            "title": surface.starting.title,
            "form": surface.starting.form,
            "model": services.local is not None and services.pack is not None,
            "work": strip_controls_value(asdict(now)),
            "view": shown,
        }

    @app.post("/api/starting/suggest")
    def suggest_starting(body: _Body, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """Start asking the model, and answer at once: a browser may give up on a slow reply."""
        with database() as conn:
            member = owner_of(conn, request, "ask the model for a list")
        starter, local, pack = surface.starting, local_now(), services.pack
        if starter is None or local is None or pack is None:
            raise HTTPException(409, "there is no local model to ask")

        def work(watch: Callable[[int, int], bool]) -> str:
            root, key = services.trace_root, services.master_key
            try:
                with database() as conn:
                    return starter.suggest(conn, member, root, pack(), local, key, watch)
            except (SurfaceError, SessionError) as error:
                return f"It could not finish: {error}."
            except Exception as error:  # nobody else hears of it, and its words can quote anything
                name = type(error).__name__
                log.failed("POST /api/starting/suggest", f"unexpected {name}")
                return "It could not finish. The terminal and the trace say more."

        if not first_list.start(work):
            raise HTTPException(409, "the model is making a list already")
        return {"started": True}

    @app.post("/api/starting/stop")
    def stop_starting(body: _Body, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        with database() as conn:
            owner_of(conn, request, "stop the model")
        first_list.stop()
        return {"stopping": True}

    def queue_of() -> Any:
        if surface.queue is None:
            raise HTTPException(404, "the installed packs have no review queue")
        return surface.queue

    @app.get("/api/queue")
    def queue(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        with database() as conn:
            member_of(conn, request)
            view = queue_of().view(conn)
        # `id`, `current` and `suggested` come back in a decision, so they are sent as stored.
        items = [
            {
                **asdict(i),
                "group": strip_controls(i.group),
                "label": strip_controls(i.label),
                "detail": strip_controls(i.detail),
            }
            for i in view.items
        ]
        # The names as the items have them, so that the page can match the two.
        first = [
            {
                "group": strip_controls(g.group),
                "note": strip_controls(g.note),
                "about": strip_controls(g.about),
                "held": strip_controls(g.held),
                "counts": g.counts,
            }
            for g in view.first
        ]
        return {
            "items": items,
            "choices": list(view.choices),
            "first": first,
            "sections": [asdict(section) for section in view.sections],
            "aside": None if view.aside is None else asdict(view.aside),
            "undo": view.undo,
        }

    @app.post("/api/queue/refresh")
    def refresh_queue(body: _Body, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        with database() as conn:
            member = owner_of(conn, request, "look for suggestions")
            return {"message": queue_of().refresh(conn, member, services.trace_root)}

    @app.post("/api/queue/guess")
    def guess_queue(body: GuessQueue, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """One short round of asking the local model. The page asks for the next one."""
        with database() as conn:
            member = owner_of(conn, request, "ask the model for suggestions")
            local = local_now()
            if local is None or services.pack is None:
                raise HTTPException(409, "there is no local model to ask")
            root, key, pack = services.trace_root, services.master_key, services.pack()
            try:
                found = queue_of().guess(conn, member, root, pack, local, key, body.asked)
            except SessionError as error:
                raise HTTPException(503, str(error)) from None
        failed = None if found.failed is None else strip_controls(found.failed)
        # `asked` comes back in the next round, so it is sent as it is.
        return {**asdict(found), "failed": failed}

    @app.post("/api/queue/decide")
    def decide_queue(body: DecideQueue, request: Request) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        choices = [item.value() for item in body.items]
        with database() as conn:
            member = member_of(conn, request)
            return _outcome(queue_of().decide(conn, member, services.trace_root, choices))

    @app.post("/api/queue/correct")
    def correct_queue(body: DecideQueue, request: Request) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        choices = [item.value() for item in body.items]
        with database() as conn:
            member = member_of(conn, request)
            outcome, proposal = queue_of().correct(conn, member, services.trace_root, choices)
        return _outcome(outcome, proposal=None if proposal is None else str(proposal))

    @app.post("/api/queue/next")
    def next_time(body: DecideQueue, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """A post only because the rows would not fit in an address. It changes nothing."""
        choices = [item.value() for item in body.items]
        with database() as conn:
            member_of(conn, request)
            found = queue_of().next_time(conn, choices)
        if found is None:
            return {"next": None}
        # `values` comes back in the decision, so it is sent as it is.
        shown = strip_controls_value({"label": found.label, "lines": list(found.lines)})
        return {"next": {**shown, "values": dict(found.values)}}

    @app.post("/api/queue/decide-next")
    def decide_next(body: DecideForNextTime, request: Request) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        choices = [item.value() for item in body.items]
        with database() as conn:
            member = member_of(conn, request)
            root = services.trace_root
            return _outcome(
                queue_of().decide_for_next_time(conn, member, root, choices, body.values)
            )

    @app.post("/api/queue/add-next")
    def add_next(body: DecideForNextTime, request: Request) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        """What was offered beside a choice that is saved already."""
        choices = [item.value() for item in body.items]
        with database() as conn:
            member = member_of(conn, request)
            root = services.trace_root
            return _outcome(queue_of().add_next_time(conn, member, root, choices, body.values))

    @app.post("/api/queue/sign")
    def sign_queue(body: SignQueue, request: Request) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        signed = [one.signed() for one in body.signed]
        with database() as conn:
            member = owner_of(conn, request, "sign")
            root = services.trace_root
            return _outcome(
                queue_of().sign(conn, member, root, body.signature, signed, body.changes)
            )

    @app.get("/api/queue/signed")
    def last_signed(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        with database() as conn:
            member_of(conn, request)
            last = queue_of().last_signed(conn)
        return _last(last)

    @app.post("/api/queue/take-back")
    def take_back(body: TakeBack, request: Request) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        with database() as conn:
            member = owner_of(conn, request, "take a signature back")
            root = services.trace_root
            return _outcome(queue_of().take_back(conn, member, root, body.signature, body.changes))

    @app.get("/api/queue/signed/{signature}")
    def signed_queue(signature: UUID, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """What the record holds of a signature whose reply was lost."""
        with database() as conn:
            member = member_of(conn, request)
            return {"changes": saved_changes(conn, services.kinds, signature, member.id)}

    @app.post("/api/queue/reject")
    def reject_queue(body: RejectQueue, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        with database() as conn:
            member = owner_of(conn, request, "reject suggestions")
            return {"rejected": queue_of().reject(conn, member, services.trace_root, body.ids)}

    @app.post("/api/forms/{name}")
    def submit_form(name: str, body: FormBody, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        form = next((f for f in surface.forms if f.name == name), None)
        if form is None:
            raise HTTPException(404, "no such form")
        trace_id = uuid4()
        path = trace_path(services.trace_root, trace_id, datetime.now(UTC).date())
        with database() as conn:
            member = member_of(conn, request)
            draft = form.draft(conn, body.values)
            with (
                TraceWriter(path, trace_id) as trace,
                database_errors_traced(trace, "propose a change"),
            ):
                proposal = create_proposal(
                    conn,
                    services.kinds,
                    trace,
                    kind=draft.kind,
                    payload=draft.payload,
                    reason="added by hand",
                    proposed_by=member.id,
                    source=f"web form: {form.name}",
                    affected_rows=draft.affected_rows,
                )
            if draft.replaces is not None:
                outcome = take_place_of(
                    conn, services.kinds, draft.replaces, proposal, member.id, services.trace_root
                )
                if outcome.status != "done":
                    raise HTTPException(409, outcome.message)
        said = {"said": draft.said, "undo": draft.undo} if draft.undo else {}
        return strip_controls_value({"proposal": str(proposal), **said})

    @app.post("/api/forms/{name}/together")
    def together(name: str, body: FormBody, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """What stands beside a list while rows of it are ticked. It is a POST because the rows can
        be too many for an address. Nothing can be written here."""
        form = next((f for f in surface.forms if f.name == name), None)
        if not isinstance(form, Gathers):
            raise HTTPException(404, "no such form")
        with database() as conn:
            owner_of(conn, request, "change these")
            with conn.transaction():
                conn.execute("set transaction read only")
                found = form.together(conn, body.values)
        return strip_controls_value(asdict(found))

    @app.get("/api/forms/{name}/last")
    def last_change(name: str, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """The change that this form would undo now."""
        form = next((f for f in surface.forms if f.name == name), None)
        if not isinstance(form, TakesBack):
            raise HTTPException(404, "no such form")
        with database() as conn:
            member_of(conn, request)
            last = form.last(conn)
        return _last(last)

    adding = OneFile()

    @app.get("/api/import")
    def how_far(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """The page asks this while rows go in, and when it is opened again."""
        return strip_controls_value(asdict(adding.seen_by(*who_adds(request))))

    @app.post("/api/import/close")
    def close_import(body: _Body, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        adding.close(*who_adds(request))
        return {"status": "done"}

    def who_adds(request: Request) -> tuple[UUID | None, bool]:
        with database() as conn:
            members = list_members(conn)
            member = member_of(conn, request) if members else None
        return None if member is None else member.id, len(members) < 2

    @app.post("/api/import")
    def import_file(body: ImportBody, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        if surface.importer is None:
            raise HTTPException(404, "the installed packs import no files")
        with database() as conn:
            member = importing(conn, request)
            data = file_there(body.folder) if body.folder else sent(body.data)
            ask = partial(
                surface.importer.run,
                *(conn, member, services.trace_root, data, body.values),
                name=body.name,
                on=body.on,
            )
            looks = surface.importer if isinstance(surface.importer, Previews) else None
            if looks is None:
                # Nothing is saved before they are sure, so there is nothing to follow either.
                result = add_file(member, partial(ask, True), body.name) if body.sure else ask()
                return came_of(result)

            def shown() -> tuple[FileAdded | FileQuestion, dict[str, Any] | None]:
                asked = ask()
                if isinstance(asked, FileAdded) or not (asked.saves and asked.reads):
                    return asked, None
                if asked.problem:
                    return asked, None
                seen = looks.look(conn, member, data, body.values)
                return asked, {**asdict(seen), "seal": _seal(seen)}

            if not body.sure:
                return came_of(*shown())
            seen: dict[str, Any] | None = None

            def add(watch: Callable[[int, int], object]) -> FileAdded | FileQuestion:
                """Only what they were shown. Another file may have gone in since, which can teach
                this one's account a layout, or add some of its rows. No other goes in from a page
                between this look and the import."""
                nonlocal seen
                asked, seen = shown()
                if seen is None or seen["seal"] != body.seal:
                    assert isinstance(asked, FileQuestion)  # without `sure` it is never added
                    return replace(asked, note=" ".join(filter(None, [CHANGED, asked.note])))
                return ask(True, watch=watch)

            result = add_file(member, add, body.name)
            return came_of(result, seen if isinstance(result, FileQuestion) else None)

    def came_of(
        result: FileAdded | FileQuestion, preview: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        asks = isinstance(result, FileQuestion)
        return strip_controls_value(
            {
                "added": None if asks else asdict(result),
                "question": {**asdict(result), "preview": preview} if asks else None,
            }
        )

    def sent(data: str) -> bytes:
        try:
            return base64.b64decode(data, validate=True)
        except binascii.Error:
            raise HTTPException(400, "the file did not arrive whole") from None

    def add_file(
        member: Member | None, run: Callable[..., FileAdded | FileQuestion], name: str
    ) -> FileAdded | FileQuestion:
        if not adding.start(None if member is None else member.id, name):
            raise HTTPException(409, "a file is being added already. Wait until it is in")
        how = Adding("done", problem=NOT_KNOWN)
        try:
            result = run(watch=adding.watch)
            how = Adding() if isinstance(result, FileQuestion) else Adding("done", added=result)
            return result
        except SurfaceError as error:
            how = Adding("done", problem=str(error))
            raise
        finally:
            adding.end(how)

    # --- the folder of files to import. Reading it and looking at a file save nothing ---

    def previews() -> tuple[Previews, Path]:
        if services.folder is None or not isinstance(surface.importer, Previews):
            raise HTTPException(404, "there is no folder of files here")
        return surface.importer, services.folder

    def importing(conn: Connection, request: Request) -> Member | None:
        # The first import creates the household, so nobody exists to be yet.
        return owner_of(conn, request, "import a file") if list_members(conn) else None

    def file_there(file: str) -> bytes:
        """The file with these contents, read again. The page sends no name and no path."""
        importer, folder = previews()
        there = read_folder(folder, importer.endings)
        for one in () if there is None else there.files:
            if not one.problem and one.id == file:
                return one.data
        raise HTTPException(404, "that file is no longer in the folder, or it has changed")

    @app.get("/api/folder")
    def folder_files(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        importer, folder = previews()
        with database() as conn:
            importing(conn, request)
            there = read_folder(folder, importer.endings)
            files = () if there is None else there.files
            added = files_added(conn, [one.id for one in files if not one.problem])
        new = [one for one in files if one.problem or one.id not in added]
        return strip_controls_value(
            {
                "path": str(folder),
                "exists": there is not None,
                "endings": list(importer.endings),
                "files": [
                    {"id": None if f.problem else f.id, "name": f.name, "problem": f.problem}
                    for f in new
                ],
                "added": len(files) - len(new),
                "others": 0 if there is None else there.others,
                "left": 0 if there is None else there.left,
            }
        )

    @app.post("/api/folder")
    def make_folder(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        _, folder = previews()
        with database() as conn:
            importing(conn, request)
        make(folder)
        return {"path": str(folder)}

    # --- memory: always this member's own, whatever the address says ---

    def memory_of(conn: Connection, request: Request) -> MemberMemory:
        return MemberMemory(conn, member_of(conn, request).id, services.trace_root)

    @app.get("/api/memory")
    def memory(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        with database() as conn:
            entries = memory_of(conn, request).list()
        return strip_controls_value(
            {"entries": [_entry(e) for e in entries], "types": [asdict(t) for t in types]}
        )

    @app.post("/api/memory")
    def add_memory(body: NoteBody, request: Request) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        agent = services.memory.agent_for(body.type, private=body.private)
        with database() as conn:
            own = memory_of(conn, request)
            return _outcome(own.add(services.kinds, body.type, body.text, agent))

    @app.post("/api/memory/{entry}/{action}")
    def change_memory(  # pyright: ignore[reportUnusedFunction]
        entry: UUID,
        action: Literal["delete", "share", "unshare"],
        body: _Body,
        request: Request,
    ) -> dict[str, Any]:
        with database() as conn:
            own = memory_of(conn, request)
            if action == "delete":
                own.delete(entry)
            elif action == "share":
                own.share(entry, types)
            else:
                name = next((e.type for e in own.list() if e.id == entry), None)
                if name is None:
                    raise MemoryUnavailable("there is no such memory, or that is done already")
                own.unshare(entry, services.memory.agent_for(name, private=True) or "")
        return {"status": "done"}

    # --- what the agent looks into ---

    # One at a time: there is one model. The last of `looks` is the one being looked into now.
    looking, looks = Background(), dict[tuple[UUID, str], Looked]()

    def inquiry(pick: str) -> tuple[Inquirer, str]:
        inquirer = surface.inquirer
        question = None if inquirer is None else inquirer.asks(pick)
        if inquirer is None or question is None:
            raise HTTPException(404, "that can't be looked into")
        return inquirer, question

    @app.get("/api/look")
    def looked(pick: str, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """How far it is, and what came of it. The page asks again and again while it waits."""
        with database() as conn:
            member = member_of(conn, request)
        inquirer, question = inquiry(pick)
        ways = inquirer.ways(pick)
        # In this order: a run that starts in between must not be taken for one that ended.
        this = looks.get((member.id, pick))
        follows = [] if this is None else [*this.follows]
        working = looking.now().state == "working"
        ended = this is None or this.found is not None or this.stopped or bool(this.problem)
        problem = "" if this is None else this.problem
        if not ended and not working:
            ended, problem = True, "It could not finish."
        shown: dict[str, Any] = {
            "question": question,
            "ways": [asdict(way) for way in ways],
            "model": services.local is not None and services.no_model() is None,
            "working": not ended,
            "at": None if this is None else this.at.isoformat(),
            "steps": [] if this is None else [asdict(step) for step in this.steps],
            "found": None,
            "stopped": this is not None and this.stopped,
            "problem": problem,
            "suggests": [],
            "follows": [],
            "follow_ups": surface.follow_ups,
            "detail": surface.wording.detail,
            "guess": surface.wording.guess,
        }
        if this is not None and this.found is not None:
            shown["found"] = found_json(this.found)
            shown["suggests"] = [*inquirer.suggests(pick)]
            for one in follows:
                lost = not one.ended and not working
                shown["follows"].append(
                    {
                        "asked": one.asked,
                        "working": not one.ended and not lost,
                        "told": None if one.told is None else told_json(one.told),
                        "stopped": one.stopped,
                        "problem": "It could not finish." if lost else one.problem,
                    }
                )
        return strip_controls_value(shown)

    @app.post("/api/look")
    def start_look(body: LookBody, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """Start, and answer at once: it takes minutes. Any member may ask, as with a question: the
        agent reads what they may read, and changes nothing."""
        with database() as conn:
            member = member_of(conn, request)
            try:
                caller = identify(conn, member, "web")
            except SessionError as error:
                raise HTTPException(503, str(error)) from None
        inquirer, _ = inquiry(body.pick)
        pack = services.pack
        if pack is None:
            raise HTTPException(409, "the agent can't be asked here")
        provider = local_now() if services.no_model() is None else None
        this = Looked(datetime.now(UTC))

        def work(watch: Callable[[int, int], bool]) -> str:
            def tell(steps: Sequence[LookedAt]) -> None:
                this.steps = steps

            root, key = services.trace_root, services.master_key
            try:
                with database() as conn:
                    this.found = inquirer.look_into(
                        body.pick,
                        conn,
                        caller,
                        root,
                        pack(),
                        provider,
                        key,
                        tell,
                        lambda: not watch(len(this.steps), 0),
                    )
                this.stopped = this.found is None
            except SurfaceError as error:
                this.problem = f"{str(error)[:1].upper()}{str(error)[1:]}."
            except Exception as error:  # nobody else hears of it, and its words can quote anything
                log.failed("POST /api/look", f"unexpected {type(error).__name__}")
                this.problem = "It could not finish. The terminal and the trace say more."
            return ""

        if not looking.start(work, lambda: begin(member.id, body.pick, this)):
            raise HTTPException(
                409, "the agent is still busy with another question; try again soon"
            )
        place = inquirer.opens(body.pick)
        return {"started": True, "opens": None if place is None else asdict(place)}

    def begin(member: UUID, pick: str, this: Looked) -> None:
        looks.pop((member, pick), None)
        while len(looks) >= MAX_LOOKS:
            looks.pop(next(iter(looks)))  # the oldest
        looks[member, pick] = this

    @app.post("/api/look/follow")
    def follow_look(body: FollowBody, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """Ask about an analysis, and answer at once, as when starting one. If it is a question that
        the agent looks into, the page is told which, and nothing starts."""
        with database() as conn:
            member = member_of(conn, request)
            try:
                caller = identify(conn, member, "web")
            except SessionError as error:
                raise HTTPException(503, str(error)) from None
        if not surface.follow_ups:
            raise HTTPException(404, "this app answers no questions about an answer")
        inquirer, _ = inquiry(body.pick)
        if (asked := inquiry_in(body.text)) is not None:
            if asked["pick"] == body.pick:  # looking again would end the conversation
                raise HTTPException(409, "that is the question answered above")
            log.sent_on(member, asked["pick"])
            return {"inquiry": asked}
        pack, this = services.pack, looks.get((member.id, body.pick))
        if pack is None or this is None or this.found is None:
            raise HTTPException(409, "that analysis is gone; look again, and then ask")
        if len(this.follows) >= MAX_FOLLOWS:
            raise HTTPException(409, f"{MAX_FOLLOWS} questions is the most for one analysis")
        about, provider = this.found, local_now() if services.no_model() is None else None
        earlier: list[Told] = []
        one = Followed(body.text.strip())

        def work(watch: Callable[[int, int], bool]) -> str:
            root, key = services.trace_root, services.master_key
            try:
                with database() as conn:
                    one.told = inquirer.follow(
                        body.pick,
                        about,
                        earlier,
                        one.asked,
                        conn,
                        caller,
                        root,
                        pack(),
                        provider,
                        key,
                        lambda: not watch(0, 0),
                    )
                one.stopped = one.told is None
            except SurfaceError as error:
                one.problem = f"{str(error)[:1].upper()}{str(error)[1:]}."
            except Exception as error:  # nobody else hears of it, and its words can quote anything
                log.failed("POST /api/look/follow", f"unexpected {type(error).__name__}")
                one.problem = "It could not finish. The terminal and the trace say more."
            return ""

        def begin_follow() -> None:
            earlier.extend(one.told for one in this.follows if one.told is not None)
            this.follows.append(one)
            if looks.get((member.id, body.pick)) is this:  # a new look may have come in between
                looks.pop((member.id, body.pick))
                looks[member.id, body.pick] = this  # the last one is the one that can be stopped

        if not looking.start(work, begin_follow):
            raise HTTPException(
                409, "the agent is still busy with another question; try again soon"
            )
        return {"inquiry": None}

    @app.post("/api/look/stop")
    def stop_look(body: LookBody, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        with database() as conn:
            member = member_of(conn, request)
        if not looking.stop(lambda: next(reversed(looks), None) == (member.id, body.pick)):
            raise HTTPException(403, "only the person who asked may stop it")
        return {"stopping": True}

    # --- asking, and traces ---

    @app.post("/api/ask")
    def ask(body: AskBody, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        with database() as conn:
            member = member_of(conn, request)
            try:
                caller = identify(conn, member, "web")
            except SessionError as error:
                raise HTTPException(503, str(error)) from None
        # Before it is read: a reader of amounts would only say that it can't tell why.
        if not body.corrections and (asked := inquiry_in(body.question)) is not None:
            log.sent_on(member, asked["pick"])
            return {"inquiry": asked}
        # The same words for "no such run" and "not yours", as when opening one.
        if body.corrects is not None and not may_correct(
            services.trace_root, member, body.corrects
        ):
            raise HTTPException(404, "the question you are correcting has no trace; ask it again")
        if services.no_app is not None:
            raise HTTPException(409, services.no_app)
        agent, reader = services.asker()
        pairs = [f"{name}={value}" for name, value in body.corrections.items()]
        outcome, _ = run_reading(
            body.question,
            agent,
            reader,
            pairs,
            services.trace_root,
            caller=caller,
            corrects=body.corrects,
        )
        # Only for what was not answered, so that a question the reader knows is never sent away.
        away = (
            None
            if outcome.result is not None or surface.elsewhere is None
            else (surface.elsewhere(body.question))
        )
        return {
            **_answer(outcome, reader),
            "inquiry": None,
            "elsewhere": None if away is None else strip_controls_value(asdict(away)),
        }

    @app.get("/api/runs")
    def runs(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        with database() as conn:
            member = member_of(conn, request)
        return {"runs": list_runs(services.trace_root, member)}

    @app.get("/api/runs/{run_id}")
    def run(run_id: UUID, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        with database() as conn:
            member = member_of(conn, request)
            sections = show_run(conn, services.kinds, services.trace_root, member, run_id)
        if sections is None:
            raise HTTPException(404, "no such run")
        return {"sections": sections, "run": one_run(services.trace_root, member, run_id)}

    @app.post("/api/runs/{run_id}/answer")
    def answer_again(run_id: UUID, request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        """The answer to a question that was asked before, worked out again from the same words and
        corrections. No amount of an earlier answer is stored, so there is none to show."""
        with database() as conn:
            member = member_of(conn, request)
            try:
                caller = identify(conn, member, "web")
            except SessionError as error:
                raise HTTPException(503, str(error)) from None
        run = one_run(services.trace_root, member, run_id)
        if run is None or not may_correct(services.trace_root, member, run_id):
            raise HTTPException(404, "that question is no longer kept; ask it again")
        if not run["again"]:
            raise HTTPException(409, "only the steps of that answer are kept; ask it again")
        if services.no_app is not None:
            raise HTTPException(409, services.no_app)
        agent, reader = services.asker()
        outcome, _ = run_reading(
            run["input"],
            agent,
            reader,
            [f"{name}={value}" for name, value in run["corrections"].items()],
            services.trace_root,
            caller=caller,
            corrects=run_id,
            kind="screen",
        )
        return {**_answer(outcome, reader), "inquiry": None, "elsewhere": None}

    @app.get("/api/promises")
    def promises(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        since = start_of_today()
        with database() as conn:
            member = member_of(conn, request)
            facts = report(conn, services.kinds, services.trace_root, member, since)
        facts["blocks"]["more"] |= log.lost_since(since)
        return facts

    # --- the page itself ---

    @app.get("/{path:path}")
    def page(path: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        found = services.static.get(f"/{path}")
        if found is None:
            raise HTTPException(404, "not found")
        headers = {"content-security-policy": policy(found.script_hashes)}
        return Response(found.body, media_type=found.media_type, headers=headers)

    # --- errors: one short line, never a stack trace or the request's own content ---

    def refused(_: Request, error: Exception) -> JSONResponse:
        return _error(400, str(error))

    for kind in (SurfaceError, ProposalError, MemoryUnavailable, FolderError):
        app.add_exception_handler(kind, refused)

    @app.exception_handler(HTTPException)
    def http_error(_: Request, error: HTTPException) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        if error.status_code in (401, 403):
            log.blocked(str(error.detail))
        return _error(error.status_code, str(error.detail))

    @app.exception_handler(RequestValidationError)
    def invalid(_: Request, error: RequestValidationError) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        return _error(422, "the request is not in the expected form")

    @app.exception_handler(TraceError)
    def no_trace(_: Request, error: TraceError) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        log.lost()
        saved = isinstance(error, SavedWithoutTrace)
        so = "but the work itself was saved" if saved else "so nothing was done"
        return _error(500, f"the trace can't be written ({error.strerror}), {so}")

    # What is traced is the endpoint as we wrote it, without the ids in the address. Not the
    # question, or the database's own words, which can quote data: nobody has checked who is asking.
    def endpoint(request: Request) -> str:
        route = request.scope.get("route")  # none if it failed before one was found
        return request.method if route is None else f"{request.method} {route.path}"

    @app.exception_handler(_NoDatabase)
    def no_database(request: Request, _: _NoDatabase) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        log.failed(endpoint(request), "could not connect to the database")
        return _error(
            503, "could not connect to the database. Is `docker compose up -d` running?", "database"
        )

    @app.exception_handler(psycopg.OperationalError)
    def database_failed(request: Request, error: psycopg.OperationalError) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        if not is_lost(error):  # it answered, e.g. a deadlock
            log.failed(endpoint(request), describe(error))
            return _error(503, "the database could not finish that. Try again.")
        # Lost partway. If it went during the commit, the change was saved. Don't guess.
        read = request.method == "GET"
        why = LOST if read else LOST_WHILE_SAVING
        log.failed(endpoint(request), why)
        return _error(503, f"{why}. Check before you try again.", "database" if read else "unsure")

    @app.exception_handler(Exception)
    def unexpected(request: Request, error: Exception) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        # Its type only. Its words can quote anything, and nobody has checked who is asking.
        log.failed(endpoint(request), f"unexpected {type(error).__name__}")
        return _error(500, "the server failed. Its terminal shows why.")

    return Guard(app, services.port, csrf_key, services.door, log.blocked, log.id)


def _last(last: LastSigned | None) -> dict[str, Any]:
    if last is None:
        return {"last": None}
    at, by = last.at.isoformat(), strip_controls(last.by)
    return {"last": {"id": str(last.id), "at": at, "by": by, "changes": last.changes}}


def _member(member: Member) -> dict[str, str]:
    return {"id": str(member.id), "name": strip_controls(member.name), "role": member.role}


def _entry(entry: Entry) -> dict[str, Any]:
    expires = None if entry.expires_at is None else entry.expires_at.isoformat()
    changed = {"id": str(entry.id), "created_at": entry.created_at.isoformat()}
    return {**asdict(entry), **changed, "expires_at": expires}


def _proposal(proposal: PendingProposal) -> dict[str, Any]:
    return strip_controls_value(
        {
            "id": str(proposal.id),
            "kind": proposal.kind,
            "payload": proposal.payload,
            "summary": [list(line) for line in proposal.summary],
            "reason": proposal.reason,
            "by_model": proposal.by_model,
            "personal": proposal.personal,
            "source": proposal.source,
            "proposed_by": proposal.proposed_by,
            "affected_rows": proposal.affected_rows,
            "expires_at": proposal.expires_at.isoformat(),
        }
    )


def _outcome(outcome: Outcome, **extra: Any) -> JSONResponse:
    status = {"done": 200, "already": 200, "refused": 403, "failed": 409}[outcome.status]
    message = strip_controls(outcome.message)
    body = {"status": outcome.status, "message": message, "changes": outcome.changes, **extra}
    if outcome.change is not None and outcome.status == "done":
        body["change"] = str(outcome.change)  # for the way back
    if status != 200:
        body["error"] = message
        if outcome.unsure:
            body["trouble"] = "unsure"
    return JSONResponse(body, status_code=status)


def _answer(outcome: ReadingResult, reader: Reader) -> dict[str, Any]:
    reading, result, help_text = outcome.reading, outcome.result, reader.fields()
    table = None if result is None else result.table
    return strip_controls_value(
        {
            "run_id": str(outcome.run_id),
            "error": outcome.error,
            "fields": []
            if reading is None
            else [
                {
                    "name": field.name,
                    "value": field.value,
                    "source": field.source,
                    "help": help_text.get(field.name, ""),
                }
                for field in reading.fields
            ],
            "missing": [] if reading is None else list(reading.missing),
            "sql": None if reading is None else reading.sql,
            "table": None
            if table is None
            else {"columns": list(table.columns), "rows": retold(table, reader)},
            "truncated": result is not None and result.truncated,
        }
    )
