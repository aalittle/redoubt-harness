"""Faults that a walk through the whole app in a browser found (#431). What only a browser shows is
held here by the code that prevents it."""

import json
import re
import subprocess
from pathlib import Path

import nodejs_wheel
import pytest

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"
SOURCE = {path.name: path.read_text() for path in WEB.glob("*.ts*")}
CSS = (WEB / "app" / "globals.css").read_text()


def sets(which: str) -> str:
    """What the page's styles set for exactly these selectors."""
    found = re.findall(rf"(?:^|\n) *{re.escape(which)} \{{([^{{}}]*)\}}", CSS)
    assert len(found) == 1, (which, len(found))
    return found[0]


def looked_at_next(messages: str) -> str | None:
    script = (
        f"import {{ next }} from {json.dumps((WEB / 'said.ts').as_uri())};"
        f"console.log(JSON.stringify(next({messages})?.text ?? null));"
    )
    run = subprocess.run(
        [str(NODE), "--experimental-strip-types", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(run.stdout)


def test_a_message_never_lies_over_a_bar_with_buttons() -> None:
    """ "Undone" stood over Heading and Continue, and stayed there."""
    for bar in (".act", ".gathered"):
        assert "inset: 16px 16px auto" in sets(f"html:has({bar}) .saves"), bar


@pytest.mark.parametrize(
    ("messages", "expected"),
    [
        ("[]", None),
        ("[{ text: 'Undone', at: 0 }]", "Undone"),
        ("[{ text: 'Saved', at: 0, undo: () => {} }]", None),
        ("[{ text: 'It failed', at: 0, bad: true }]", None),
        ("[{ text: 'a', at: 0, undo: () => {} }, { text: 'b', at: 1, undo: () => {} }]", "a"),
    ],
)
def test_a_message_with_nothing_to_do_goes_by_itself(messages: str, expected: str | None) -> None:
    assert looked_at_next(messages) == expected


def test_what_the_keyboard_is_on_is_never_behind_the_bar() -> None:
    room = r"html:has\(\.act\) \{ scroll-padding-bottom: calc\(var\(--under\) \+ (\d+)px\)"
    found = re.search(room, CSS)
    assert found is not None and int(found[1]) >= 96


def test_a_card_beside_a_plan_keeps_its_own_rows() -> None:
    """The rows of the sums reached into the card that asks to confirm, and drew "Rent" one letter
    to a line."""
    assert not re.search(r"\.what-is-left dl\b|\.what-is-left dd\b", CSS)
    assert "display: block" in sets(".what-is-left > .confirm dl > div")


def test_the_reason_beside_a_button_is_not_drawn_as_the_reasons_of_a_month() -> None:
    assert '<span id={why} className="reason">' in SOURCE["parts.tsx"]
    assert '<section className="why"' in SOURCE["Why.tsx"]
    assert "background" not in sets(".reason")


def test_a_page_with_two_columns_is_wide_enough_for_both() -> None:
    wide = re.search(r"\.paper:is\(\.wide, :has\(([^)]*)\)\)", CSS)
    assert wide is not None
    pairs = re.findall(r"\.blocks:has\(> ([^)]*)\) \{ grid-template-columns", CSS)
    beside = {pair for pair in pairs if pair.startswith((".parted", ".beside", ".lined"))}
    assert beside == {".parted", ".beside + .why", ".lined + .stands"}
    assert beside <= set(wide[1].split(", "))


def test_the_figures_of_an_answer_take_the_whole_width() -> None:
    """With automatic margins they were as narrow as their words, and a month's bar 4 px wide."""
    assert "width: 100%" in sets(".answered > .figures")
    assert "details:not(.info) > summary { min-height: 44px;" in CSS


def test_on_a_phone_the_amount_of_a_row_is_seen_without_scrolling() -> None:
    assert "position: absolute" in sets(".behind .summing .sum")
    figures = SOURCE["Figures.tsx"]
    assert 'className={at >= 0 ? "summing" : undefined}' in figures
    assert 'name === total?.column ? "sum" :' in figures


def test_the_keyboard_has_somewhere_to_go_when_what_was_pressed_goes() -> None:
    planner, goals, why = SOURCE["Planner.tsx"], SOURCE["Goals.tsx"], SOURCE["Why.tsx"]
    drop = planner.split("const drop = () => {")[1].split("};")[0]
    assert "onKeep(undefined);" in drop and "top.current?.focus();" in drop
    assert planner.count("onKeep(undefined)") == 2  # that one, and after a save
    assert goals.count("place.current?.focus();") == 2  # after Add it, and after Remove
    pressed = why.split("onClick={() => {")[1].split("}}")[0]
    assert pressed.index("place.current?.focus(") < pressed.index("look.begin(")
    # With `was` in it, amounts that someone else saved first would make all of it anew.
    assert "key={`${block.label} ${balanceAt(block).about}`}" in SOURCE["Figures.tsx"]


def test_an_owner_who_is_made_a_viewer_is_told() -> None:
    page = (WEB / "app" / "page.tsx").read_text()
    assert "a change you made after that was not saved." in page
    assert 'else if (before?.role === "owner") setLowered(true);' in page


def test_a_reason_starts_with_a_capital_letter() -> None:
    assert "new Failed(error.charAt(0).toUpperCase() + error.slice(1)," in SOURCE["api.ts"]
