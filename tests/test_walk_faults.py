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


def looked_at_next(messages: str) -> int | None:
    script = (
        f"import {{ next }} from {json.dumps((WEB / 'said.ts').as_uri())};"
        f"console.log(JSON.stringify(next({messages})));"
    )
    run = subprocess.run(
        [str(NODE), "--experimental-strip-types", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(run.stdout)


@pytest.mark.parametrize(
    ("messages", "expected"),
    [
        ("[]", None),
        ("[{ text: 'Undone', at: 0 }]", 10_000),
        ("[{ text: 'Removed', at: 0, undo: () => {}, stands: true }]", None),
        ("[{ text: 'It failed', at: 0, bad: true }]", None),
        ("[{ text: 'a', at: 0, undo: () => {} }, { text: 'b', at: 1, undo: () => {} }]", 10_000),
    ],
)
def test_a_message_with_nothing_to_do_goes_by_itself(messages: str, expected: int | None) -> None:
    assert looked_at_next(messages) == expected


def test_the_reason_beside_a_button_is_not_drawn_as_the_reasons_of_a_month() -> None:
    assert '<span id={why} className="reason">' in SOURCE["parts.tsx"]
    assert '<section className="why"' in SOURCE["Why.tsx"]
    assert "background" not in sets(".reason")


def test_what_opens_is_high_enough_for_a_finger() -> None:
    assert "details:not(.info) > summary { min-height: 44px;" in CSS


def test_on_a_phone_the_amount_of_a_row_is_seen_without_scrolling() -> None:
    assert "position: absolute" in sets(".behind .summing .sum")
    figures = SOURCE["Figures.tsx"]
    assert 'className={at >= 0 ? "summing" : undefined}' in figures
    assert 'name === total?.column ? "sum" :' in figures


def test_the_keyboard_has_somewhere_to_go_when_what_was_pressed_goes() -> None:
    why = SOURCE["Why.tsx"]
    pressed = why.split("onClick={() => {")[1].split("}}")[0]
    assert pressed.index("place.current?.focus(") < pressed.index("look.begin(")


def test_an_owner_who_is_made_a_viewer_is_told() -> None:
    page = (WEB / "app" / "page.tsx").read_text()
    assert "a change you made after that was not saved." in page
    assert 'else if (before?.role === "owner") setLowered(true);' in page


def test_a_reason_starts_with_a_capital_letter() -> None:
    assert "new Failed(error.charAt(0).toUpperCase() + error.slice(1)," in SOURCE["api.ts"]
