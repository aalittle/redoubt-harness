"""What Redoubt Home says it answers is what it does (#59)."""

from pathlib import Path
from typing import NoReturn

import pytest
from home_maintenance.adviser import GAS
from home_maintenance.pack import build_pack
from home_world import Home, today
from test_home_page import owner
from web_world import World

from redoubt.agents import Registry
from redoubt.api.app import Services
from redoubt.app import Act, unkept
from redoubt.cli import main
from redoubt.trace import RunEnd, read_trace


def test_every_example_reaches_what_answers_it(web: World) -> None:
    pack = build_pack(web.settings, today)
    Registry().add_pack(pack)
    assert unkept(pack) == []


def test_the_page_groups_what_can_be_asked(web: World) -> None:
    shown = owner(web).http.get("/api/pack").json()["purpose"]
    assert [bool(kind["without"]) for kind in shown["answers"]] == [False, True, True, False]
    assert "{" not in str([kind["examples"] for kind in shown["answers"]])


def test_an_empty_house_leaves_out_the_example_with_a_name(home: Home) -> None:
    home.load([])
    pack = build_pack(home.settings, today)
    assert pack.purpose is not None
    assert not any("{" in one for _, examples in pack.purpose.examples() for one in examples)


@pytest.mark.parametrize(
    "asked", ["Is this a fair price?", "What is our house worth?", "Which plumber should I call?"]
)
def test_a_limit_starts_no_agent(web: World, asked: str) -> None:
    reply = owner(web).post("/api/ask", {"question": asked}).json()
    assert reply["inquiry"] is None and reply["told"]


def test_a_smell_of_gas_meets_no_limit(web: World) -> None:
    """Code answers that with what to do first, so nothing may stand before it."""
    asked = "I smell gas. Which plumber should I call?"
    assert owner(web).post("/api/ask", {"question": asked}).json()["inquiry"] is not None


def test_the_terminal_says_the_same(
    home: Home, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    home.load()
    monkeypatch.setenv("REDOUBT_DATABASE", home.settings.database)
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(home.root))
    assert main(["ask", "What can you do?"]) == 0
    said = capsys.readouterr().out
    assert "What is late?" in said and "What it can't answer:" in said and "Trace: " in said
    assert main(["ask", "What is our house worth?"]) == 2
    said = capsys.readouterr().out
    assert "nothing about its value" in said and "On the page you can ask: How expensive" in said
    assert main(["ask", "--model-sql", "What is our house worth?"]) == 2  # no way around it


def test_the_real_start_gives_the_page_the_purpose(
    home: Home, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home.load()
    monkeypatch.setenv("REDOUBT_DATABASE", home.settings.database)
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(home.root))
    given: list[Services] = []

    def stop(services: Services) -> NoReturn:
        given.append(services)
        raise KeyboardInterrupt

    monkeypatch.setattr("redoubt.api.app.create_app", stop)
    monkeypatch.setattr("redoubt.api.static.load_static", lambda *_: {"/": None})
    monkeypatch.setattr("redoubt.api.command.STATIC", tmp_path)
    with pytest.raises(KeyboardInterrupt):
        main(["web", "--port", "0"])
    assert given[0].app == "home_maintenance" and given[0].purpose is not None


def test_the_command_for_open_questions_meets_the_limits_too(
    home: Home, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    home.load()
    monkeypatch.setenv("REDOUBT_DATABASE", home.settings.database)
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(home.root))

    def no_model(_: object) -> NoReturn:
        raise AssertionError("a model was chosen")

    monkeypatch.setattr("home_maintenance.command.chosen_model", no_model)
    assert main(["house", "ask", "What is my house worth?"]) == 2
    assert "nothing about its value" in capsys.readouterr().out
    assert main(["house", "ask", "What can you do?"]) == 0


def test_work_to_add_is_turned_away_in_the_terminal_and_the_trace_says_so(
    home: Home, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    home.load()
    monkeypatch.setenv("REDOUBT_DATABASE", home.settings.database)
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(home.root))
    assert main(["house", "ask", "Add a yearly chimney check"]) == 2
    said = capsys.readouterr().out
    assert "Nothing was added" in said
    [path] = home.root.rglob(f"*{said.split('Trace: ')[1].strip()}*")
    end = read_trace(path)[-1]
    assert isinstance(end, RunEnd)
    assert (end.stop_reason, end.error) == ("stopped", "work is added on the page")


def test_the_terminal_says_what_to_do_about_gas_first(
    home: Home, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    home.load()
    monkeypatch.setenv("REDOUBT_DATABASE", home.settings.database)
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(home.root))
    main(["house", "ask", "--no-model", "Is it normal that the furnace smells of gas?"])
    assert capsys.readouterr().out.startswith(GAS)


def test_the_terminal_offers_a_change_to_an_owner_only(
    web: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    web.add_viewer()
    monkeypatch.setenv("REDOUBT_DATABASE", web.settings.database)
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(web.traces))
    for who, offered in (("Sam", True), ("vic", False)):
        assert main(["ask", "What can you do?", "--as", who]) == 0
        assert (Act.title in capsys.readouterr().out) is offered
