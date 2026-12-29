"""The page Ask (#427, ADR 0134). Runs its own code, web/src/asking.ts, as test_matches.py does."""

import json
import subprocess
from pathlib import Path
from typing import Any

from test_review_groups import NODE

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
PAGE = (WEB / "Ask.tsx").read_text()
RUN = """
const page = await import(process.argv[1]);
const { name, given } = JSON.parse(process.argv[2]);
const [first, picks, asks] = given;
const from = name === "sources" ? page.sources(first, picks) : null;
console.log(JSON.stringify(from ? asks.map((word, at) => from(word, at)) : page[name](first)));
"""


def run(name: str, *given: Any) -> Any:
    sent = json.dumps({"name": name, "given": given})
    command = [str(NODE), "--input-type=module", "-e", RUN, (WEB / "asking.ts").as_uri(), sent]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


LISTS = ["What", "About", "When"]


def test_each_word_says_where_it_came_from() -> None:
    asked = {"opens": "spent.food.nov", "heard": {"What": "how much", "About": "groceries"}}
    assert run("sources", asked, ["spent", "food", "oct"], LISTS) == [
        "from “how much”",
        "from “groceries”",
        "changed by you",
    ]
    assert run("sources", asked, ["spent", "food", "nov"], LISTS)[2] == "not said, so assumed"
    # Nobody typed it, or it was about another sentence: only what the list is.
    assert run("sources", None, ["spent", "food", "nov"], LISTS) == LISTS
    assert run("sources", {"opens": "look:nov", "heard": {}}, ["a", "b", "c"], LISTS) == LISTS


def one(id: str, corrects: str | None = None, **more: Any) -> dict[str, Any]:
    return {"id": id, "kind": "question", "corrects": corrects, "stop_reason": "answered", **more}


def test_asked_before_has_the_last_of_each_question_and_no_jobs() -> None:
    runs = [
        one("4", "2", stop_reason="refused"),
        one("3", "2"),
        one("2", "1"),
        one("1"),
        one("0"),
        one("job", kind="job"),
    ]
    assert [run["id"] for run in run("latest", runs)] == ["3", "0"]


def test_how_it_ended_has_no_amount() -> None:
    def how(**more: Any) -> str:
        plain = {"opens": None, "kind": "question", "again": True, "surface": "web"}
        return run("how", {**plain, "stop_reason": "answered", **more})

    assert how() == "Added up by code."
    assert how(opens="look:nov") == "The agent chose what to check."
    assert how(stop_reason="declined") == "Not answered."
    assert how(stop_reason=None) == "It did not finish."
    assert how(kind="job", again=False) == "Finished."
    # A model answered it, so nobody may say that code did.
    assert how(again=False, surface="cli") == "Finished. At the terminal."


def test_an_amount_is_worked_out_again_each_time() -> None:
    """The page holds one answer, and asks the server for it whenever its address is opened."""
    load = PAGE.split("const load = () =>")[1].split("\n    });\n")[0]
    assert "`/api/runs/${encodeURIComponent(run)}/answer`" in load
    assert "[asked, run, changes]" in PAGE  # also when the data changed
    before = PAGE.split("function Before(")[1]
    assert "answer" not in before and "table" not in before


def test_a_question_that_is_declined_for_good_goes_nowhere_else() -> None:
    ask = PAGE.split("const ask = (question: string) =>")[1].split("\n    });\n")[0]
    assert ask.index("if (reply.final) {") < ask.index("await whole(question, {}, null)")
    assert "What it can answer, such as:" in PAGE


def test_the_steps_wait_behind_a_press() -> None:
    steps = PAGE.split("function Steps(")[1].split("\n}\n")[0]
    assert "useState(opened || wanted !== null)" in steps and "<details open={shows}" in steps
