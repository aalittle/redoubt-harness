"""`redoubt evals`: the guard against outside connections, the table, and the command itself, on the
garden app's two suites."""

import json
import socket
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from garden.pack import DB as GARDEN

from redoubt.cli import main
from redoubt.db.settings import SUPERUSER, DbSettings
from redoubt.evals import EvalRun, OutsideConnection, Score, nothing_outside, run_suites, table
from redoubt.providers.base import (
    ChatRequest,
    ChatResponse,
    Route,
)


def test_nothing_outside_this_machine_is_reached() -> None:
    with nothing_outside() as tried:
        with pytest.raises(OutsideConnection):
            socket.create_connection(("192.0.2.1", 80), timeout=0.1)
        with pytest.raises(OutsideConnection):
            socket.getaddrinfo("example.com", 443)
        with socket.socket() as sock, pytest.raises(OutsideConnection):
            sock.connect_ex(("192.0.2.1", 80))
        with socket.socket() as sock, pytest.raises(OutsideConnection):
            sock.connect(("192.0.2.1", 80))
        with socket.create_server(("127.0.0.1", 0)) as server:
            socket.create_connection(server.getsockname()).close()
        assert len(tried) == 4
    before = socket.getaddrinfo
    assert before.__module__ == "socket"


def test_an_attempt_to_leave_fails_the_offline_line(tmp_path: Path) -> None:
    def chatty(run: EvalRun) -> list[Score]:
        with pytest.raises(OSError):
            socket.getaddrinfo("example.com", 443)
        return []

    pack = replace(GARDEN, evals={"chatty": chatty})
    run = EvalRun(DbSettings.__new__(DbSettings), [pack], tmp_path, None)
    assert run_suites(run, None, print)[-1].passed is False


def test_the_table_says_which_goals_were_missed() -> None:
    text = table([Score("a", "x", "1", "0", False, ["row\x1b[2J"]), Score("a", "y", "2")])
    assert "MISS  x: 1  (goal: 0)" in text and "\x1b" not in text and "y: 2" in text


class Named:
    """A model that nobody asks anything."""

    name = "quiet"
    route: Route = "local"

    def chat(self, request: ChatRequest) -> ChatResponse:
        raise AssertionError("no suite here asks it")


def databases(settings: DbSettings) -> set[str]:
    with settings.connect(SUPERUSER, database="postgres") as conn:
        return {str(row[0]) for row in conn.execute("select datname from pg_database").fetchall()}


@pytest.fixture
def evals(built_settings: DbSettings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    """Run `redoubt evals` on the garden app, and give its exit code and what it saved."""
    monkeypatch.setattr("redoubt.evals.load_settings", lambda: built_settings)
    monkeypatch.setattr("redoubt.evals.chosen_model", lambda _: Named())
    path = tmp_path / "saved" / "scores.json"

    def run(*options: str) -> tuple[int, dict[str, Any] | None]:
        code = main(["evals", "--save", str(path), *options])
        return code, json.loads(path.read_text()) if path.exists() else None

    return run


def test_the_command_runs_every_suite_and_saves_what_it_found(
    evals: Any, built_settings: DbSettings, capsys: pytest.CaptureFixture[str]
) -> None:
    before = databases(built_settings)
    code, saved = evals()
    assert databases(built_settings) == before  # each suite's own database is gone
    assert code == 1  # one goal was missed
    assert (saved["model"], saved["data"]) == ("quiet", {"beds": {"harvests": "0"}})
    assert [(s["suite"], s["passed"]) for s in saved["scores"]] == [
        ("beds", True),
        ("words", False),
        ("offline", True),
    ]
    said = capsys.readouterr().out
    assert "Running garden beds..." in said and "1 goal(s) missed" in said
    assert "MISS  asked: quiet  (goal: 1)" in said and "\x1b" not in said


def test_without_a_model_no_suite_gets_one(evals: Any) -> None:
    code, saved = evals("--without-model")
    assert code == 0 and saved["model"] is None
    assert [score["suite"] for score in saved["scores"]] == ["beds", "offline"]


def test_only_the_named_suite_runs_and_an_unknown_one_stops_it(
    evals: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    assert evals("--suite", "beds", "--suite", "nope") == (1, None)
    assert "no suite nope; known: beds, words" in capsys.readouterr().err
    code, saved = evals("--suite", "beds")
    assert code == 0 and [score["suite"] for score in saved["scores"]] == ["beds", "offline"]


def test_evals_that_can_not_reach_the_database_say_so(
    evals: Any, built_settings: DbSettings, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    down = replace(built_settings, port=1)
    monkeypatch.setattr("redoubt.evals.load_settings", lambda: down)
    assert evals("--suite", "beds") == (1, None)
    assert "the evals stopped" in capsys.readouterr().err
