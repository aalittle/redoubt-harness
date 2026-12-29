"""Where the keyboard goes when an action ends. Runs web/src/handback.ts as it is."""

import json
import re
import subprocess
from pathlib import Path

import nodejs_wheel

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
SOURCE = WEB / "handback.ts"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"

# A page with a button that was pressed. Turning it off leaves the keyboard on the body. `around`
# puts one thing after another inside a third, and `lands` says which may have the keyboard.
PAGE = """
const said = [];
const body = { name: "body" };
const page = { activeElement: body, body, querySelectorAll: () => there };
let there = []; // what is marked on the page by the end
const one = (name, lands = null) => ({
  name, isConnected: true, disabled: false, form: null,
  parentElement: null, nextElementSibling: null, previousElementSibling: null,
  getAttribute: (what) => what === "data-lands" ? lands : null,
  focus: (how) => { said.push([name, how]); },
});
const around = (outer, ...inner) => inner.forEach((each, at) => {
  each.parentElement = outer;
  each.previousElementSibling = inner[at - 1] ?? null;
  each.nextElementSibling = inner[at + 1] ?? null;
});
const save = one("save"), other = one("other");
const list = one("list", ""), first = one("first", "");
const card = one("card", "group 7"), last = one("last", "");
around(list, first, card, last);
around(card, save);
"""


