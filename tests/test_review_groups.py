"""Which rows a group of the review queue holds, and which ones its buttons change. Runs the page's
own code, web/src/groups.ts, as test_promises_page.py does for the strip."""

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import nodejs_wheel

SOURCE = Path(__file__).resolve().parents[1] / "web" / "src" / "groups.ts"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"
RUN = """
const page = await import(process.argv[1]);
let text = "";
for await (const part of process.stdin) text += part;
const { items, off, choice } = JSON.parse(text);
console.log(JSON.stringify(page.grouped(items).map((group) => {
  const ticked = page.ticked(group, new Set(off));
  return {
    name: group.name,
    ids: group.items.map((item) => item.id),
    preset: page.agreed(group.items),
    known: page.known(group),
    said: group.items.map(page.suggestion),
    send: page.chosen(ticked, choice),
  };
})));
"""


def page(items: list[dict[str, Any]], off: list[str], choice: str) -> list[dict[str, Any]]:
    """Each group as the page shows it, and what it sends with these rows unticked."""
    command = [str(NODE), "--input-type=module", "-e", RUN, SOURCE.as_uri()]
    sent = json.dumps({"items": items, "off": off, "choice": choice})
    done = subprocess.run(command, input=sent, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def item(id: str, group: str = "SHOP", label: str = "", **changed: Any) -> dict[str, Any]:
    empty = {"detail": "d", "current": None, "suggested": None, "source": "", "confidence": None}
    return {"id": id, "group": group, "label": label or group, **empty, **changed}


RULE = {"suggested": "Food", "source": "rule", "confidence": 1.0}
MODEL = {"suggested": "Food", "source": "model"}


def test_one_store_is_one_group_whatever_was_suggested() -> None:
    items = [
        item("1", "SHOP", "SHOP #1", **RULE),
        item("2", "SHOP", "SQ *SHOP", suggested="Pets", source="model"),
        item("3", "OTHER"),
        item("4", "SHOP", "SHOP*9"),
    ]
    shop, other = page(items, [], "Food")
    assert (shop["name"], shop["ids"]) == ("SHOP", ["1", "2", "4"])
    assert (other["name"], other["ids"]) == ("OTHER", ["3"])


def test_groups_with_a_suggestion_come_first_and_then_the_biggest() -> None:
    items = [item("1", "A"), item("2", "B"), item("3", "B"), item("4", "C", **RULE)]
    assert [group["name"] for group in page(items, [], "x")] == ["C", "B", "A"]


def test_a_group_whose_rows_differ_has_no_choice_made_for_it() -> None:
    (same,) = page([item("1", **RULE), item("2", **RULE)], [], "Food")
    assert same["preset"] == "Food" and same["known"]
    # One suggested and one not: approving the suggestion must not quietly cover the other.
    (part,) = page([item("1", **RULE), item("2")], [], "Food")
    assert part["preset"] is None and not part["known"]


def test_each_row_says_where_its_suggestion_is_from() -> None:
    (mixed,) = page([item("1", **RULE), item("2", **MODEL), item("3")], [], "x")
    assert mixed["said"] == [
        "Food, suggested by rule, confidence 1.00",
        "Food, suggested by model, no score, so check it",
        "no suggestion",
    ]


def test_only_ticked_rows_are_sent() -> None:
    items = [item("1", **RULE), item("2", **RULE), item("3"), item("4", "OTHER", **RULE)]
    shop = page(items, ["2"], "Pets")[0]
    assert [i["id"] for i in shop["send"]] == ["1", "3"]
    assert {i["choice"] for i in shop["send"]} == {"Pets"}


def test_a_decision_is_saved_from_one_place() -> None:
    """One question at a time. What is known already goes in one signature instead."""
    posts = re.compile(r"post<[^(]*>\(\s*[\"`]/api/queue/(?:decide|correct|reject)")
    saving = {file.name for file in SOURCE.parent.rglob("*.tsx") if posts.search(file.read_text())}
    assert saving == {"Questions.tsx"}


def test_a_row_closes_after_the_answer_and_not_for_the_model() -> None:
    """This only sees that the code is there. What it does was tried by hand, in a browser."""
    review = (SOURCE.parent / "Review.tsx").read_text()
    assert "before: typeof close = close" in review and "await load(before);" in review
    assert "change(suggest, stay)" in review
    asked, shown = review.index("await before?.(p.proposals, q);"), review.index("setProposals(p.")
    assert asked < shown
    collapse = (SOURCE.parent / "collapse.ts").read_text()
    assert '"(prefers-reduced-motion: reduce)").matches) return;' in collapse


def test_nothing_else_moves_when_a_row_closes() -> None:
    """This only sees that the code is there. The places were measured by hand, in a browser."""
    review = (SOURCE.parent / "Review.tsx").read_text()
    # What was read stays until the next answer, and only a read that failed takes it away.
    assert re.findall(r"^.*setRead\(false\).*$", review, re.MULTILINE) == [
        "      if (turn === latest.current) setRead(false);"
    ]
    # An older answer never replaces a newer one: asked before it is drawn, and after rows closed.
    assert review.count("if (turn !== latest.current) return;") == 2
    # The message comes after everything else.
    assert review.count("<Message") == 1
    assert review.index("<Message note={note} low />") > review.rindex("</section>")
