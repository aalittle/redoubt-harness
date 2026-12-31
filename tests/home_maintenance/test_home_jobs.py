"""Work that comes back: added from advice or by typing, and only once a person approves it."""

import json
from datetime import date
from typing import Any

import pytest
from fakes import FakeProvider, calls
from home_maintenance.drafting import asked_to_add, draft
from home_maintenance.often import in_words, often
from home_world import TODAY, Home
from test_home_page import looked_at, owner
from web_world import Browser, World

ITEMS = ["Water heater", "Gutters", "Smoke alarms"]


@pytest.mark.parametrize(
    ("text", "days"),
    [
        ("Sweep it every fall", 365),
        ("Once a year, look at it", 365),
        ("Test it twice a year", 180),
        ("Test it three times a year", 120),
        ("Every 6 to 12 months", 180),  # the earlier one: too often does less harm
        ("every other month", 60),
        ("Replace it every 5 years", 1825),
        ("a yearly check", 365),
        ("Test monthly", 30),
        ("A tank lasts about 10 years", None),
        ("every few months", None),
        ("every day0", None),
        # The shorter gap, or none: one that is too long does harm.
        ("Clean it three to four times a year", 90),
        ("Clean it once or twice a year", 180),
        ("every 2 years or 6 months", 180),
        ("Clean it every spring and fall", 180),
        ("Clean it semi-monthly", 15),
        ("Clean it twice monthly", 15),
        ("Clean it 2 times yearly", 180),
        ("Inspect it bi-annually", None),
        ("Change it bi-weekly", None),
        ("Test the alarms monthly and replace the batteries once a year", None),
        ("Replace alarms every 10 years and test them monthly", None),
        ("Clean the gutters every spring and late fall", 180),
        ("Clean the gutters every year in spring and fall", None),
        ("Clean the gutters every spring and before every fall", None),
        ("Clean the gutters twice a year, in spring and fall", 180),
        ("Clean the gutters every fall, and it may last", 365),
        ("a semi annual service", 180),
        ("a bi annual service", None),
        ("Change it once every 3 months", 90),
        ("Change it once every other month", 60),
    ],
)
def test_words_say_how_often(text: str, days: int | None) -> None:
    found = often(text)
    assert (None if found is None else found[0]) == days


def test_how_often_is_said_the_way_it_is_read() -> None:
    assert [in_words(days) for days in (365, 730, 180, 30, 14, 5)] == [
        *("every year", "every 2 years", "every 6 months", "every month", "every 2 weeks"),
        "every 5 days",
    ]
    for days in range(1, 7301):
        assert often(in_words(days)) == (days, " ")


def filled(text: str, repeats: bool = False) -> list[str] | None:
    made = draft(text, ITEMS, repeats=repeats)
    return None if made is None else [field.default for field in made.fields][:4]


@pytest.mark.parametrize(
    ("text", "fields"),
    [
        (
            "Have the chimney inspected every fall.",
            ["Chimney", "Have the chimney inspected in fall", "every year", "danger"],
        ),
        (
            "Once a year, look at the anode rod, which rusts first (J4).",
            ["Anode rod", "Look at the anode rod", "every year", "damage"],
        ),
        # A thing that the log has is named as the log names it.
        (
            "Flush the water heater tank yearly",
            ["Water heater", "Flush the water heater tank", "every year", "damage"],
        ),
        ("a yearly chimney check", ["Chimney", "Chimney check", "every year", "danger"]),
        ("A tank lasts about 10 years.", None),
        # It comes back, and is no work.
        ("Pipes freeze every winter", None),
        ("A water heater loses efficiency each year", None),
        # Two answers to how often: a person says which.
        (
            "Test smoke alarms monthly and replace the batteries once a year.",
            [
                "Smoke alarms",
                "Test smoke alarms monthly and replace the batteries once a year",
                "",
                "danger",
            ],
        ),
    ],
)
def test_code_drafts_a_job_from_words(text: str, fields: list[str] | None) -> None:
    assert filled(text) == fields


def test_work_with_no_interval_is_a_draft_only_when_work_was_asked_for() -> None:
    assert filled("Seal the windows before winter") is None
    made = filled("Seal the windows before winter", repeats=True)
    assert made is not None and made[2] == ""  # a person has to say how often


@pytest.mark.parametrize(
    ("typed", "adds"),
    [
        ("Add a yearly chimney check", "a yearly chimney check"),
        (
            "please add coil cleaning twice a year to my list.",
            "coil cleaning twice a year",
        ),
        ("Add chimney check to the list yearly", "chimney check yearly"),
        ("Add to my list: sweep the chimney every year", "sweep the chimney every year"),
        ("Add up what we paid every year", None),
        ("Add together what we spent on cleaning each year", None),
        ("Add the yearly costs of furnace service", None),
        ("Add a repair: the furnace needs a check every winter", None),
        ("Add a note that the plumber checks it every year", None),
        ("Add insulation or clean the coil every winter: which is cheaper?", None),
        ("Add a note", None),
        ("What should I add every year?", None),
    ],
)
def test_only_work_that_repeats_is_asked_to_be_added(typed: str, adds: str | None) -> None:
    assert asked_to_add(typed) == adds


# --- on the page ---


