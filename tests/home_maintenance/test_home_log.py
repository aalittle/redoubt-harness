"""What a person adds to the house log on the page: a note, work, and work that was done."""

from datetime import date
from typing import Any

import pytest
from home_maintenance.log import read_cost, read_day
from home_maintenance.pack import build_pack
from home_world import TODAY, Home, today
from web_world import Browser, World

from redoubt.db.packs import PackDb
from redoubt.surface import SurfaceError

FILTER = "Furnace: Change the filter"


@pytest.fixture
def owner(web: World) -> Browser:
    browser = Browser(web.app)
    browser.become(str(web.owner()))
    return browser


def add(browser: Browser, form: str, **values: str) -> Any:
    return browser.post(f"/api/forms/{form}", {"values": values})


def approve(browser: Browser) -> list[list[str]]:
    """The one that waits. Returns what its card said."""
    (waits,) = browser.http.get("/api/proposals").json()["proposals"]
    assert browser.post(f"/api/proposals/{waits['id']}/approve").status_code == 200
    return waits["summary"]


def take_back(browser: Browser, asked: Any) -> None:
    assert add(browser, asked["undo"], change=asked["proposal"]).status_code == 200
    approve(browser)


def done(browser: Browser) -> dict[str, list[str]]:
    """The newest time of each work, as the Done tab has it."""
    rows = browser.http.get("/api/screens/work").json()["view"]["blocks"][1]["rows"]
    return {row["name"]: [cell["value"] for cell in row["cells"]] for row in reversed(rows)}


def rows(browser: Browser, screen: str, label: str) -> dict[str, str]:
    view = browser.http.get(f"/api/screens/{screen}").json()["view"]
    [one] = [b for b in view["blocks"] if b["type"] == "listing" and b["label"] == label]
    return {row["label"]: row["value"] for row in one["rows"]}


def test_a_note_goes_in_the_log_and_the_agents_checks_find_it(
    web: World, owner: Browser, home: Home
) -> None:
    before = home.log()
    said = "It rattles\n when it starts"
    asked = add(owner, "note", item="Furnace", said=said, on="yesterday").json()
    assert asked["said"] == "The note about Furnace is in the log." and not asked["mendable"]
    assert home.log() == before
    assert ["Noticed", "It rattles when it starts"] in approve(owner)
    assert rows(owner, "house", "What was noticed")["Furnace: It rattles when it starts"] == (
        "November 1, 2026"
    )
    found = home.look().read_notes("Furnace")
    assert found.rows == ("November 1, 2026: It rattles when it starts",)
    take_back(owner, asked)
    assert home.log() == before


def test_work_that_comes_back_is_added_from_the_list_and_taken_back(
    web: World, owner: Browser, home: Home
) -> None:
    before = home.log()
    values = {"item": "Porch", "name": "Oil it", "every": "every year", "risk": "damage"}
    never = add(owner, "work_list_add_job", **values, on="").json()
    assert never["said"] == "Porch: Oil it is on the list. It is due now."
    approve(owner)
    take_back(owner, never)
    assert home.log() == before  # the thing that came with it is gone too
    asked = add(owner, "work_list_add_job", **values, on="October 5, 2026").json()
    assert asked["said"] == "Porch: Oil it is on the list. It is due on October 5, 2027."
    approve(owner)
    [job] = [one for one in home.look().house.jobs if one.item == "Porch"]
    assert job.done == (date(2026, 10, 5),)
    take_back(owner, asked)
    assert home.log() == before


def test_all_that_is_added_is_added_in_the_work_list(
    web: World, owner: Browser, home: Home
) -> None:
    def offered() -> list[str]:
        blocks = owner.http.get("/api/screens/work").json()["view"]["blocks"]
        return [one["label"] for one in (blocks[0]["adding"], *blocks[0]["also"])]

    assert offered() == ["Add a repair", "Add work that comes back", "Add a note"]
    for table in ("reminder", "work", "noticed", "repair", "job", "item"):
        home.conn.execute(f"delete from {table}".encode())
    assert offered() == ["Add a repair", "Add work that comes back"]  # nothing to note about


def test_work_that_was_done_is_no_longer_late_and_its_cost_is_kept(
    web: World, owner: Browser, home: Home
) -> None:
    assert FILTER in rows(owner, "house", "Late, or due soon")
    before = home.log()
    assert add(owner, "work_done", job=FILTER, on="Nov 2", cost="$1,034.50").status_code == 200
    assert home.log() == before
    card = approve(owner)
    assert ["Work", FILTER] in card and ["Cost", "$1,034.50"] in card
    assert FILTER not in rows(owner, "house", "Late, or due soon")
    assert done(owner)[FILTER] == ["November 2, 2026", "$1,034.50"]
    asked = owner.post("/api/ask", {"question": "When was the furnace last done?"}).json()
    assert asked["table"]["rows"][0][-1] == "1034.50"


