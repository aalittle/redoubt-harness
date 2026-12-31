"""`redoubt house load`: into a new household, or into one for made-up data that is here (#111)."""

from pathlib import Path

import pytest
from home_world import Home

from redoubt.cli import main
from redoubt.db.bootstrap import APP_ROLE
from redoubt.db.settings import DbSettings
from redoubt.trace import Blocked, Notice, TraceError, TraceWriter, read_trace


@pytest.fixture
def home(built_settings: DbSettings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Home:
    monkeypatch.setenv("REDOUBT_DATABASE", built_settings.database)
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(tmp_path / "traces"))
    conn = built_settings.connect(APP_ROLE, autocommit=True)
    return Home(built_settings, conn, tmp_path / "traces")


def traced(home: Home) -> list[tuple[str, str]]:
    """What the traces of loading say, and nothing of the household's own trace."""
    events = [e for path in home.root.glob("*/*.jsonl") for e in read_trace(path)]
    return [
        (event.type, event.text if isinstance(event, Notice) else event.detail)
        for event in events
        if isinstance(event, (Notice, Blocked)) and not event_of_household(event)
    ]


def event_of_household(event: Notice | Blocked) -> bool:
    return isinstance(event, Notice) and event.text.startswith("household created")


def people(home: Home) -> list[tuple[object, ...]]:
    return home.conn.execute(
        "select h.name, u.display_name, h.data_origin from membership m"
        " join household h on h.id = m.household_id join app_user u on u.id = m.user_id"
    ).fetchall()


def test_it_uses_the_household_that_is_here(home: Home) -> None:
    assert main(["household", "create", "Ours", "--owner", "Ana", "--made-up"]) == 0
    assert main(["house", "load"]) == 0
    assert people(home) == [("Ours", "Ana", "synthetic")]
    assert len(home.rows("job")) == 7
    assert traced(home) == [("notice", "a made-up house was loaded, with 7 jobs")]
    owners = home.conn.execute("select count(*) from item join household h on h.id = household_id")
    assert owners.fetchone() == (len(home.rows("item")),)


def test_with_no_household_it_makes_one(home: Home) -> None:
    assert main(["house", "load", "--if-empty"]) == 0
    assert people(home) == [("Sample house (made up)", "Sam", "synthetic")]


@pytest.mark.parametrize("option", [[], ["--if-empty"]])
def test_made_up_work_never_goes_among_real_data(
    home: Home, capsys: pytest.CaptureFixture[str], option: list[str]
) -> None:
    assert main(["household", "create", "Ours", "--owner", "Ana"]) == 0
    assert main(["house", "load", *option]) == (0 if option else 1)
    said = "".join(capsys.readouterr())
    assert "for real data" in said and "Loaded" not in said
    assert [(kind, "for real data" in said) for kind, said in traced(home)] == [("blocked", True)]
    assert home.rows("item") == [] and people(home) == [("Ours", "Ana", "real")]


@pytest.mark.parametrize("option", [[], ["--if-empty"]])
def test_a_house_log_that_is_here_stays_as_it_is(
    home: Home, capsys: pytest.CaptureFixture[str], option: list[str]
) -> None:
    assert main(["house", "load"]) == 0
    was = home.log()
    capsys.readouterr()
    assert main(["house", "load", *option]) == (0 if option else 1)
    assert "there is a house log already" in "".join(capsys.readouterr())
    assert sorted(kind for kind, _ in traced(home)) == sorted(
        ["notice", "notice" if option else "blocked"]
    )
    assert home.log() == was


def test_with_no_trace_nothing_is_loaded(home: Home, monkeypatch: pytest.MonkeyPatch) -> None:
    def full(*_: object, **__: object) -> None:
        raise TraceError(28, "No space left on device")

    monkeypatch.setattr(TraceWriter, "emit", full)
    assert main(["house", "load"]) == 1
    assert home.rows("item") == [] and people(home) == []
