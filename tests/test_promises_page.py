"""When the page may show a tick. Runs the page's own code, web/src/promises.ts, in the Node that
comes with pyright, because a copy of the rule in Python would prove nothing about the page."""

import json
import subprocess
from pathlib import Path
from typing import Any

import nodejs_wheel
import pytest

SOURCE = Path(__file__).resolve().parents[1] / "web" / "src" / "promises.ts"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"
RUN = """
const { factsFrom, judge, told } = await import(process.argv[1]);
let text = "";
for await (const part of process.stdin) text += part;
const facts = factsFrom(JSON.parse(text), "me", "owner");
const [checking, problem] = JSON.parse(process.argv[2] ?? '[false, ""]');
console.log(JSON.stringify({ ...judge(facts), told: told(facts, checking, problem) }));
"""
Verdicts = dict[str, dict[str, Any]]


def judge(reply: object, checking: bool = False, problem: str = "") -> Verdicts:
    now = json.dumps([checking, problem])
    command = [str(NODE), "--input-type=module", "-e", RUN, SOURCE.as_uri(), now]
    done = subprocess.run(
        command, input=json.dumps(reply), capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def states(reply: object) -> list[str]:
    return [judge(reply)[name]["state"] for name in ("approval", "cloud", "blocked")]


UNKNOWN = ["unknown"] * 3


def block() -> dict[str, Any]:
    return {"at": "2026-12-22T10:00:00Z", "what": "web", "detail": "x", "by": None, "run_id": None}


def decided() -> dict[str, Any]:
    names = ("id", "kind", "decision", "decided_by", "decided_at")
    return {**dict.fromkeys(names, "x"), "changes": 1}


def reply(**changed: Any) -> dict[str, Any]:
    """A complete answer with nothing wrong, except what is passed: `runs__total=3` and so on."""
    facts: dict[str, Any] = {
        "member": "me",
        "role": "owner",
        "since": "2026-12-22T00:00:00-05:00",
        "changes": {"waiting": 0, "decided": [], "decided_total": 0, "imports": 0},
        "runs": {"total": 3, "by_route": {"rules": 2, "local": 1}},
        "blocks": {"items": [], "total": 0, "more": False},
        "not_checked": 0,
        "running": 0,
    }
    for path, value in changed.items():
        *parents, name = path.split("__")
        place = facts
        for parent in parents:
            place = place[parent]
        place[name] = value
    return facts


def test_a_complete_clean_answer_gets_three_ticks() -> None:
    assert states(reply()) == ["fine"] * 3
    assert judge(reply())["cloud"]["text"] == "0 of the 3 questions you can see today did"
    assert states(reply(runs={"total": 0, "by_route": {}})) == ["fine"] * 3


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        "ok",
        {},
        {"error": "The server failed. See its terminal."},
        reply(not_checked=None),
        reply(not_checked="0"),
        reply(not_checked=-1),
        reply(running=None),
        reply(changes__waiting=None),
        reply(changes__decided=None),
        reply(blocks__more=None),
        reply(blocks__items=None),
        reply(runs__by_route=None),
        reply(runs__by_route={"rules": None}),
        reply(runs__total=4),  # one run is in no route
        reply(runs__total=2),  # and here one is in two
        reply(runs__by_route={"rules": 2.5, "local": 0.5}),
        reply(blocks__total=1),  # a refusal that is not in the list
        reply(blocks__items=[block()]),  # and one that is not in the total
        reply(blocks={"items": [None], "total": 1, "more": False}),
        reply(blocks={"items": [{**block(), "what": 1}], "total": 1, "more": False}),
        reply(changes__decided=[None], changes__decided_total=1),
        reply(changes__decided_total=0, changes__decided=[decided()]),
        reply(member="someone else"),
        reply(member=None),
        reply(role="viewer"),  # an owner changed it since the page was read
        {k: v for k, v in reply().items() if k != "not_checked"},
    ],
)
def test_an_answer_that_is_not_complete_never_gets_a_tick(bad: object) -> None:
    assert states(bad) == UNKNOWN


