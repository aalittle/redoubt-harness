"""What a file that was just added holds. Runs the page's own code, web/src/matches.ts, as
test_signature_page.py does for a signature."""

import json
import subprocess
from pathlib import Path
from typing import Any

from test_review_groups import MODEL, NODE, RULE, item

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
PAGE = (WEB / "Added.tsx").read_text()
RUN = """
const page = await import(process.argv[1]);
const { items, rows, pulled, first } = JSON.parse(process.argv[2]);
const found = page.tally({ items, choices: [], first }, rows, new Set(pulled));
const names = (groups) => groups.map(({ name }) => name).sort();
const matches = found.matches.map((one) => [one.choice, one.count, names(one.groups)]);
const signed = found.groups.flatMap(({ items }) => items.map(({ id }) => id));
const words = { said: page.said(found), why: page.why(found) };
console.log(JSON.stringify({ ...found, matches, groups: signed, ...words }));
"""
GUESS = {**MODEL, "guess": True}
PETS = {**RULE, "suggested": "Pets"}


def tally(
    items: list[dict[str, Any]], rows: list[str], *pulled: str, later: tuple[str, ...] = ()
) -> dict[str, Any]:
    first = [{"group": group, "counts": False} for group in later]
    sent = json.dumps({"items": items, "rows": rows, "pulled": pulled, "first": first})
    address = (WEB / "matches.ts").as_uri()
    command = [str(NODE), "--input-type=module", "-e", RUN, address, sent]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


ITEMS = [
    item("1", "GROCER", **RULE),
    item("2", "GROCER", **RULE),
    item("3", "VET", **PETS),
    item("4", "DELI", **RULE),
    item("5", "NEW", **GUESS),
    item("6", "ODD"),
    item("old", "GROCER", **RULE),  # open since an earlier file
]


def test_the_matches_and_the_rest_add_up_to_what_was_added() -> None:
    rows = ["1", "2", "3", "4", "5", "6", "a move"]
    found = tally(ITEMS, rows)
    assert found["matches"] == [["Food", 3, ["DELI", "GROCER"]], ["Pets", 1, ["VET"]]]
    assert found["match"] + found["need"] + found["settled"] == len(rows)
    assert found["said"] == ("4 match what you chose before. 2 need you. 1 needs nothing more.")
    # A row of an earlier file is not signed for here.
    assert sorted(found["groups"]) == ["1", "2", "3", "4"]


def test_a_guess_is_never_among_the_matches() -> None:
    found = tally(ITEMS, ["5"])
    assert (found["match"], found["need"], found["guess"]) == (0, 1, 1)
    assert found["why"] == "1 has a guess by the model."
    # One guess in a group takes all of it out.
    mixed = tally([item("1", "SHOP", **RULE), item("2", "SHOP", **GUESS)], ["1", "2"])
    assert mixed["groups"] == [] and mixed["need"] == 2
    assert mixed["why"] == "1 has a guess by the model, and 1 matches an older choice."


def test_one_that_is_pulled_out_needs_the_person() -> None:
    found = tally(ITEMS, ["1", "2", "3"], "GROCER")
    assert (found["match"], found["need"], found["older"]) == (1, 2, 2)
    assert found["said"] == "1 matches what you chose before. 2 need you."


def test_what_to_do_does_not_count_is_not_said_to_need_the_person() -> None:
    """The page of a file said 62, and Review said 60."""
    found = tally(ITEMS, ["1", "5", "6"], later=("ODD",))
    assert (found["match"], found["need"], found["later"], found["settled"]) == (1, 1, 1, 0)
    assert found["said"] == "1 matches what you chose before. 1 needs you. 1 can wait."
    assert tally(ITEMS, ["6"], "ODD", later=("ODD",))["need"] == 1  # it was asked for


def test_only_a_signature_files_anything_and_it_says_how_many() -> None:
    assert "post" not in PAGE and "onClick={() => void sign(found.groups)}" in PAGE
    assert "Sign for {plural(found.match, item)}" in PAGE


def test_it_ends_with_the_model_off() -> None:
    assert "if (!model || now.choices.length === 0" in PAGE
    assert "so there are no new guesses." in PAGE


def test_a_wrong_file_can_be_taken_out_after_a_question() -> None:
    assert '{added.undo !== "" && rows > 0 && !out.asked && (' in PAGE
    assert "Take {all} out again" in PAGE and "title={`Take ${all} out again?`}" in PAGE
    # Which form does it is the app's own business, and signing waits while it asks.
    assert "take_file_out" not in PAGE
    assert "{found && choosing && !out.asked && (" in PAGE
