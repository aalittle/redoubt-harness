"""The page of costs, and the late work in Review."""

import re
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from home_maintenance.cost_screen import Paid, as_pick, beside_before, divided, month
from home_maintenance.pack import build_pack
from home_world import Home, today
from web_world import Browser, World

from redoubt.tools import ToolError, ToolResult

GUTTERS = "Gutters: Clear the leaves"


@pytest.fixture
def owner(web: World) -> Browser:
    browser = Browser(web.app)
    browser.become(str(web.owner()))
    return browser


def view(browser: Browser, screen: str, pick: str | None = None) -> dict[str, Any]:
    shown = browser.http.get(f"/api/screens/{screen}", params={"pick": pick} if pick else None)
    assert shown.status_code == 200, shown.text
    assert shown.json()["error"] is None
    return shown.json()["view"]


def blocks(seen: dict[str, Any], kind: str) -> list[dict[str, Any]]:
    return [block for block in seen["blocks"] if block["type"] == kind]


def behind(browser: Browser, screen: str, question: str, pick: str | None = None) -> dict[str, Any]:
    params = {"pick": pick} if pick else None
    return browser.http.get(f"/api/screens/{screen}/{question}", params=params).json()


def test_a_month_is_found_across_a_year() -> None:
    assert month(date(2026, 1, 31), -1) == date(2025, 12, 1)
    assert month(date(2026, 11, 2), 2) == date(2027, 1, 1)
    assert month(date(2026, 12, 31)) == date(2026, 12, 1)


def test_a_cost_comes_to_the_rows_behind_it_and_to_its_months(web: World, owner: Browser) -> None:
    seen = view(owner, "costs")
    since, before = blocks(seen, "figure")
    assert since["label"] == "Since December 2025"
    # 210, 32, 145, 32, 175 and 35 dollars. The dryer's vent was cleaned at no known cost.
    paid = sum(int(v) for v in re.findall(r"\d+", since["value"].replace(".00", "")))
    for question, figure in (("since", since), ("before", before)):
        rows = behind(owner, "costs", question)
        assert f"${rows['total']['value']}" == figure["value"]
        assert figure["note"].startswith(f"Work was done {len(rows['table']['rows'])} times")
    assert "1 of them with no cost" in since["note"]
    (months,) = blocks(seen, "past")
    assert len(months["steps"]) == 12
    assert [months["steps"][at]["label"] for at in (0, -1)] == ["December 2025", "November 2026"]
    assert [step["unfinished"] for step in months["steps"]] == [False] * 11 + [True]
    assert sum(step["size"] for step in months["steps"]) == paid > 0
    (parts,) = blocks(seen, "listing")
    assert sum(row["size"] for row in parts["rows"]) == paid


def test_two_years_stand_beside_each_other_with_every_cost_once(web: World, owner: Browser) -> None:
    seen = view(owner, "costs")
    (bars,) = blocks(seen, "bars")
    figures = blocks(seen, "figure")[:2]
    assert len(bars["bars"]) == 2
    for bar, figure in zip(bars["bars"], figures, strict=True):
        assert bar["value"] == f"{figure['value']} paid"
        total = sum(Decimal(str(part["size"])) for part in bar["parts"])
        assert f"${total:,.2f}" == figure["value"]
    now, before = ([part["label"] for part in bar["parts"]] for bar in bars["bars"])
    assert now == before  # so that a thing has one place and one color


def test_bars_need_two_years_and_put_the_small_things_together() -> None:
    def paid(*costs: int) -> list[Paid]:
        day = date(2026, 5, 1)
        return [Paid(day, f"Thing {at}: Job", Decimal(c)) for at, c in enumerate(costs)]

    items = [f"Thing {at}" for at in range(9)]
    assert beside_before(paid(5), [], items, "Since May") is None
    found = beside_before(paid(0, 9, 8, 7, 6, 5, 4, 3, 2), paid(50), items, "Since May")
    assert found is not None
    now, before = found.bars
    # The largest cost of the year before has its name, though it cost nothing since.
    named = [f"Thing {at}" for at in (1, 2, 3, 4, 5, 0)]
    for bar in (now, before):
        assert [part.label for part in bar.parts] == [*named, "3 other things"]
    assert [part.size for part in now.parts] == [9, 8, 7, 6, 5, 0, 9]
    assert [part.size for part in before.parts] == [0, 0, 0, 0, 0, 50, 0]


