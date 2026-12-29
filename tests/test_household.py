"""Making the household with the harness alone. No app is installed in these tests."""

import shlex
import threading
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from importlib.metadata import EntryPoints
from pathlib import Path
from typing import Any

import psycopg
import psycopg.errors
import pytest
from fastapi.testclient import TestClient
from psycopg.rows import TupleRow

from redoubt.api import command
from redoubt.api.promises import report
from redoubt.cli import main
from redoubt.db.bootstrap import APP_ROLE
from redoubt.db.settings import DbSettings
from redoubt.household import HouseholdError, create_household, lock_household
from redoubt.members import find_member
from redoubt.trace import Blocked, Notice, TraceError, TraceEvent, TraceWriter, read_trace

CREATE = ["household", "create", "Our home", "--owner", "Ana"]


@pytest.fixture
def no_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """As if no app were installed, with traces and keys in a folder of the test's own."""

    def none(**_: object) -> EntryPoints:
        return EntryPoints()

    monkeypatch.setattr("redoubt.cli.entry_points", none)
    monkeypatch.setattr("redoubt.db.packs.entry_points", none)
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(tmp_path / "traces"))
    monkeypatch.setenv("HOME", str(tmp_path))


@pytest.fixture
def alone(
    built_settings: DbSettings, no_app: None, monkeypatch: pytest.MonkeyPatch
) -> Iterator[psycopg.Connection[TupleRow]]:
    """An empty database, and a computer with no app installed. The database does have the finance
    tables, which the harness can't see. The first test has one without them."""
    monkeypatch.setenv("REDOUBT_DATABASE", built_settings.database)
    with built_settings.connect(APP_ROLE, autocommit=True) as conn:
        yield conn


def events(tmp_path: Path) -> list[TraceEvent]:
    return [e for path in (tmp_path / "traces").glob("*/*.jsonl") for e in read_trace(path)]


def people(conn: psycopg.Connection[TupleRow]) -> list[TupleRow]:
    return conn.execute(
        "select h.name, h.data_origin, u.display_name, m.role from membership m"
        " join household h on h.id = m.household_id join app_user u on u.id = m.user_id"
        " order by u.display_name"
    ).fetchall()


