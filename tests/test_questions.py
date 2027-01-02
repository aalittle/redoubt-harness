"""What Review asks, one group at a time. Runs the page's own code, web/src/asked.ts, as
test_review_groups.py does for the groups."""

import json
import subprocess
from pathlib import Path
from typing import Any

import nodejs_wheel

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"
PAGE = (WEB / "Questions.tsx").read_text()
RUN = """
const page = await import(process.argv[1]);
let text = "";
for await (const part of process.stdin) text += part;
const { queue, off, front, answered, pulled } = JSON.parse(text);
const left = page.without(queue, new Set(answered));
console.log(JSON.stringify({
  asked: page.questions(left, new Set(off), front, new Set(pulled)).map((one) => ({
    name: one.group.name, ids: one.items.map(({ id }) => id), suggested: one.suggested,
    asks: one.asks, about: one.about, held: one.held, counts: one.counts,
  })),
  returned: page.returned(queue, new Set(answered)),
}));
"""


def item(id: str, group: str, suggested: str | None = None, guess: bool = False) -> dict[str, Any]:
    return {
        "id": id,
        "group": group,
        "label": group,
        "detail": "",
        "current": None,
        "suggested": suggested,
        "source": "",
        "confidence": None,
        "guess": guess,
        "unseen": False,
    }


ITEMS = [
    item("1", "SMALL", "Food", guess=True),
    item("2", "BIG", "Pets", guess=True),
    item("3", "BIG", "Pets", guess=True),
    item("4", "KNOWN", "Food"),
    item("5", "NONE"),
    item("6", "UNLIKE", "Food"),
    item("7", "UNLIKE", "Pets", guess=True),
]
ORDER = ["BIG", "KNOWN", "UNLIKE", "NONE", "SMALL"]


def page(
    off: tuple[str, ...] = (),
    front: str | None = None,
    answered: tuple[str, ...] = (),
    pulled: tuple[str, ...] = (),
) -> dict[str, Any]:
    first = [
        {"group": g, "note": "", "about": f"{g}.", "held": f"not {g}", "counts": g != "SMALL"}
        for g in ORDER
    ]
    queue = {"items": ITEMS, "choices": [], "sections": [], "first": first}
    sent = json.dumps(
        {"queue": queue, "off": off, "front": front, "answered": answered, "pulled": pulled}
    )
    command = [str(NODE), "--input-type=module", "-e", RUN, (WEB / "asked.ts").as_uri()]
    done = subprocess.run(command, input=sent, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_each_group_is_one_question_in_the_packs_order() -> None:
    asked = page()["asked"]
    # What a person chose before is signed for, so nothing asks about it.
    assert [one["name"] for one in asked] == ["BIG", "UNLIKE", "NONE", "SMALL"]
    assert [one["asks"] for one in asked] == ["guess", "unlike", "none", "guess"]
    assert [one["suggested"] for one in asked] == ["Pets", None, None, "Food"]
    assert asked[0]["ids"] == ["2", "3"] and asked[0]["about"] == "BIG."


def test_an_answer_makes_the_next_one_the_first() -> None:
    after = page(answered=("2", "3"))
    assert [one["name"] for one in after["asked"]] == ["UNLIKE", "NONE", "SMALL"]
    assert after["returned"] == "BIG"  # it is in the queue again, as after an Undo
    assert page(answered=())["returned"] is None


def test_one_can_be_answered_first() -> None:
    assert [one["name"] for one in page(front="SMALL")["asked"]][:2] == ["SMALL", "BIG"]
    assert page(front="GONE") == page()


def test_what_was_chosen_before_can_be_asked_about_instead() -> None:
    asked = page(pulled=("KNOWN",), front="KNOWN")["asked"]
    assert [one["name"] for one in asked] == ["KNOWN", "BIG", "UNLIKE", "NONE", "SMALL"]
    assert (asked[0]["asks"], asked[0]["suggested"]) == ("before", "Food")


def test_what_is_not_in_the_count_is_asked_about_without_the_sign_for_it() -> None:
    assert [one["name"] for one in page()["asked"] if not one["counts"]] == ["SMALL"]
    assert 'now.counts ? "needs asked" : "asked extra"' in PAGE and '"Not in the count"' in PAGE


def test_an_answer_is_only_about_the_rows_that_are_ticked() -> None:
    unlike = page(off=("7",))["asked"][1]
    assert (unlike["ids"], unlike["suggested"], unlike["asks"]) == (["6"], "Food", "before")
    assert unlike["held"] == ""  # that was said about all of it
    other = page(off=("6",))["asked"][1]
    assert (other["suggested"], other["asks"]) == ("Pets", "guess")
    nothing = page(off=("6", "7"))["asked"][1]
    assert nothing["ids"] == [] and nothing["suggested"] is None


def test_an_answer_is_one_press_with_the_next_one_ready() -> None:
    assert "onClick={() => meant() && answer(now, suggested)}" in PAGE
    assert 'choice !== "" && answer(now, choice)' in PAGE  # choosing is the press
    focus = "(first.current ?? end.current)?.focus();"
    assert focus in PAGE
    # Saved first: the question goes only once the server said so.
    answer = PAGE[PAGE.index("const answer =") :]
    assert answer.index('post<Outcome>("/api/queue/decide"') < answer.index("done(question)")


def test_a_failed_save_keeps_the_question_and_says_which() -> None:
    save = PAGE[PAGE.index("const save =") : PAGE.index("const answer =")]
    assert "setFailed({ group: question.group.name" in save and "done(" not in save
    assert "t save." in PAGE and "still has no ${thing}" in PAGE


def test_no_button_answers_for_more_than_one_guess() -> None:
    """Only a signature takes several, and only of what is known, which a guess never is."""
    assert ".filter((group) => known(group) &&" in (WEB / "signing.ts").read_text()
    assert "!items.some((item) => item.guess)" in (WEB / "groups.ts").read_text()