def test_the_drawing_has_every_cost_once_and_one_thing_alone_has_none(
    web: World, owner: Browser
) -> None:
    seen = view(owner, "costs")
    (flow,) = blocks(seen, "flow")
    (parts,) = blocks(seen, "listing")
    assert flow["size"] == sum(row["size"] for row in parts["rows"])
    # Each is as in the list under it, where a job has its thing's name before it.
    drawn = {
        f"{branch['label']}: {part['label']}": part["value"]
        for branch in flow["branches"]
        for part in branch["parts"]
    }
    assert drawn == {row["label"]: row["value"] for row in parts["rows"]}
    sizes = [branch["size"] for branch in flow["branches"]]
    assert sizes == sorted(sizes, reverse=True)
    assert blocks(view(owner, "costs", as_pick("Furnace")), "flow") == []


def test_the_small_ones_are_together_in_the_drawing() -> None:
    items = [f"Thing {at}" for at in range(1, 10)]
    on = date(2026, 5, 1)
    paid = [Paid(on, f"{item}: Fix it", Decimal(100 - at)) for at, item in enumerate(items)]
    paid += [Paid(on, f"Thing 1: Job {at}", Decimal(at)) for at in range(1, 6)]
    paid.append(Paid(on, "Thing 2: Look at it", None))
    flow = divided(paid, items, "Paid")
    assert flow is not None
    assert [one.label for one in flow.branches] == [*items[:6], "3 other things"]
    assert [part.label for part in flow.branches[0].parts] == ["Fix it", "Job 5", "Job 4", "3 more"]
    assert [part.label for part in flow.branches[-1].parts] == items[6:]
    assert flow.size == sum(one.cost for one in paid if one.cost)


def test_the_costs_of_one_thing_leave_out_the_others(web: World, owner: Browser) -> None:
    (filters,) = blocks(view(owner, "costs"), "filters")
    (word,) = filters["words"]
    furnace = next(one["pick"] for one in word["options"] if one["label"] == "Furnace")
    seen = view(owner, "costs", furnace)
    assert seen["headline"] == "What the furnace cost"
    assert blocks(seen, "filters")[0]["words"][0]["chosen"] == furnace
    rows = behind(owner, "costs", "since", furnace)["table"]["rows"]
    assert rows and all(what.startswith("Furnace: ") for _, what, _ in rows)
    assert all(row["label"].startswith("Furnace: ") for row in blocks(seen, "listing")[0]["rows"])


def test_what_the_browser_sends_is_only_compared_with_the_log(web: World, owner: Browser) -> None:
    for pick in ("one-Boat", "one-' OR 1=1 --", "x"):
        reply = owner.http.get("/api/screens/costs", params={"pick": pick})
        assert reply.status_code == 404


def test_any_name_of_a_thing_can_be_chosen(web: World, owner: Browser, home: Home) -> None:
    name = "Dad's No. 2 pump"
    home.conn.execute("update item set name = %s where name = 'Furnace'", (name,))
    seen = view(owner, "costs", as_pick(name))
    assert "." not in as_pick(name) and seen["headline"] == "What the dad's no. 2 pump cost"
    assert blocks(seen, "figure")[0]["value"].startswith("$")


def test_a_cost_that_nobody_wrote_down_is_never_zero(web: World, owner: Browser) -> None:
    dryer = view(owner, "costs", as_pick("Dryer"))
    since, _ = blocks(dryer, "figure")
    assert since["value"] == "Not known"
    assert blocks(dryer, "past") == [] and blocks(dryer, "listing") == []


def test_a_repair_counts_once_it_is_fixed(web: World, owner: Browser, home: Home) -> None:
    thing = home.conn.execute("select id from item where name = 'Dryer'").fetchone()
    assert thing is not None
    home.conn.execute(
        "insert into repair (item_id, name, estimate_cents) values (%s, 'New belt', 9000)", thing
    )
    seen = view(owner, "costs", as_pick("Dryer"))
    assert blocks(seen, "figure")[-1]["value"] == "$90.00"  # an estimate, and not yet paid
    assert blocks(seen, "figure")[0]["value"] == "Not known"
    home.conn.execute(
        "update repair set fixed = true, fixed_on = %s, cost_cents = 7550", (today(),)
    )
    seen = view(owner, "costs", as_pick("Dryer"))
    assert [one["value"] for one in blocks(seen, "figure")][:1] == ["$75.50"]
    assert len(blocks(seen, "figure")) == 2
    assert blocks(seen, "past")[0]["steps"][-1]["value"] == "$75.50"


