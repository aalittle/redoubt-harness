"""The open chat on the made-up house, with a scripted model: what it may do, and what is shown."""

import json
import time
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import pytest
from fakes import FakeProvider, answer, calls
from home_maintenance.chat import CHANGES, chat
from home_maintenance.chat_score import QUESTIONS
from home_maintenance.pack import build_pack
from home_world import Home
from web_world import Browser, World

from redoubt.api.app import create_app
from redoubt.chat import GO_ON, LOOK_WIDER, NOT_CHANGED, TRY_AGAIN, read_skills
from redoubt.injection import check_data
from redoubt.messages import AssistantMessage, UserMessage


def look(sql: str) -> AssistantMessage:
    return calls(("run_query", json.dumps({"looking_for": "a test", "sql": sql})))


def browser(web: World, *script: AssistantMessage | Exception) -> tuple[Browser, FakeProvider]:
    model = FakeProvider(*script)
    app = create_app(replace(web.services, local=model, pack=lambda: build_pack(web.settings)))
    tab = Browser(app)
    tab.become(str(web.owner()))
    return tab, model


def say(tab: Browser, text: str) -> dict[str, Any]:
    """The turn, once it has ended."""
    reply = tab.post("/api/chat", {"text": text})
    assert reply.status_code == 200, reply.text
    return until(tab, lambda shown: not shown["busy"])["turns"][-1]


def until(tab: Browser, done: Callable[[dict[str, Any]], bool]) -> dict[str, Any]:
    for _ in range(400):
        shown = tab.http.get("/api/chat").json()
        if done(shown):
            return shown
        time.sleep(0.02)
    raise AssertionError("the chat did not get there")


def test_the_model_writes_a_query_and_a_person_sees_it_with_its_rows(web: World) -> None:
    sql = "SELECT item FROM ask.jobs WHERE place = 'Basement' GROUP BY item ORDER BY item"
    tab, _ = browser(web, look(sql), answer("The furnace and the water heater."))
    turn = say(tab, "What is in the basement?")
    assert turn["answer"] == "The furnace and the water heater."
    (step,) = turn["steps"]
    assert (step["sql"], step["error"]) == (sql, "")
    assert step["table"] == {"columns": ["item"], "rows": [["Furnace"], ["Water heater"]]}


def test_a_follow_up_has_the_turn_before_it_and_a_new_chat_does_not(web: World) -> None:
    script = [look("SELECT 41 + 1 AS n"), answer("42."), answer("Yes."), answer("No.")]
    tab, model = browser(web, *script)
    say(tab, "First question")
    say(tab, "And then?")
    typed = [m.content for m in model.requests[2].messages if isinstance(m, UserMessage)]
    assert typed == ["First question", "And then?"]
    assert "42" in str(model.requests[2].messages)
    assert tab.post("/api/chat/new").status_code == 200
    say(tab, "Third question")
    assert "First question" not in str(model.requests[3].messages)


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM pack_home_maintenance.repair",
        "WITH gone AS (DELETE FROM pack_home_maintenance.repair RETURNING 1) SELECT * FROM gone",
        "SELECT * FROM pack_home_maintenance.repair",  # a table, and not one of the views
        "SELECT * FROM public.membership",
    ],
)
def test_a_query_can_only_read_the_views(web: World, sql: str) -> None:
    before = web.value("select count(*) from job")
    tab, _ = browser(web, look(sql), answer("Done."))
    (step,) = say(tab, "Do it")["steps"]
    assert step["error"] and step["table"] is None
    assert web.value("select count(*) from job") == before


def test_a_change_waits_for_a_yes(web: World) -> None:
    asked = {"item": "Chimney", "name": "Have it swept", "every_days": 365, "risk": "danger"}
    tab, _ = browser(web, calls(("propose_job", json.dumps(asked))))
    before = web.value("select count(*) from job")
    turn = say(tab, "Add a yearly chimney check")
    assert turn["change"]["kind"] == "job" and turn["answer"] == ""
    assert web.value("select count(*) from job") == before
    done = tab.post(f"/api/proposals/{turn['change']['id']}/approve")
    assert done.status_code == 200, done.text
    assert web.value("select count(*) from job") == before + 1
    after = tab.http.get("/api/chat").json()["turns"][-1]
    assert (after["change"], after["decided"]) == (None, "saved")
    assert after["was"] == "Chimney, new in the log: Have it swept"


def test_a_viewer_has_no_tool_that_proposes(web: World) -> None:
    viewer = web.add_viewer()
    tab, model = browser(web, answer("Hello."))
    tab.become(viewer)
    say(tab, "Hello")
    names = {tool.function.name for tool in model.requests[0].tools}
    assert names == {"run_query", "read_skill"}


