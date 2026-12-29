"""The sums of a plan. Runs web/src/plan.ts as it is, as test_held.py does for amounts."""

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import nodejs_wheel

SOURCE = Path(__file__).resolve().parents[1] / "web" / "src" / "plan.ts"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"


def row(name: str, heading: str, now: float, *starts: float, chosen: float | None = None) -> Any:
    return dict(name=name, heading=heading, before=None, now=now, starts=starts, chosen=chosen)


BLOCK: dict[str, Any] = {
    "periods": ["2025", "2026", "2027"],
    "rows": [
        row("Rent", "Home", 24000, 24000, 24000),
        row("Repairs", "Home", 6000, 0, 6000),
        row("Dining", "Food", 1200.10, 1200.10, 1200.10, chosen=900),
        row("Hobby", "Fun", 0, 0, 0),
    ],
    "into_next": 52000,
    "goal": {"name": "Car", "size": 6000, "by": 6},
    "was": "some-id",
    "into": "Money in",
    "unit": "$",
    "each": "year",
    "thing": "category",
    "starts": [
        {"label": "2026 without one-time costs", "said": "It starts as 2026 without them"},
        {"label": "2026", "said": "It starts as 2026"},
    ],
    "words": {
        "title": "The plan for 2027 spends",
        "left": "of the money that comes in",
        "short": "more than the money that comes in",
        "none": "No plan for 2027 yet",
        "ask": "It can start from 2026, or from nothing.",
    },
}


