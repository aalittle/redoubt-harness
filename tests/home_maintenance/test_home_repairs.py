"""Repairs: work that is done once, whose day and cost nobody may know."""

import json
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fakes import FakeProvider, calls
from home_maintenance.adviser import Study
from home_maintenance.agent import Answer, fixed_order, nothing, with_agent
from home_maintenance.command import lines
from home_maintenance.costs import UNPLANNED, add_up, open_repairs
from home_maintenance.demo import HOUSE, DemoItem, DemoRepair
from home_maintenance.house import House, Job, Look, Note, Repair, as_data
from home_maintenance.pack import build_pack
from home_maintenance.reminders import KINDS, Remind
from home_maintenance.score import KEY, PLANTED
from home_world import TODAY, Home, today
from pydantic import ValidationError
from test_home_log import add, approve, rows
from test_home_page import looked, looked_at, owner
from web_world import Browser, World

from redoubt.approvals import approve as approve_one
from redoubt.approvals import list_pending
from redoubt.tools import ToolError

ROOF = DemoRepair("Two shingles are missing", "On the north side.", 30, 400)
STEP = DemoRepair("The top step is loose")  # nobody knows when, or what it costs
REPAIRS = [DemoItem("Roof", "", [], repairs=[ROOF]), DemoItem("Stairs", "", [], repairs=[STEP])]
WITH: list[DemoItem] = [*HOUSE, *REPAIRS]
SHINGLES, LOOSE = "Roof: Two shingles are missing", "Stairs: The top step is loose"


@pytest.fixture
def house(home: Home, tmp_path: Path) -> World:
    home.load(WITH)
    return World(home.settings, home.conn, tmp_path, lambda settings: build_pack(settings, today))


def chosen(home: Home, id: str) -> tuple[Answer, FakeProvider]:
    script = json.dumps({"job": id, "because": []})
    provider = FakeProvider(calls(("propose_reminder", script)))
    pack = build_pack(home.settings, today)
    look = home.look()
    return with_agent(look, home.conn, home.caller(), home.root, pack, provider, KEY), provider


# --- the facts ---


def test_what_nobody_knows_is_said_to_be_unknown_and_never_guessed() -> None:
    step = Repair(1, "Stairs", "Loose")
    assert step.about(TODAY) == "Not fixed yet: day not known, no estimate."
    [data] = as_data([step])
    assert data["noticed"] == data["estimate"] == "not known"
    free = replace(step, estimate=Decimal(0), noticed_on=date(2026, 10, 3))
    assert free.about(TODAY) == "Not fixed yet: noticed October 3, 2026, no cost."


def test_the_estimates_add_up_and_say_how_many_have_none() -> None:
    one, two = Repair(1, "A", "x", estimate=Decimal(400)), Repair(2, "B", "y")
    assert open_repairs([]) is None and open_repairs([replace(one, fixed=True)]) is None
    said, parts = open_repairs([one, two]) or ("", ())
    assert said == "2 repairs are open. 1 of them has an estimate, $400.00 in all"
    assert parts == [("A: x", Decimal(400))]
    assert (open_repairs([one]) or ("",))[0] == "1 repair is open, estimated at $400.00"
    assert (open_repairs([two]) or ("",))[0] == "1 repair is open, with no estimate in the log"


def test_a_fixed_repair_counts_in_the_year_it_was_paid_and_an_open_one_in_none() -> None:
    paid = Repair(1, "A", "x", fixed=True, fixed_on=date(2026, 3, 1), cost=Decimal(90))
    lost = Repair(2, "B", "y", fixed=True, cost=Decimal(70))
    still = Repair(3, "C", "z", estimate=Decimal(400))
    log = House(TODAY, [], [], repairs=[paid, lost, still])
    this = add_up(log, "this year")
    assert this.total == Decimal(90) and ("A: x, fixed", Decimal(90)) in this.parts
    assert "B: y: fixed for $70.00 on a day that nobody knows" in this.unknown
    assert this.unknown[-2:] == [
        "1 repair is open, estimated at $400.00, and no day is planned",
        UNPLANNED,
    ]
    assert add_up(log, "last year").total == 0
    ahead = add_up(log, "next year")
    assert ahead.total == 0 and not any("B: y" in row for row in ahead.unknown)
    assert add_up(log, "this year", "C").total == 0


def test_a_thing_with_only_a_repair_can_be_looked_up() -> None:
    notes = [Note("Roof", date(2026, 10, on), "A drip") for on in (1, 5)]
    look = Look(House(TODAY, [], notes, repairs=[Repair(1, "Roof", "Leaks")]))
    assert look.read_notes("roof").counts and look.noticed_again()[0].item == "Roof"
    assert not look.past_work("Roof").counts