def test_a_member_sees_only_their_own_chat(web: World) -> None:
    viewer = web.add_viewer()
    tab, _ = browser(web, answer("Hello."))
    say(tab, "A question of the owner")
    tab.become(viewer)
    assert tab.http.get("/api/chat").json()["turns"] == []


def test_the_model_picks_a_skill_and_gets_its_steps_as_data(web: World) -> None:
    tab, model = browser(
        web, calls(("read_skill", '{"name": "what-to-do-first"}')), answer("The water heater.")
    )
    turn = say(tab, "What first?")
    assert [step["kind"] for step in turn["steps"]] == ["skill"]
    last = model.requests[1].messages[-1]
    assert last.role == "tool" and "danger to people first" in str(last)


def test_an_offer_to_look_is_taken_up_once(web: World) -> None:
    offer = answer("I can check the records. Would you like me to look?")
    sql = "SELECT count(*) AS jobs FROM ask.jobs"
    tab, model = browser(web, offer, look(sql), answer("There are 7."), offer, offer)
    turn = say(tab, "How many jobs are there?")
    assert (turn["answer"], [step["sql"] for step in turn["steps"]]) == ("There are 7.", [sql])
    asked = [one.content for one in model.requests[1].messages if isinstance(one, UserMessage)]
    assert asked == ["How many jobs are there?", GO_ON]
    assert say(tab, "And repairs?")["answer"].endswith("Would you like me to look?")
    assert len(model.requests) == 5  # it said yes for the person once, and not again


@pytest.mark.parametrize(
    ("sql", "push"),
    [
        ("SELECT nothing FROM ask.jobs", TRY_AGAIN),
        ("SELECT item FROM ask.jobs WHERE item = 'furnace'", LOOK_WIDER),
        ("SELECT avg(cost) FROM ask.work WHERE item = 'furnace'", LOOK_WIDER),
    ],
)
def test_a_look_that_failed_or_found_nothing_is_no_answer(web: World, sql: str, push: str) -> None:
    good = look("SELECT item FROM ask.jobs WHERE item ILIKE '%furnace%'")
    tab, model = browser(web, look(sql), answer("There is none."), good, answer("There is one."))
    assert say(tab, "Is there a furnace?")["answer"] == "There is one."
    asked = [one.content for one in model.requests[2].messages if isinstance(one, UserMessage)]
    assert asked[-1] == push


def test_two_queries_in_one_call_are_named_as_the_mistake(web: World) -> None:
    two = look("SELECT 1 AS a; SELECT 2 AS b;")
    tab, model = browser(web, two, look("SELECT 1 AS a;"), answer("One."))
    say(tab, "Count.")
    assert "Send one SELECT alone" in str(model.requests[1].messages[-1])


def test_the_model_reads_why_its_query_failed(web: World) -> None:
    """The scanner blanks a text that names a tool, and did so with this one once."""
    tab, model = browser(web, look("SELECT nope FROM ask.jobs"), look("SELECT 1 AS a"), answer("1"))
    say(tab, "Count.")
    told = str(model.requests[1].messages[-1])
    assert "nope" in told and "Correct it, and try again" in told


def test_an_answer_after_a_look_is_left_alone(web: World) -> None:
    said = "There are some. Would you like me to list them?"
    tab, model = browser(web, look("SELECT 1 AS one"), answer(said))
    assert say(tab, "Are there any jobs?")["answer"] == said
    assert len(model.requests) == 2


def test_a_false_claim_to_have_changed_something_is_corrected(web: World) -> None:
    tab, _ = browser(web, answer("I have marked it as fixed."), answer("It was fixed in May."))
    assert say(tab, "The lock is fixed.")["notices"] == [NOT_CHANGED]
    assert say(tab, "When?")["notices"] == []


def test_every_skill_reaches_the_model_whole(home: Home) -> None:
    """The scanner reads a skill like any other result. Its words must not set it off."""
    part = chat(lambda _: pytest.fail("no query"))
    skills = read_skills(part.skills)
    assert len(skills) == 3
    names = ["run_query", "read_skill", *(f"propose_{kind}" for kind in CHANGES)]
    for skill in skills:
        checked = check_data({"steps": skill.steps}, names)
        assert (checked.data["steps"], checked.flagged) == (skill.steps, [])


def test_the_chat_offers_only_changes_that_the_app_has() -> None:
    kinds = {kind.name for kind in build_pack().proposal_kinds}
    assert set(CHANGES) <= kinds
    assert {one.change for one in QUESTIONS if one.change} <= set(CHANGES)