def advice(browser: Browser, question: str) -> dict[str, Any]:
    pick = {"pick": browser.post("/api/ask", {"question": question}).json()["inquiry"]["pick"]}
    assert browser.post("/api/look", pick).status_code == 200
    found: dict[str, Any] = looked_at(browser, pick)["found"]
    return found


def values(drafted: dict[str, Any]) -> dict[str, str]:
    return {field["name"]: field["default"] for field in drafted["adding"]["fields"]}


def script(*says: str, missing: bool = False) -> FakeProvider:
    points = [{"in_the_log": False, "says": one} for one in says]
    args = {"asks_what_is_missing": missing, "points": points, "short": "Look at the chimney."}
    return FakeProvider(calls(("sort", '{"to": "general"}')), calls(("explain", json.dumps(args))))


def test_advice_becomes_a_job_once_a_person_approves_it(web: World, home: Home) -> None:
    says = ("A flue lasts about 50 years.", "Have the chimney swept every fall.")
    browser = owner(web, script(*says))
    before = home.log()
    found = advice(browser, "How do I look after a chimney?")
    [drafted] = found["drafts"]
    steps = browser.http.get(f"/api/runs/{found['run_id']}").text
    assert "Point 2: drafted, not saved: every year, danger" in steps
    assert found["general"][drafted["point"]] == says[1]
    assert home.log() == before  # a draft changes nothing

    form = drafted["adding"]["form"]
    asked = browser.post(f"/api/forms/{form}", {"values": values(drafted)})
    assert asked.status_code == 200 and "undo" not in {k for k, v in asked.json().items() if v}
    assert home.log() == before  # and neither does asking

    proposal = asked.json()["proposal"]
    assert browser.post(f"/api/proposals/{proposal}/approve").status_code == 200
    [chimney] = [job for job in home.look().house.jobs if job.item == "Chimney"]
    assert (chimney.name, chimney.every, chimney.risk) == (
        "Have the chimney swept in fall",
        365,
        "danger",
    )
    due = browser.http.get("/api/screens/house").json()["view"]["blocks"][2]["rows"]
    assert any(row["value"] == "never done" and "Chimney" in row["label"] for row in due)


def test_every_answer_to_what_is_missing_can_be_added(web: World) -> None:
    found = advice(
        owner(web, script("Seal the windows.", "Test the outlets monthly.", missing=True)),
        "What are we forgetting to maintain here?",
    )
    assert [(one["point"], values(one)["every"]) for one in found["drafts"]] == [
        (0, ""),
        (1, "every month"),
    ]


def test_typing_it_opens_the_same_form_with_no_model(web: World, home: Home) -> None:
    before = home.log()
    found = advice(owner(web), "Add a yearly chimney check")
    [drafted] = found["drafts"]
    assert drafted["point"] is None and values(drafted)["item"] == "Chimney"
    assert not found["by_agent"] and home.log() == before


def test_a_viewer_is_offered_no_draft(web: World) -> None:
    browser = owner(web, script("Have the chimney swept every fall."))
    browser.become(web.add_viewer())
    assert advice(browser, "How do I look after a chimney?")["drafts"] == []
    found = advice(browser, "Add a yearly chimney check")
    assert found["drafts"] == [] and found["headline"].startswith("Only an owner")


def sent(browser: Browser, **changed: str) -> Any:
    given = {"item": "Chimney", "name": "Sweep it", "every": "every year", "risk": "danger"}
    return browser.post("/api/forms/job", {"values": given | changed})


@pytest.mark.parametrize(
    ("changed", "why"),
    [
        ({"every": "now and then"}, "Type how often"),
        ({"every": "every year or so"}, "Type how often"),
        ({"every": "every 99999 years"}, "Type how often"),
        ({"risk": "none"}, "Choose what is at risk"),
        ({"item": " "}, "Say what it is about"),
        ({"on": "tomorrowish"}, "Type the day"),
        ({"item": "water heater", "name": "check and flush the tank"}, "on the list already"),
    ],
)
def test_a_job_that_makes_no_sense_is_refused(
    web: World, changed: dict[str, str], why: str
) -> None:
    refused = sent(owner(web), **changed)
    assert refused.status_code >= 400 and why in refused.text


def test_the_last_day_it_was_done_says_when_it_is_due(web: World, home: Home) -> None:
    browser = owner(web)
    proposal = sent(browser, on="October 23, 2026").json()["proposal"]
    waits = browser.http.get("/api/proposals").json()["proposals"]
    assert ["How often", "every year"] in waits[0]["summary"]
    assert browser.post(f"/api/proposals/{proposal}/approve").status_code == 200
    [job] = [job for job in home.look().house.jobs if job.item == "Chimney"]
    assert job.done == (date(2026, 10, 23),) and job.late(TODAY) == (TODAY - job.done[0]).days - 365


def test_the_same_job_twice_is_added_once(web: World, home: Home) -> None:
    browser = owner(web)
    first, second = (sent(browser).json()["proposal"] for _ in range(2))
    assert browser.post(f"/api/proposals/{first}/approve").status_code == 200
    after = home.log()
    assert browser.post(f"/api/proposals/{second}/approve").json()["status"] != "applied"
    assert home.log() == after
