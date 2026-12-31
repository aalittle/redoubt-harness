"""The Agent screen: its limits, and the saved results of `redoubt evals`."""

import json
from pathlib import Path

from redoubt.api.agent import agent_json, latest_tests, limits
from redoubt.db.bootstrap import APP_ROLE
from redoubt.db.settings import DbSettings
from redoubt.household import create_household
from redoubt.surface import Record


def saved(folder: Path, name: str, started: str, **changed: object) -> None:
    score = {"suite": "s", "measures": "m", "result": "1", "goal": "0", "passed": False}
    body = {"started": started, "machine": "M", "model": None, "scores": [score], "data": {}}
    (folder / name).write_text(json.dumps({**body, **changed}))


def test_the_newest_saved_result_is_shown_by_the_time_inside_it(tmp_path: Path) -> None:
    saved(tmp_path, "z.json", "2026-12-01T00:00:00+00:00")
    saved(tmp_path, "a.json", "2026-12-20T00:00:00+00:00")
    found = latest_tests(tmp_path)
    assert found["latest"]["started"].startswith("2026-12-20") and found["unread"] == 0
    assert "data" not in found["latest"]


def test_a_result_that_can_not_be_read_is_mentioned(tmp_path: Path) -> None:
    saved(tmp_path, "good.json", "2026-12-01T00:00:00+00:00")
    saved(tmp_path, "no_zone.json", "2026-12-02T00:00:00")
    saved(tmp_path, "no_scores.json", "2026-12-02T00:00:00+00:00", scores=None)
    (tmp_path / "cut.json").write_text('{"started": ')
    (tmp_path / "deep.json").write_text("[" * 100_000)
    found = latest_tests(tmp_path)
    assert found["latest"]["started"].startswith("2026-12-01") and found["unread"] == 4
    nothing = {"latest": None, "unread": 0}
    assert latest_tests(tmp_path / "missing") == latest_tests(None) == nothing


def test_the_scores_of_one_suite_are_only_from_a_run_with_a_model(tmp_path: Path) -> None:
    """Without a model, a suite measures only what code does, which says nothing of an agent."""
    of = {"measures": "m", "result": "1", "goal": "", "passed": None}
    both = [{**of, "suite": "months"}, {**of, "suite": "other"}]
    saved(tmp_path, "a.json", "2026-12-01T00:00:00+00:00", scores=both, model="R7B")
    saved(tmp_path, "b.json", "2026-12-02T00:00:00+00:00", scores=both)
    saved(tmp_path, "c.json", "2026-12-03T00:00:00+00:00", scores=both[1:], model="R7B")
    latest = latest_tests(tmp_path, "months")["latest"]
    assert latest["started"].startswith("2026-12-01")
    assert [score["suite"] for score in latest["scores"]] == ["months"]
    assert latest_tests(tmp_path, "none")["latest"] is None


def test_an_app_shows_the_scores_of_its_own_suites(tmp_path: Path) -> None:
    of = {"measures": "m", "result": "1", "goal": "", "passed": None}
    both = [{**of, "suite": "beds"}, {**of, "suite": "house"}]
    saved(tmp_path, "a.json", "2026-12-01T00:00:00+00:00", scores=both)
    saved(tmp_path, "b.json", "2026-12-02T00:00:00+00:00", scores=both[1:])
    latest = latest_tests(tmp_path, suites=["beds", "words"])["latest"]
    assert latest["started"].startswith("2026-12-01")
    assert [score["suite"] for score in latest["scores"]] == ["beds"]
    assert latest_tests(tmp_path, suites=[])["latest"] is None


def test_the_cloud_limit_says_what_is_true_now(built_settings: DbSettings) -> None:
    with built_settings.connect(APP_ROLE) as conn, conn.transaction():
        member = create_household(conn, "Home", "ann", "real")
        assert (
            "real data never goes to one"
            in dict(limits(conn, member))["Use a model on the internet"]
        )
        shown = agent_json(conn, Record(limits=[("Fly", "Never")]), member, None)
        named = agent_json(conn, Record(), member, None, model="mini, run by another program")
    assert shown["limits"][-1] == {"what": "Fly", "allowed": "Never"} and len(shown["limits"]) == 4
    assert named["limits"][-1]["allowed"] == "Yes: mini, run by another program"


def test_made_up_data_goes_to_the_cloud_only_after_a_yes(built_settings: DbSettings) -> None:
    with built_settings.connect(APP_ROLE) as conn, conn.transaction():
        member = create_household(conn, "Home", "ann", "synthetic")
        assert "not turned it on" in dict(limits(conn, member))["Use a model on the internet"]
        conn.execute("update membership set api_opt_in = true")
        assert "Only when you ask" in dict(limits(conn, member))["Use a model on the internet"]
