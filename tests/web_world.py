"""The web server on any app, and a browser with its page open. The tests of the harness use it with
the garden app, and those in finance/ with the finance app."""

from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import TupleRow
from pydantic import BaseModel, ConfigDict

from redoubt.agents import AgentSpec, PackSpec, Registry
from redoubt.api.app import Services, create_app
from redoubt.api.guard import Guard
from redoubt.api.static import StaticFile
from redoubt.approvals import (
    ProposalKind,
)
from redoubt.ask import Caller, identify
from redoubt.db.settings import SUPERUSER, DbSettings
from redoubt.members import list_members
from redoubt.memory import memory_setup
from redoubt.reading import Reader
from redoubt.surface import Screen
from redoubt.trace import (
    ErrorEvent,
    ModelCall,
    RunEnd,
    RunStart,
    TraceError,
    TraceWriter,
    read_trace,
    trace_path,
)

PORT = 8321
HERE = f"http://127.0.0.1:{PORT}"
KEY = b"k" * 32


class OwnNote(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str


OWN_NOTE = ProposalKind("own_note", OwnNote, "membership", lambda *_: [])


class Browser:
    """A browser tab with our page open: it holds the cookie and sends what our frontend sends."""

    def __init__(self, app: Guard) -> None:
        self.http = TestClient(app, base_url=HERE, raise_server_exceptions=False)
        self.http.get(app.link)
        self.csrf = ""
        self.reload()

    def reload(self) -> dict[str, Any]:
        session = self.http.get("/api/session").json()
        self.csrf = session["csrf"]
        return session

    def headers(self) -> dict[str, str]:
        return {"origin": HERE, "x-csrf-token": self.csrf, "sec-fetch-site": "same-origin"}

    def post(self, path: str, body: object = None) -> Any:
        return self.http.post(path, json=body or {}, headers=self.headers())

    def shown(self, body: dict[str, Any]) -> dict[str, Any]:
        """What adds this file, once the page has shown what is new in it."""
        asked = self.post("/api/import", {**body, "sure": False})
        seen = asked.json()["question"]["preview"] if asked.status_code == 200 else None
        return {**body, "sure": True, "seal": seen["seal"] if seen else ""}

    def add(self, body: dict[str, Any]) -> Any:
        return self.post("/api/import", self.shown(body))

    def become(self, member: str) -> None:
        reply = self.post("/api/session", {"member": member})
        assert reply.status_code == 200
        self.csrf = reply.json()["csrf"]


class World:
    """The whole server, on one app and a database with no household in it yet."""

    def __init__(
        self,
        settings: DbSettings,
        conn: psycopg.Connection[TupleRow],
        root: Path,
        build: Callable[[DbSettings], PackSpec],
    ) -> None:
        self.settings, self.conn, self.traces = settings, conn, root / "traces"

        def asker() -> tuple[AgentSpec, Reader]:
            agent = build(settings).agents[0]
            assert agent.reader is not None
            return agent, agent.reader

        def screens() -> tuple[str, Sequence[Screen]]:
            pack = build(settings)
            assert pack.surface is not None
            return pack.name, pack.surface.every_screen()

        pack = build(settings)
        assert pack.surface is not None
        kinds = {kind.name: kind for kind in pack.proposal_kinds}

        self.services = Services(
            settings=settings,
            kinds={**Registry().proposal_kinds, **kinds, "own_note": OWN_NOTE},
            surface=pack.surface,
            asker=asker,
            screens=screens,
            trace_root=self.traces,
            master_key=KEY,
            port=PORT,
            memory=memory_setup(pack),
            app=pack.name,
            purpose=pack.purpose,
            static={"/": StaticFile(b"<p>hi</p>", "text/html", ("sha256-abc",))},
        )
        self.app = create_app(self.services)

    def value(self, query: str) -> Any:
        row = self.conn.execute(query.encode()).fetchone()
        return None if row is None else row[0]

    def add_viewer(self) -> str:
        return str(
            self.value(
                "with u as (insert into app_user (display_name) values ('vic') returning id)"
                " insert into membership (household_id, user_id, role)"
                " select h.id, u.id, 'viewer' from u, household h returning id"
            )
        )

    def owner(self) -> UUID:
        return self.value("select id from membership where role = 'owner'")

    def caller(self) -> Caller:
        """The owner, at the terminal."""
        (owner,) = [m for m in list_members(self.conn) if m.id == self.owner()]
        return identify(self.conn, owner, "cli")

    def blocks(self) -> str:
        return "".join(
            path.read_text() for path in self.traces.glob("*/*.jsonl") if "web" in path.read_text()
        )


def section_types(browser: Browser, id: str) -> list[tuple[str, list[str]]]:
    reply = browser.http.get(f"/api/runs/{id}")
    assert reply.status_code == 200, reply.text
    return [(s["title"], [e["type"] for e in s["events"]]) for s in reply.json()["sections"]]


# --- the facts behind the three promises ---


def promises(browser: Browser) -> dict[str, Any]:
    reply = browser.http.get("/api/promises")
    assert reply.status_code == 200, reply.text
    return reply.json()


def questions(browser: Browser) -> list[dict[str, Any]]:
    """The runs that are questions. The import that set the household up is a run too."""
    return [r for r in browser.http.get("/api/runs").json()["runs"] if r["kind"] == "question"]


def details(browser: Browser) -> list[str]:
    return [item["detail"] for item in promises(browser)["blocks"]["items"]]


def write_run(
    world: World,
    member: UUID,
    *events: tuple[type[Any], dict[str, Any]],
    kind: str = "question",
) -> Path:
    """A run's trace, written by the real writer."""
    run_id = uuid4()
    path = trace_path(world.traces, run_id, datetime.now(UTC).date())
    with TraceWriter(path, run_id) as trace:
        who = {"session_id": uuid4(), "membership_id": member, "role": "owner"}
        about = {"surface": "web", "agent": "a", "pack": "p", "user_input": "q", "kind": kind}
        trace.emit(RunStart, **who, **about, harness_version="0", eval_mode=False)
        for event_type, fields in events:
            trace.emit(event_type, **fields)
    return path


END = (
    RunEnd,
    dict(stop_reason="answered", answer=None, steps=0, tool_calls=0)
    | dict(tokens_in=0, tokens_out=0, latency_ms=0),
)
MODEL = (
    ModelCall,
    dict(step=1, provider="x", tokens_in=1, tokens_out=1, latency_ms=1, temperature=0, seed=None),
)


def without_database(world: World, owner: Browser) -> Browser:
    """The same browser and session, on a server whose database is not there."""
    down = create_app(replace(world.services, settings=replace(world.settings, port=1)))
    owner.http = TestClient(
        down, base_url=HERE, raise_server_exceptions=False, cookies=owner.http.cookies
    )
    return owner


def errors(world: World) -> list[ErrorEvent]:
    events = [e for path in world.traces.glob("*/*.jsonl") for e in read_trace(path)]
    return [e for e in events if isinstance(e, ErrorEvent)]


# --- the database lost partway, inside work that has a trace of its own ---
SAVING = "the database connection was lost, so this may or may not have been saved"
DRIVER_WORDS = ("terminating connection", "server closed", "connection is closed", "Admin")


def cut(world: World, conn: psycopg.Connection[TupleRow]) -> None:
    """End this connection from outside. The harness's own roles aren't allowed to."""
    with world.settings.connect(SUPERUSER, autocommit=True) as other:
        # The number is how many ms to wait until it is really gone.
        done = other.execute("select pg_terminate_backend(%s, 5000)", (conn.info.backend_pid,))
        assert done.fetchone() == (True,)


def cut_before(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    target: str,
    real: Callable[..., Any],
    call: int = 1,
) -> None:
    """Cut the connection just before the given call of `real`, whose first argument it is."""
    seen = 0

    def wrapped(conn: psycopg.Connection[TupleRow], *args: Any, **kwargs: Any) -> Any:
        nonlocal seen
        seen += 1
        if seen == call:
            cut(world, conn)
        return real(conn, *args, **kwargs)

    monkeypatch.setattr(target, wrapped)


def own_errors(world: World) -> list[ErrorEvent]:
    """The errors in the traces of the work itself, not in the server's own log."""
    return [e for e in errors(world) if not e.where.startswith(("GET ", "POST "))]


def assert_no_driver_words(world: World, reply: str) -> None:
    traces = "".join(path.read_text() for path in world.traces.glob("*/*.jsonl"))
    assert [w for w in DRIVER_WORDS if w in reply or w in traces] == []


def cut_at_commit(world: World, monkeypatch: pytest.MonkeyPatch, number: int = 1) -> None:
    """Cut the connection as the given transaction, counted from now, is about to commit."""
    real = psycopg.Transaction.__exit__
    seen = 0

    def wrapped(self: psycopg.Transaction, *error: Any) -> Any:
        nonlocal seen
        seen += 1
        if seen == number:
            cut(world, self.connection)
        return real(self, *error)

    monkeypatch.setattr(psycopg.Transaction, "__exit__", wrapped)


def fail_to_write(monkeypatch: pytest.MonkeyPatch, *types: type[Any]) -> None:
    """The disk is full, but only for these events."""
    real = TraceWriter.emit

    def emit(self: TraceWriter, event_type: type[Any], **fields: Any) -> Any:
        if event_type in types:
            raise TraceError(28, "No space left on device")
        return real(self, event_type, **fields)

    monkeypatch.setattr(TraceWriter, "emit", emit)


def broken_connection(*_: object) -> None:
    raise psycopg.OperationalError("the connection was lost")
