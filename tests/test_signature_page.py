"""What one signature in Review holds. Runs the page's own code, web/src/signing.ts, as
test_review_groups.py does for the groups."""

import json
import subprocess
from pathlib import Path
from typing import Any

from test_review_groups import MODEL, NODE, RULE, item

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
PAGE = (WEB / "Signature.tsx").read_text()
HOOK = (WEB / "useSigning.ts").read_text()  # what Review and the end of adding a file share
RUN = """
const page = await import(process.argv[1]);
const { queue, pulled } = JSON.parse(process.argv[2]);
const groups = page.toSign(queue, new Set(pulled));
const signed = page.signed(groups);
console.log(JSON.stringify({
  names: groups.map(({ name }) => name),
  unseen: groups.map(page.unseen),
  signed,
  changes: page.changesIn(signed),
}));
"""
GUESS = {**MODEL, "guess": True}


def signed_by_page(queue: dict[str, Any], *pulled: str) -> dict[str, Any]:
    """What the page would send, and what it lists. `pulled` are to be asked about instead."""
    sent = json.dumps({"queue": queue, "pulled": pulled})
    address = (WEB / "signing.ts").as_uri()
    command = [str(NODE), "--input-type=module", "-e", RUN, address, sent]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def page(items: list[dict[str, Any]], *pulled: str) -> dict[str, Any]:
    names = dict.fromkeys(one["group"] for one in items)
    first = [{"group": name, "note": "", "about": "", "held": ""} for name in names]
    return signed_by_page({"items": items, "choices": [], "first": first}, *pulled)


def test_a_guess_is_never_in_it() -> None:
    nothing = {"names": [], "unseen": [], "signed": [], "changes": 0}
    assert page([item("1", "SHOP", **GUESS), item("2", "OTHER")]) == nothing
    # Nor a group with one guess among its rows, or with two ideas.
    assert page([item("1", "SHOP", **RULE), item("2", "SHOP", **GUESS)]) == nothing
    assert page([item("1", **RULE), item("2", **{**RULE, "suggested": "Pets"})]) == nothing


def test_what_was_chosen_before_is_signed_as_it_was_seen() -> None:
    known = [item("1", "SHOP", current="Pets", **RULE), item("2", "SHOP", **RULE)]
    found = page([*known, item("3", "OTHER", **GUESS)])
    assert found["names"] == ["SHOP"] and found["changes"] == 2
    items = [
        {"id": "1", "current": "Pets", "choice": "Food"},
        {"id": "2", "current": None, "choice": "Food"},
    ]
    assert found["signed"] == [{"how": "before", "items": items, "values": None}]


def test_they_stand_in_the_packs_order_and_one_can_be_taken_out() -> None:
    items = [item("1", "SMALL", **RULE), item("2", "BIG", **RULE), item("3", "BIG", **RULE)]
    first = [{"group": name} for name in ("SMALL", "BIG")]
    queue = {"items": items, "choices": [], "first": first}
    assert signed_by_page(queue)["names"] == ["SMALL", "BIG"]
    left = signed_by_page(queue, "BIG")
    assert left["names"] == ["SMALL"] and left["changes"] == 1


def test_a_new_way_of_writing_a_known_name_is_shown() -> None:
    known = [item("1", "SHOP", "SHOP", **RULE), item("2", "SHOP", "SHOP*9", unseen=True, **RULE)]
    assert page(known)["unseen"] == [["SHOP*9"]]
    assert "Written a new way: {others.join" in PAGE


def test_the_page_lists_all_that_is_signed_and_the_number_on_the_button_is_theirs() -> None:
    assert "{groups.map((group) => {" in PAGE and ".slice(" not in PAGE and "<details" not in PAGE
    assert 'Sign for {groups.length === 1 ? "this one" : `these ${groups.length}`}' in PAGE
    assert "onClick={() => void sign(groups)}" in PAGE and "const all = signed(groups);" in HOOK
    assert "{ signature, signed: all, changes: changesIn(all) }" in HOOK


def test_signing_and_taking_it_back_are_all_that_it_saves() -> None:
    assert "post<" not in PAGE and HOOK.count("post<") == 2
    assert 'post<Outcome>("/api/queue/sign"' in HOOK
    assert 'post<Outcome>("/api/queue/take-back"' in HOOK


def test_it_is_not_offered_again_until_the_record_was_asked() -> None:
    assert "if (doubt !== null && mended > 0)" in HOOK
    for page in (PAGE, (WEB / "Added.tsx").read_text()):
        assert "{doubt ? (" in page and "} = useSigning({" in page