def focused(script: str) -> list[list[object]]:
    """What was given the keyboard, in order."""
    source = f"import {{ handBack, started }} from {json.dumps(SOURCE.as_uri())}; {PAGE} {script}"
    done = subprocess.run(
        [
            *(NODE, "--experimental-strip-types", "--input-type=module", "-e"),
            f"{source}; console.log(JSON.stringify(said));",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


START = "page.activeElement = save; let from = started(null, page); page.activeElement = body;"


def test_the_pressed_button_gets_the_keyboard_back_without_a_jump() -> None:
    assert focused(f"{START} handBack(from, page);") == [["save", {"preventScroll": True}]]


def test_the_first_button_gets_it_back_after_a_second_action_with_it_turned_off() -> None:
    again = "from = started(from, page); handBack(from, page);"
    assert focused(f"{START} {again}") == [["save", {"preventScroll": True}]]


def test_a_new_action_from_another_button_is_that_button_s() -> None:
    other = "page.activeElement = other; from = started(from, page); page.activeElement = body;"
    assert focused(f"{START} {other} handBack(from, page);")[0][0] == "other"


def test_nothing_moves_when_the_view_or_the_person_moved_it() -> None:
    assert focused(f"{START} page.activeElement = other; handBack(from, page);") == []


GONE = f"{START} save.isConnected = card.isConnected = false;"


def test_when_the_button_went_with_its_card_the_next_card_gets_the_keyboard() -> None:
    """So that a person can go down a list of approvals without starting at the top each time."""
    assert focused(f"{GONE} handBack(from, page);") == [["last", {"preventScroll": True}]]


def test_with_no_card_after_it_the_one_before_gets_it_and_then_the_list() -> None:
    assert focused(f"{GONE} last.isConnected = false; handBack(from, page);")[0][0] == "first"
    alone = "last.isConnected = first.isConnected = false;"
    assert focused(f"{GONE} {alone} handBack(from, page);")[0][0] == "list"


def test_a_button_that_is_gone_from_a_card_that_stays_leaves_it_on_the_card() -> None:
    assert focused(f"{START} save.isConnected = false; handBack(from, page);")[0][0] == "card"


def test_a_card_that_was_made_anew_is_the_same_card() -> None:
    """Some rows of a group were decided, and the others still wait in it."""
    anew = 'there = [first, one("the same group", "group 7"), last];'
    assert focused(f"{GONE} {anew} handBack(from, page);") == [
        ["the same group", {"preventScroll": False}]  # it can stand further down now
    ]


def test_nothing_is_given_the_keyboard_that_does_not_ask_for_it() -> None:
    """A view that moves it a moment later looks whether anything has it first."""
    bare = "for (const each of [list, first, card, last]) each.getAttribute = () => null;"
    assert focused(f"{bare} {GONE} handBack(from, page);") == []


def test_a_button_that_is_off_because_its_box_is_empty_gives_it_to_the_box() -> None:
    """The note was saved and the box is empty again, for the next one."""
    form = "save.form = { querySelector: (what) => what.includes('input:invalid') ? other : null };"
    off = f"{form} {START} save.disabled = true;"
    assert focused(f"{off} handBack(from, page);") == [["other", {"preventScroll": True}]]
    assert focused(f"{form} {START} handBack(from, page);")[0][0] == "save"


def test_a_button_that_went_off_and_still_has_it_gives_it_to_what_comes_next() -> None:
    """A button of `parts.tsx` that is off keeps the keyboard, so nothing has taken it away."""
    form = "save.form = { querySelector: () => other };"
    off = 'save.getAttribute = (what) => what === "aria-disabled" ? "true" : null;'
    start = f"page.activeElement = save; const from = started(null, page); {off}"
    assert focused(f"{form} {start} handBack(from, page);")[0][0] == "other"
    assert focused(f"{start} handBack(from, page);")[0][0] == "card"
    assert focused(f"{start} page.activeElement = other; handBack(from, page);") == []


def test_a_button_that_stays_off_and_has_no_box_leaves_it_on_the_card() -> None:
    assert focused(f"{START} save.disabled = true; handBack(from, page);")[0][0] == "card"


def test_an_action_that_no_control_started_moves_nothing() -> None:
    assert focused("handBack(started(null, page), page);") == []


def test_every_action_of_the_page_does_this() -> None:
    """It is in the one hook that all of them use, after the view has had its turn."""
    hook = (
        (WEB / "shared.tsx").read_text().split("export function useAction()")[1].split("\n}\n")[0]
    )
    assert re.search(r"setTimeout\(\(\) => \{\s+handBack\(from\.current, document\);", hook)
    assert hook.index("from.current = started(") < hook.index("setBusy(true)")


def test_what_is_decided_or_undone_has_somewhere_for_the_keyboard_to_go() -> None:
    """Approving takes the card away, and undoing takes the button away."""
    review, figures = ((WEB / f"{name}.tsx").read_text() for name in ("Review", "Figures"))
    assert "proposal.id)} {...lands(proposal.id)}" in review
    assert review.count("<section {...lands()}") == review.count("<section ")
    for name in ("Signature", "Reminders"):  # their heading, since the button may be gone
        part = (WEB / f"{name}.tsx").read_text()
        assert "<h2 ref={heading} tabIndex={-1}>" in part and "heading.current?.focus()" in part
    assert '<div ref={told} {...lands()} role="status" className="said">' in figures


def test_what_comes_into_view_is_clear_of_the_places_and_the_message() -> None:
    """The message stands 16 px above the bottom of the window, and is 52 px high or more."""
    styles = (WEB / "app" / "globals.css").read_text()
    assert "[data-lands] { scroll-margin: 20px 0 calc(var(--under) + 120px); }" in styles
    assert '[role="status"].note.low { min-height: 52px;' in styles
    low = '[role="status"].note.low:not(.empty)'
    assert f"{low} {{ top: auto; bottom: calc(var(--under) + 16px); }}" in styles


def test_a_saved_change_puts_the_keyboard_on_what_was_saved() -> None:
    """The change being checked goes away, and what comes says "Saved" with the way to undo it."""
    figures = (WEB / "Figures.tsx").read_text()
    save = figures.split("const save = (rows")[1].split("const undo =")[0]
    assert save.index("approve(") < save.index("telling.current = true;") < save.index("open(")
    assert (
        "if (shown?.view && telling.current) {" in figures and "told.current?.focus();" in figures
    )