def test_a_cost_that_nobody_knows_is_not_zero(web: World, owner: Browser, home: Home) -> None:
    for job, cost in ((FILTER, ""), ("Gutters: Clear the leaves", "0")):
        assert add(owner, "work_done", job=job, on="today", cost=cost).status_code == 200
        approve(owner)
    assert done(owner)[FILTER] == ["November 2, 2026", ""]
    assert done(owner)["Gutters: Clear the leaves"] == ["November 2, 2026", "$0"]


def test_the_same_work_on_the_same_day_is_refused(web: World, owner: Browser, home: Home) -> None:
    for _ in range(2):
        add(owner, "work_done", job=FILTER, on="today")
    first, second = owner.http.get("/api/proposals").json()["proposals"]
    assert owner.post(f"/api/proposals/{first['id']}/approve").status_code == 200
    refused = owner.post(f"/api/proposals/{second['id']}/approve")
    assert refused.status_code != 200 and "already" in refused.text


def test_work_that_is_done_settles_its_reminder_and_a_later_one_stands(
    web: World, owner: Browser, home: Home
) -> None:
    job = web.value("select id from job where name = 'Change the filter'")

    def remind(on: str) -> None:
        # What an approved reminder is, made after everything before it.
        home.conn.execute(
            "insert into reminder (id, job_id, remind_on, made_at)"
            " values (gen_random_uuid(), %s, %s, clock_timestamp())",
            (job, on),
        )

    remind("2026-11-07")
    assert rows(owner, "house", "Reminders") == {FILTER: "November 7, 2026"}
    # Work from long ago that is only now written down says nothing about the reminder.
    add(owner, "work_done", job=FILTER, on="2025-01-05")
    approve(owner)
    assert rows(owner, "house", "Reminders") == {FILTER: "November 7, 2026"}
    add(owner, "work_done", job=FILTER, on="today")
    approve(owner)
    assert rows(owner, "house", "Reminders") == {}
    remind("2026-12-05")
    assert rows(owner, "house", "Reminders") == {FILTER: "December 5, 2026"}


@pytest.mark.parametrize(
    ("form", "values", "says"),
    [
        ("note", {"item": "Furnace", "said": "Hm", "on": "tomorrow"}, "Type the day like this"),
        ("note", {"item": "Furnace", "said": "Hm", "on": "2026-11-03"}, "has not come yet"),
        ("note", {"item": "Roof", "said": "Hm", "on": "today"}, "Choose a thing"),
        ("note", {"item": "Furnace", "said": " \n ", "on": "today"}, "Say what you noticed"),
        ("note", {}, "Say what you noticed"),
        ("work_done", {"job": FILTER, "on": "today", "cost": "-5"}, "Type the cost like this"),
        ("work_done", {"job": FILTER, "on": "today", "cost": "9" * 30}, "at most"),
        ("work_done", {"job": "Roof: Mend it", "on": "today"}, "Choose the work"),
    ],
)
def test_what_cannot_be_right_is_refused_before_it_is_a_proposal(
    owner: Browser, form: str, values: dict[str, str], says: str
) -> None:
    refused = add(owner, form, **values)
    assert 400 <= refused.status_code < 500 and says in refused.text
    assert owner.http.get("/api/proposals").json()["proposals"] == []


def test_a_day_and_a_cost_are_read_as_people_type_them() -> None:
    for text in ("2026-10-05", "October 5, 2026", "oct 5", "5 October", "5 Oct 2026"):
        assert read_day(text, TODAY) == date(2026, 10, 5), text
    assert read_day("December 24", TODAY) == date(2025, 12, 24)  # the last one there was
    for text, cents in (("85", 8500), ("85.5", 8550), ("$1,200.05", 120005), ("0", 0), (" ", None)):
        assert read_cost(text) == cents
    for text in ("1,20", "eighty", "NaN", "1e3", "٣"):
        with pytest.raises(SurfaceError):
            read_cost(text)


def test_only_an_owner_can_add(web: World) -> None:
    viewer = Browser(web.app)
    viewer.become(web.add_viewer())
    refused = add(viewer, "note", item="Furnace", said="Hm", on="today")
    assert refused.status_code == 400 and "only an owner" in refused.text
    pack = viewer.http.get("/api/pack").json()
    assert [screen["name"] for screen in pack["screens"]] == ["work", "costs"]


def test_the_agent_has_no_tool_that_adds_to_the_log(packs: list[PackDb], home: Home) -> None:
    pack = build_pack(home.settings, today)
    writes = [tool.name for tool in pack.tools if tool.effect == "propose_write"]
    assert writes == ["propose_reminder"]