def run(expression: str, block: dict[str, Any] = BLOCK) -> Any:
    script = (
        f"import * as plan from {json.dumps(SOURCE.as_uri())};"
        f"const block = {json.dumps(block)}; const draft = plan.first(block);"
        f"console.log(JSON.stringify({expression}));"
    )
    done = subprocess.run(
        [NODE, "--experimental-strip-types", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def test_it_adds_up_to_the_cent() -> None:
    assert run("plan.sums(block, draft)") == {
        "before": 0,
        "now": 31200.10,
        "next": 24900,
        "goal": 6000,
        "left": 21100,
    }


def test_an_amount_that_was_set_stays_when_the_rest_starts_elsewhere() -> None:
    assert run("plan.sums(block, {...draft, start: 1}).next") == 24000 + 6000 + 900
    assert run("plan.sums(block, {...draft, amounts: {}}).next") == 25200.10
    assert run("plan.sums(block, {...draft, amounts: {Rent: 0}}).next") == 1200.10


def test_the_drawing_has_a_part_for_each_heading_in_an_order_that_stays() -> None:
    assert run("plan.segments(block, draft)") == [
        {"label": "Home", "now": 30000, "next": 24000},
        {"label": "Food", "now": 1200.10, "next": 900},
    ]
    typed = "plan.segments(block, {...draft, amounts: {Rent: 0, Dining: 90000, Hobby: 5}})"
    assert [one["label"] for one in run(typed)] == ["Home", "Food", "Fun"]


def test_more_headings_than_colours_put_the_smallest_together() -> None:
    rows = [row(f"r{n}", f"h{n}", 100 - n, 100 - n, 0) for n in range(10)]
    parts = run("plan.segments(block, draft)", {**BLOCK, "rows": rows})
    assert [one["label"] for one in parts] == [*(f"h{n}" for n in range(7)), "The smaller ones"]
    assert parts[-1]["now"] == parts[-1]["next"] == 93 + 92 + 91
    # More came back than went out: that can't be drawn.
    assert run("plan.segments(block, draft)", {**BLOCK, "rows": [row("a", "b", -5, 0, 0)]}) == []


def test_what_is_no_amount_is_no_goal() -> None:
    sizes = ["", ".", "0", "1.2.3", "250.5"]
    each = f"{sizes}.map((size) => plan.goalSize({{...draft, goal: {{...draft.goal, size}}}}))"
    assert run(each) == [0, 0, 0, 0, 250.5]


def test_what_is_sent_has_every_amount_and_who_set_it() -> None:
    assert run("plan.values(block, draft)") == {
        "year": "2027",
        "was": "some-id",
        "into": "52000.00",
        "goal": "Car",
        "goal_amount": "6000",
        "goal_by": "6",
        "rows": "Rent\t24000.00\tno\nDining\t900.00\tyes",
    }
    # Nothing on purpose is an amount too.
    sent = run("plan.values(block, {...draft, amounts: {Hobby: 0}}).rows")
    assert "Hobby\t0.00\tyes" in sent and "Repairs" not in sent


def test_the_words_follow_what_is_typed() -> None:
    assert run("plan.said(block, draft)") == {
        "title": "The plan for 2027 spends $24,900.",
        "lead": "That leaves $21,100 of the money that comes in, with $6,000 set aside for Car."
        " It starts as 2026 without them, and you set one amount.",
    }
    short = run("plan.said(block, {...draft, start: 1, into: 20000, amounts: {}}).lead")
    assert short == (
        "That is $17,200 more than the money that comes in, with $6,000 set aside for Car."
        " It starts as 2026, and you can change any amount."
    )
    month = run("plan.said({...block, each: 'month'}, {...draft, amounts: {Rent: 1, Dining: 2}})")
    assert month["title"] == "The plan for 2027 spends $0 a month."
    assert "leaves $3,833 a month of the money" in month["lead"]
    assert month["lead"].endswith("you set 2 of the amounts.")


def test_there_is_no_plan_until_it_is_started_or_has_an_amount() -> None:
    none = {**BLOCK, "was": "", "goal": None}
    assert run("plan.first(block).begun", none) is False
    assert run("plan.said(block, draft)", none) == {
        "title": "No plan for 2027 yet.",
        "lead": "It can start from 2026, or from nothing.",
    }
    assert run("plan.first(block).begun") is True  # it is saved


def test_an_amount_that_is_tried_changes_only_what_would_be_left() -> None:
    assert run("[plan.tried(block, draft, 'Rent', 23000), plan.sums(block, draft).left]") == [
        {"left": 22100, "gap": 1000},
        21100,
    ]
    assert run("plan.tried(block, draft, 'Dining', 900)") == {"left": 21100, "gap": 0}


THEIRS = {
    **BLOCK,
    "was": "another-id",
    "into_next": 50_000,
    "goal": None,
    # The starts are others now: the plan that is saved comes first.
    "starts": [{"label": "The saved plan", "said": "It is theirs"}, *BLOCK["starts"]],
    "rows": [
        {**one, "starts": [1, *one["starts"]], "chosen": 700 if one["name"] == "Dining" else None}
        for one in BLOCK["rows"]
    ],
}


def test_a_plan_keeps_every_amount_when_another_one_is_saved_meanwhile() -> None:
    """Also those that nobody set, which came from the first start of the plan before."""
    mine = f"plan.carry(plan.remembered({json.dumps(BLOCK)}, plan.first({json.dumps(BLOCK)})))"
    assert run(f"plan.sums(block, {mine})", THEIRS) == run("plan.sums(block, draft)")
    assert run(f"plan.values(block, {mine})", THEIRS) == {
        **run("plan.values(block, draft)"),
        "was": "another-id",  # it takes the place of the newer one, by name
    }
    assert "It starts as 2026 without them" in run(f"plan.said(block, {mine}).lead", THEIRS)
    # Typed on, it still stands alone. Another start makes it follow the page again.
    on = f"plan.remembered(block, {{...{mine}, amounts: {{Rent: 5}}}})"
    assert run(f"plan.sums(block, {on}).next", THEIRS) == 5 + 1200.10
    again = f"plan.remembered(block, {{...{mine}, start: 0, carried: false}})"
    assert run(f"plan.sums(block, {again}).next", THEIRS) == 1 + 1 + 900 + 1


def test_both_plans_stand_beside_each_other_where_they_differ() -> None:
    mine = f"plan.carry(plan.remembered({json.dumps(BLOCK)}, plan.first({json.dumps(BLOCK)})))"
    found = run(f"plan.both(block, {mine})", THEIRS)
    assert [(one["label"], one["theirs"], one["mine"]) for one in found["rows"]] == [
        ("Money in", 50_000, 52_000),
        ("Rent", 1, 24_000),
        ("Repairs", 1, 0),
        ("Dining", 700, 900),
        ("Hobby", 1, 0),
        ("Car", 0, 6000),
    ]
    assert found["theirs"] == 50_000 - 703 and found["mine"] == 21_100
    assert run("plan.both(block, draft).rows") == []


def test_nobody_is_told_what_to_do_with_it() -> None:
    """Arithmetic on what was, and not advice."""
    pages = [(SOURCE.parent / f"{name}.tsx").read_text() for name in ("Planner", "Goals")]
    text = " ".join([SOURCE.read_text(), *pages]).lower()
    for word in ("should", "budget", "try to", "save money", "too much", "well done"):
        assert not re.search(rf"\b{word}\b", text), word


def test_a_row_with_nothing_in_it_has_no_line_until_it_gets_an_amount() -> None:
    names = "plan.used(block, {...draft, amounts: AMOUNTS}).map((row) => row.name)"
    assert "Hobby" not in run(names.replace("AMOUNTS", "{}"))
    assert "Hobby" in run(names.replace("AMOUNTS", "{Hobby: 300}"))


def test_a_person_who_can_only_look_can_type_and_not_save() -> None:
    planner = (SOURCE.parent / "Planner.tsx").read_text()
    assert planner.count("save(values(block, draft))") == 1
    before, after = planner.split("save(values(block, draft))")
    assert ") : owner ? (" in before[before.index("{asked ? (") :]
    assert after.index("Only an owner can save the plan.") < after.index("<Trying")
    # No field asks whose page it is.
    fields = planner[planner.index("function Rows(") :]
    assert "owner" not in fields


def test_what_is_left_stays_in_view_and_is_read_out_once() -> None:
    planner = (SOURCE.parent / "Planner.tsx").read_text()
    styles = (SOURCE.parent / "app" / "globals.css").read_text()
    assert '<p className="still" aria-hidden="true">' in planner
    assert ".whole > .beside-it { position: sticky; top: 24px; }" in styles
    assert re.search(
        r"\.still \{ display: block; position: sticky; bottom: var\(--under\);", styles
    )


def test_a_newer_one_is_named_and_neither_is_lost_without_a_press() -> None:
    web = SOURCE.parent
    planner, balance, newer, figures, saving = (
        (web / name).read_text()
        for name in ("Planner.tsx", "Balance.tsx", "Newer.tsx", "Figures.tsx", "saving.ts")
    )
    assert "readAgain(all, planAt(block), carry)" in figures
    assert "draft && remembered(block, draft)" in figures
    assert "get<Who>(`/api/proposals/${encodeURIComponent(was)}`)" in newer
    assert "What you typed is kept here, unsaved." in newer
    for page in (planner, balance):
        assert "<Newer what=" in page and "drop yours" in page
        assert '{over ? "Save yours in ' in page  # and then a card to confirm, as for any other
    assert planner.count("{newer}") == 2  # on Goals too, where part of it was typed
    # A save that was refused reads the page again, or the newer one would not be seen.
    assert saving.index("onRead();") < saving.index("throw error;")