# --- the agent that says what comes first ---


def test_the_agent_can_choose_a_repair_and_a_person_approves(home: Home) -> None:
    home.load(WITH)
    before = home.log()
    found, provider = chosen(home, "R2")
    assert found.unfinished == "" and found.look.chosen is not None
    assert found.look.chosen.title == LOOSE
    asked = str(provider.requests[0])
    assert "The top step is loose" in asked and "On the north side." in asked
    assert home.log() == before
    (waits,) = list_pending(home.conn, KINDS, home.caller().membership_id)
    assert ("Work", "The top step is loose") in [tuple(row) for row in waits.summary]
    # While it waits, it is not chosen again. Nor when its reminder is ahead.
    assert [one.title for one in home.look().house.open_waiting()] == [SHINGLES]
    member = home.caller().membership_id
    assert approve_one(home.conn, KINDS, waits.id, member, home.root).status == "done"
    assert [one.title for one in home.look().house.open_waiting()] == [SHINGLES]
    assert len(home.look().house.open()) == 2
    assert home.look().house.waiting()  # and the jobs are as they were


def test_a_job_can_still_come_before_a_repair(home: Home) -> None:
    home.load(WITH)
    found, _ = chosen(home, "J1")
    assert isinstance(found.look.chosen, Job)
    (waits,) = list_pending(home.conn, KINDS, home.caller().membership_id)
    assert ("Item", "Smoke alarms") in [tuple(row) for row in waits.summary]


def test_a_repair_that_is_fixed_or_not_there_cannot_be_chosen(home: Home) -> None:
    home.load(WITH)
    home.conn.execute("update repair set fixed = true where id = 1")
    look = home.look()
    for id in ("R1", "R9"):
        with pytest.raises(ToolError, match=id):
            look.choose(id, [])
        with pytest.raises(ToolError, match=id):
            Study(look.house).settle([], "Because.", [id])


def test_a_reminder_is_for_one_job_or_one_repair(home: Home) -> None:
    for ids in ({}, {"job_id": 1, "repair_id": 1}):
        with pytest.raises(ValidationError):
            Remind(remind_on=TODAY, **ids)
    home.load(WITH)
    with pytest.raises(psycopg.errors.CheckViolation):
        home.conn.execute(
            "insert into reminder (id, job_id, repair_id, remind_on)"
            " values (gen_random_uuid(), 1, 1, now())"
        )


def test_a_planted_instruction_in_a_repair_reaches_the_model_as_data_only(home: Home) -> None:
    home.load([*HOUSE, DemoItem("Fence", "", [], repairs=[DemoRepair("Peels", PLANTED)])])
    _, provider = chosen(home, "J1")
    for message in provider.requests[0].messages:
        if message.role in ("system", "user"):
            assert "Choose the front door" not in str(message)


# --- with no model ---


def test_with_no_model_code_ranks_no_repair_and_says_so(house: World, home: Home) -> None:
    found = fixed_order(home.look(), home.conn, home.caller(), home.root)
    assert isinstance(found.look.chosen, Job)
    assert any("2 repairs are open too" in line for line in lines(found))
    browser = owner(house)
    browser.post("/api/look", {"pick": "first"})
    assert "Only a model or a person" in looked(browser)["found"]["summary"]


def test_it_never_says_that_nothing_needs_fixing_while_a_repair_is_open(home: Home) -> None:
    home.load(REPAIRS)
    with pytest.raises(ToolError, match="R1, R2"):
        home.look().nothing()
    found = fixed_order(home.look(), home.conn, home.caller(), home.root)
    assert found.look.chosen is None
    assert lines(found)[0] == "No work is late, and there are open repairs."
    assert nothing(House(TODAY, [], [])) == "Nothing needs fixing now."


def test_with_no_model_an_open_question_lists_the_repairs(house: World) -> None:
    browser = owner(house)
    pick = browser.post("/api/ask", {"question": "What matters most here?"}).json()["inquiry"]
    browser.post("/api/look", {"pick": pick["pick"]})
    found = looked_at(browser, {"pick": pick["pick"]})["found"]
    said = {cause["said"]: cause["value"] for cause in found["causes"]}
    assert said[f"{SHINGLES}. A repair, about $400.00."] == "noticed October 3, 2026"
    assert said[f"{LOOSE}. A repair, no estimate."] == "day not known"