@pytest.mark.parametrize(
    "unsure",
    [
        reply(not_checked=1),
        reply(runs={"total": 3, "by_route": {"rules": 2, "unknown": 1}}),
        reply(runs={"total": 3, "by_route": {"rules": 2, "quantum": 1}}),  # newer than this page
    ],
)
def test_anything_not_checked_takes_every_tick_away(unsure: object) -> None:
    assert states(unsure) == UNKNOWN
    found = judge(unsure)
    assert all(found[name]["why"] for name in ("approval", "cloud", "blocked"))


def test_refusals_that_were_not_kept_are_not_called_none() -> None:
    lost = reply(blocks__more=True)
    assert states(lost) == ["fine", "fine", "unknown"]
    assert judge(lost)["blocked"]["why"] == ["More was refused than the trace kept."]
    some = reply(blocks={"items": [block()], "total": 1, "more": True})
    assert judge(some)["blocked"]["text"] == "At least 1 blocked today"
    assert judge(some)["blocked"]["why"] == ["More was refused than the trace kept."]


def test_what_was_found_still_shows_when_something_else_was_not_checked() -> None:
    found = reply(changes__waiting=2, blocks={"items": [block()], "total": 1, "more": False})
    assert states(found) == ["waiting", "fine", "blocked"]
    assert judge(found)["blocked"]["text"] == "1 blocked today"
    found["not_checked"] = 1
    assert states(found) == ["waiting", "unknown", "blocked"]
    assert judge(found)["blocked"]["text"] == "At least 1 blocked today"


def test_a_cloud_answer_is_never_hidden() -> None:
    cloud = reply(runs={"total": 3, "by_route": {"api": 1, "unknown": 2}}, not_checked=2)
    verdict = judge(cloud)["cloud"]
    assert (verdict["state"], verdict["text"]) == (
        "broken",
        "1 of the 3 questions you can see today did",
    )


# --- what every page says of them (#430, ADR 0137) ---


def told(reply: object, checking: bool = False, problem: str = "") -> tuple[str | None, str]:
    said = judge(reply, checking, problem)["told"]
    return said["top"], said["line"]


def test_nothing_stands_above_the_page_while_the_promises_hold() -> None:
    for fine in (
        reply(),
        reply(changes__waiting=2),
        reply(blocks__items=[block()], blocks__total=1),
    ):
        top, line = told(fine)
        assert top is None and "hold today, as far as it can check" in line


@pytest.mark.parametrize(
    ("wrong", "said"),
    [
        (reply(runs__by_route={"rules": 1, "api": 2}), "A cloud model answered 2 of the 3"),
        (reply(not_checked=1), "1 record from today could not be checked"),
        (reply(not_checked=3, running=1), "2 records from today could not be checked"),
        (reply(runs__by_route={"rules": 2, "quantum": 1}), "1 question does not show"),
        (reply(blocks__more=True), "More was refused today than Redoubt could record"),
    ],
)
def test_a_promise_that_fails_its_check_stands_above_every_page(wrong: object, said: str) -> None:
    for checking in (False, True):  # it doesn't come and go with every press
        assert said in (told(wrong, checking)[0] or "")
    assert "hold" not in told(wrong)[1]


def test_no_answer_at_all_stands_above_every_page() -> None:
    top, line = told(None, problem="The server did not answer.")
    assert top is not None and top.endswith("three promises. The server did not answer.")
    assert "hold" not in line
    assert told(None, checking=True) == (None, "Checking what Redoubt promises.")


def test_the_quiet_line_never_says_that_they_hold_when_nobody_can_know_yet() -> None:
    going = reply(not_checked=1, running=1, runs__by_route={"rules": 2, "unknown": 1})
    top, line = told(going)
    assert top is None and "has ended" in line  # it only needs time
    top, line = told(reply(runs__by_route={"rules": 2, "server": 1}))
    assert top is None and "another program" in line
    assert told(reply(), checking=True) == (None, "Checking what Redoubt promises.")