def test_from_nothing_to_two_people_with_no_app(
    fresh_settings: DbSettings,
    no_app: None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("REDOUBT_DATABASE", fresh_settings.database)
    assert main(["db", "setup"]) == 0
    with fresh_settings.connect(APP_ROLE, autocommit=True) as conn:
        assert conn.execute("select to_regclass('txn')").fetchone() == (None,)  # no app's tables
        make_two_people(conn, tmp_path, capsys)


def make_two_people(
    alone: psycopg.Connection[TupleRow], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["proposals"]) == 1
    assert "redoubt household create" in capsys.readouterr().err
    assert main(CREATE) == 0
    assert people(alone) == [("Our home", "real", "Ana", "owner")]  # real unless told otherwise
    (note,) = [e for e in events(tmp_path) if isinstance(e, Notice)]
    assert "real data" in note.text and "Ana" not in note.text

    capsys.readouterr()
    assert main(["household", "add", "Ben"]) == 0
    assert len(people(alone)) == 1  # only proposed
    proposal = capsys.readouterr().out.split()[-1]
    assert main(["approve", proposal]) == 0
    assert people(alone)[1] == ("Our home", "real", "Ben", "viewer")


def test_a_viewer_adds_nobody(
    alone: psycopg.Connection[TupleRow], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(CREATE) == 0
    assert main(["household", "add", "Ben"]) == 0
    assert main(["approve", capsys.readouterr().out.split()[-1]]) == 0
    assert main(["household", "add", "ben", "--as", "Ana"]) == 1
    assert "already a person" in capsys.readouterr().err
    assert main(["household", "add", "Eve", "--role", "owner", "--as", "Ben"]) == 1
    assert "only an owner" in capsys.readouterr().err
    assert alone.execute("select count(*) from proposal").fetchone() == (1,)
    blocks = [e for e in events(tmp_path) if isinstance(e, Blocked)]
    assert sorted(e.what for e in blocks) == ["household", "role"]
    assert all(e.by is not None and "ben" not in e.detail.lower() for e in blocks)
    # What it prints can be run as it is, by one of several people.
    assert main(["household", "add", "Eve", "--as", "Ana"]) == 0
    assert main(shlex.split(capsys.readouterr().out.split("redoubt ")[1])) == 0
    assert [row[2] for row in people(alone)] == ["Ana", "Ben", "Eve"]


def test_a_second_household_is_refused(
    alone: psycopg.Connection[TupleRow], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(CREATE) == 0
    assert main(["household", "create", "Another", "--owner", "Eve", "--made-up"]) == 1
    assert "already has a household" in capsys.readouterr().err
    assert [e.what for e in events(tmp_path) if isinstance(e, Blocked)] == ["household"]
    # The page can still confirm its promises: a trace with nothing in it would count against them.
    an_hour_ago = datetime.now(UTC) - timedelta(hours=1)
    owner = find_member(alone, "Ana")
    assert report(alone, {}, tmp_path / "traces", owner, an_hour_ago)["not_checked"] == 0
    assert people(alone) == [("Our home", "real", "Ana", "owner")]


def test_made_up_is_said_at_the_start_or_never(alone: psycopg.Connection[TupleRow]) -> None:
    assert main([*CREATE, "--made-up"]) == 0
    assert people(alone) == [("Our home", "synthetic", "Ana", "owner")]
    alone.execute("update household set data_origin = 'real'")
    with pytest.raises(psycopg.errors.InsufficientPrivilege, match="real to synthetic"):
        alone.execute("update household set data_origin = 'synthetic'")


@pytest.mark.parametrize("name", ["", "  ", "a\nb", "Sam\u200b", "x" * 61])
def test_a_name_that_can_not_be_read_makes_nothing(
    name: str, alone: psycopg.Connection[TupleRow], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["household", "create", "Our home", "--owner", name]) == 1
    assert main(["household", "create", name, "--owner", "Ana"]) == 1
    assert capsys.readouterr().err.count("visible characters") == 2
    assert people(alone) == []


def test_no_trace_means_no_household(
    alone: psycopg.Connection[TupleRow],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The disk fills up after the rows are written and before they are saved."""

    def full(*_: object, **__: object) -> None:
        raise TraceError(28, "No space left on device")

    monkeypatch.setattr(TraceWriter, "emit", full)
    assert main(CREATE) == 1
    assert "nothing was saved: No space left" in capsys.readouterr().err
    assert people(alone) == []


def test_two_at_once_make_one(
    alone: psycopg.Connection[TupleRow], built_settings: DbSettings
) -> None:
    """The second waits for the first, then finds its household. Without the lock it would find
    none, and stop on the database's index with an error nobody can read."""
    refused: list[Exception] = []

    def second() -> None:
        with built_settings.connect(APP_ROLE, autocommit=True) as conn:
            try:
                with conn.transaction():
                    create_household(conn, "Second", "Ben", "real")
            except (HouseholdError, psycopg.Error) as error:
                refused.append(error)

    other = threading.Thread(target=second)
    with alone.transaction():
        create_household(alone, "First", "Ana", "real")
        other.start()
        other.join(0.5)
        assert other.is_alive()  # it is waiting
    other.join(10)
    assert [type(error) for error in refused] == [HouseholdError]
    assert [row[0] for row in people(alone)] == ["First"]


def test_the_lock_needs_a_transaction(alone: psycopg.Connection[TupleRow]) -> None:
    with pytest.raises(RuntimeError, match="open transaction"):
        lock_household(alone)


def test_the_page_opens_with_no_app_and_says_so(
    fresh_settings: DbSettings,
    no_app: None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("REDOUBT_DATABASE", fresh_settings.database)
    assert main(["db", "setup"]) == 0
    seen: dict[str, Any] = {}
    page = tmp_path / "page"
    page.mkdir()
    (page / "index.html").write_text("<p>hi</p>")
    monkeypatch.setattr(command, "STATIC", page)
    monkeypatch.setattr(command, "_serve", lambda app, _: seen.update(app=app) or True)
    assert main(["web"]) == 0
    assert "No app is installed." in capsys.readouterr().out
    here = f"http://127.0.0.1:{command.DEFAULT_PORT}"
    http = TestClient(seen["app"], base_url=here)
    assert http.get(seen["app"].link).text == "<p>hi</p>"
    # Nobody is there yet, which is when the page has to say what to do.
    assert http.get("/api/pack").json()["no_app"] == "No app is installed."

    assert main(CREATE) == 0
    session = http.get("/api/session").json()

    def post(path: str, body: dict[str, str]) -> Any:
        return http.post(path, json=body, headers={"origin": here, "x-csrf-token": session["csrf"]})

    session = post("/api/session", {"member": session["members"][0]["id"]}).json()
    pack = http.get("/api/pack").json()
    assert (pack["no_app"], pack["letter"], pack["importer"], pack["screens"]) == (
        "No app is installed.",
        None,
        None,
        [],
    )
    asked = post("/api/ask", {"question": "how much?"})
    assert (asked.status_code, asked.json()["error"]) == (409, "No app is installed.")