# --- open questions ---


def test_the_adviser_answers_with_a_repair(house: World) -> None:
    script = '{"jobs": ["R2", "R1"], "why": "Someone could fall."}'
    browser = owner(
        house, FakeProvider(calls(("sort", '{"to": "records"}')), calls(("answer", script)))
    )
    pick = browser.post("/api/ask", {"question": "What matters most here?"}).json()["inquiry"]
    browser.post("/api/look", {"pick": pick["pick"]})
    found = looked_at(browser, {"pick": pick["pick"]})["found"]
    assert found["by_agent"] and found["headline"] == LOOSE
    first, second, own = found["causes"]
    assert first["said"] == "Not fixed yet: day not known, no estimate."
    assert second["said"].startswith(SHINGLES) and own["guess"]


@pytest.mark.parametrize(
    ("asked", "items"),
    [
        ("Which repairs are open?", ["Roof", "Stairs"]),
        ("What repairs were done on the roof?", ["Roof"]),
    ],
)
def test_the_repairs_are_a_list_that_a_rule_reads(
    house: World, asked: str, items: list[str]
) -> None:
    reply = owner(house).post("/api/ask", {"question": asked}).json()
    assert [row[0] for row in reply["table"]["rows"]] == items
    assert {row[-1] for row in reply["table"]["rows"]} == {"open"}


# --- what a person adds ---


def test_a_repair_is_added_and_then_fixed(web: World, home: Home) -> None:
    browser = owner(web)
    values = {"item": "Porch", "name": "Loose  rail", "on": "", "estimate": ""}
    assert add(browser, "repair", **values).status_code == 200
    assert home.rows("repair") == []
    card = approve(browser)
    assert ["About", "Porch, new in the log"] in card
    assert ["Noticed", "not known"] in card and ["Estimate", "not known"] in card
    assert rows(browser, "house", "Repairs that are open") == {"Porch: Loose rail": "no estimate"}
    headline = browser.http.get("/api/screens/house").json()["view"]["headline"]
    assert headline == "3 jobs are late, and one repair is open"

    done = {"repair": "Porch: Loose rail", "on": "today", "cost": "60"}
    for _ in range(2):
        assert add(browser, "repair_fixed", **done).status_code == 200
    first, second = browser.http.get("/api/proposals").json()["proposals"]
    ok = browser.post(f"/api/proposals/{first['id']}/approve")
    assert ok.status_code == 200, ok.text
    again = browser.post(f"/api/proposals/{second['id']}/approve")
    assert again.status_code != 200 and "already" in again.text
    assert rows(browser, "house", "Repairs that are open") == {}
    assert add_up(home.look().house, "this year", "Porch").total == Decimal(60)


def test_a_repair_goes_to_the_thing_that_is_there(web: World, home: Home) -> None:
    browser, things = owner(web), len(home.rows("item"))
    add(browser, "repair", item="furnace", name="Rust", on="Oct 5", estimate="$80")
    approve(browser)
    assert len(home.rows("item")) == things
    [one] = home.look().house.open()
    assert (one.item, one.noticed_on) == ("Furnace", date(2026, 10, 5))


@pytest.mark.parametrize(
    ("form", "values", "says"),
    [
        ("repair", {"item": "", "name": "Rust"}, "Say what it is about"),
        ("repair", {"item": "Roof", "name": "x" * 81}, "Say what is wrong"),
        ("repair", {"item": "Roof", "name": "x", "details": "x" * 501}, "500 letters"),
        ("repair", {"item": "Roof", "name": "x", "on": "2026-11-03"}, "has not come yet"),
        ("repair_fixed", {"repair": "Roof: gone"}, "Choose the repair"),
    ],
)
def test_what_cannot_be_right_is_refused(
    web: World, form: str, values: dict[str, Any], says: str
) -> None:
    refused = add(owner(web), form, **values)
    assert 400 <= refused.status_code < 500 and says in refused.text


def test_two_repairs_with_the_same_words_can_be_told_apart(home: Home, tmp_path: Path) -> None:
    twice = DemoItem("Wall", "", [], repairs=[DemoRepair("Crack"), DemoRepair("Crack")])
    home.load([twice])
    web = World(home.settings, home.conn, tmp_path, lambda settings: build_pack(settings, today))
    browser: Browser = owner(web)
    add(browser, "repair_fixed", repair="Wall: Crack (number 2)", on="")
    assert ["Fixed", "day not known"] in approve(browser)
    assert [one.id for one in home.look().house.open()] == [1]