def test_to_do_asks_about_late_work_and_one_press_proposes_it(
    web: World, owner: Browser, home: Home
) -> None:
    assert owner.http.get("/api/needs").json()["count"] == 3
    seen = view(owner, "to_do")
    (notices,) = blocks(seen, "notices")
    assert len(notices["items"]) == 3
    one = next(item for item in notices["items"] if item["label"] == GUTTERS)
    assert one["detail"].startswith("35 days late. Last done on April 1, 2026.")
    times = behind(owner, "to_do", one["question"])["table"]["rows"]
    assert [row[0] for row in times] == ["2026-04-01", "2025-09-08"]
    before = home.log()
    assert owner.post(f"/api/forms/{one['form']}", {"values": one["values"]}).status_code == 200
    assert home.log() == before
    (waits,) = owner.http.get("/api/proposals").json()["proposals"]
    assert ["Work", GUTTERS] in waits["summary"] and ["Cost", "not known"] in waits["summary"]
    assert owner.post(f"/api/proposals/{waits['id']}/approve").status_code == 200
    (notices,) = blocks(view(owner, "to_do"), "notices")
    assert GUTTERS not in [item["label"] for item in notices["items"]]
    assert owner.http.get("/api/needs").json()["count"] == 2


def test_a_press_the_next_morning_records_that_morning(home: Home, tmp_path: Any) -> None:
    """Review can stay open overnight. The button says today, so it means the day of the press."""
    home.load()
    now = [today()]
    web = World(
        home.settings, home.conn, tmp_path, lambda settings: build_pack(settings, lambda: now[0])
    )
    browser = Browser(web.app)
    browser.become(str(web.owner()))
    (notices,) = blocks(view(browser, "to_do"), "notices")
    one = notices["items"][0]
    now[0] = date(2026, 11, 3)
    assert browser.post(f"/api/forms/{one['form']}", {"values": one["values"]}).status_code == 200
    (waits,) = browser.http.get("/api/proposals").json()["proposals"]
    assert "November 3, 2026" in [value for _, value in waits["summary"]]


def test_to_do_lists_what_comes_up_and_does_not_count_it(web: World, owner: Browser) -> None:
    (coming,) = blocks(view(owner, "to_do"), "suggestions")
    assert [item["label"] for item in coming["items"]] == [
        "Water heater: Check and flush the tank",
        "Smoke alarms: Test each alarm",
    ]
    assert coming["items"][0]["about"]["said"][1]["text"] == "November 17, 2026"
    assert coming["items"][0]["opens"] == "work"
    assert "comes up" not in owner.http.get("/api/needs").text


def test_an_empty_list_says_that_work_with_a_reminder_is_not_in_it(
    web: World, owner: Browser, home: Home
) -> None:
    """The jobs are still due. A reminder for each is only why they are not listed."""
    home.conn.execute(
        "insert into reminder (id, job_id, remind_on, made_at)"
        " select gen_random_uuid(), id, '2026-11-30', now() from job"
    )
    (coming,) = blocks(view(owner, "to_do"), "suggestions")
    assert coming["items"] == []
    assert coming["none"] == "No other work without a reminder is due in the next month."


def test_a_question_about_another_job_is_refused(web: World, owner: Browser) -> None:
    for id in ("times-999", "times-1; select 1", "else"):
        assert owner.http.get(f"/api/screens/to_do/{id}").status_code == 404


def test_a_log_that_cant_be_read_is_never_an_empty_list(
    web: World, owner: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(settings: object, sql: str) -> ToolResult:
        raise ToolError("the query took too long")

    monkeypatch.setattr("home_maintenance.pack.as_read_role", broken)
    assert owner.http.get("/api/needs").json()["count"] is None
    shown = owner.http.get("/api/screens/to_do").json()
    assert shown["view"] is None and "can't be read" in shown["error"]
    assert blocks(view(owner, "costs"), "figure") == []


def test_an_empty_house_has_no_costs_and_nothing_late(home: Home, tmp_path: Any) -> None:
    home.load([])
    web = World(home.settings, home.conn, tmp_path, lambda settings: build_pack(settings, today))
    browser = Browser(web.app)
    browser.become(str(web.owner()))
    assert view(browser, "costs")["headline"] == "There are no costs yet"
    (coming,) = view(browser, "to_do")["blocks"]
    assert coming["items"] == [] and coming["state"]["said"] == ["No work is in the log yet."]
    assert browser.http.get("/api/needs").json()["count"] == 0
