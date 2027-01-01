"""Buttons, lists and tick boxes come from one file (docs/design). These read the page's source, and
run what finds a choice in a list."""

import json
import re
import subprocess
from pathlib import Path

import nodejs_wheel

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"
PARTS = (WEB / "parts.tsx").read_text()
VIEWS = {path.name: path.read_text() for path in WEB.rglob("*.tsx") if path.name != "parts.tsx"}
NAMES = ["Choose…", "Dining", "Eating at work", "Gas", "Gifts", "Groceries", "Santé", "Work, meals"]


def ran(script: str) -> object:
    source = f"import {{ found, moved }} from {json.dumps((WEB / 'picking.ts').as_uri())};"
    done = subprocess.run(
        [
            *(NODE, "--experimental-strip-types", "--input-type=module", "-e"),
            f"{source} const names = {json.dumps(NAMES)}; console.log(JSON.stringify({script}));",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def typed(text: str, at: int) -> str | None:
    index = ran(f"found(names, {json.dumps(text)}, {at})")
    return None if index is None else NAMES[int(str(index))]


def test_typing_finds_a_choice_by_its_start_then_by_a_word_then_by_any_part() -> None:
    assert typed("gr", 0) == "Groceries"
    assert typed("work", 0) == "Work, meals"  # before the one that only has the word in it
    assert typed("meal", 0) == "Work, meals"
    assert typed("ocer", 0) == "Groceries"
    assert typed("sante", 0) == "Santé"
    assert typed("xyz", 0) is None and typed(" ", 0) is None


def test_the_same_letter_again_goes_to_the_next_one_and_round() -> None:
    assert [typed("g", 0), typed("g", 3), typed("gg", 4), typed("ggg", 5)] == [
        *("Gas", "Gifts", "Groceries", "Gas")
    ]


def test_a_second_letter_keeps_the_choice_that_still_fits() -> None:
    assert typed("gi", NAMES.index("Gifts")) == "Gifts"
    assert typed("d", -1) == "Dining"  # nothing is chosen yet


def test_the_arrows_stop_at_the_ends() -> None:
    moves = "['ArrowDown', 'ArrowUp', 'PageDown', 'PageUp', 'Home', 'End', 'x']"
    assert ran(f"{moves}.map((key) => moved(key, 0, 4))") == [1, 0, 3, 0, 0, 3, None]
    assert ran(f"{moves}.map((key) => moved(key, 3, 4))") == [3, 2, 3, 0, 0, 3, None]


def test_no_view_has_a_button_a_list_or_a_tick_box_of_its_own() -> None:
    for name, source in VIEWS.items():
        found = re.findall(r"<(?:button|select)\b|type=\"(?:checkbox|radio)\"", source)
        assert not found, (name, found)


def test_a_part_that_is_off_or_busy_keeps_the_keyboard_and_does_nothing() -> None:
    """The browser takes the keyboard away from a control with `disabled`."""
    assert not re.search(r"(?<![\w-])disabled[=:]", PARTS)
    assert "if (stopped) return event.preventDefault();" in PARTS
    assert "!busy && onTick(event.target.checked)" in PARTS
    assert PARTS.count("if (busy") == 2  # a key and a press, in a list


def test_only_the_button_that_was_pressed_shows_the_wait() -> None:
    """All of a view wait together. The words stay, so the button keeps its size."""
    assert "setStarted(busy && performance.now() - pressed.current < SOON);" in PARTS
    assert "data-busy={(busy && started) || undefined}" in PARTS
    for name, source in VIEWS.items():
        for button in re.findall(r"<Button\b.*?</Button>", source, re.DOTALL):
            changing = re.search(r">\s*\{(?:busy|checking|saving|sending|stopping)\s*\?", button)
            assert changing is None, (name, button)


def test_a_list_has_a_name_of_its_own() -> None:
    """In a label it would be named by all of the label, and so by every choice while it is open."""
    assert "\n  name: string;" in PARTS.split("export function List(")[1].split("}) {")[0]
    assert "aria-label={name}" in PARTS


def test_a_list_opens_on_the_current_choice_and_only_a_press_chooses() -> None:
    assert "option.value === value" in PARTS
    # Opening it moves the mark, and `choose` is called for a press, Enter or a space alone.
    assert "setAt(open ? null : start);" in PARTS
    assert PARTS.count("choose(") == 2 and "onClick={() => choose(index)}" in PARTS


def test_a_page_has_one_main_button() -> None:
    """Those that can be on a page together, by what decides between them."""
    main = {name: source.count('"main"') for name, source in VIEWS.items() if '"main"' in source}
    main["page.tsx"] -= 1  # the element's own id
    main["Chat.tsx"] -= 1
    # It has the element too, and gives it the keyboard. Its buttons are all plain.
    assert main.pop("Alone.tsx") == sum(
        VIEWS["Alone.tsx"].count(one) for one in ('id="main"', 'ById("main")')
    )
    apart = {
        # To save a change, or else Send.
        "Chat.tsx": "main={(over || alone !== undefined) && turn.change === waits}",
        "Grids.tsx": "owner && first && !adding && (",  # the button that opens a form, or the form
        "Import.tsx": "if (question) {",  # which file it is, or a question about it
        "Inquiry.tsx": 'className={found ? undefined : "main"}',  # or the next question
        "Starting.tsx": "if (saved",  # what stands there once it is saved
    }
    assert {name for name, count in main.items() if count > 1} == set(apart)
    for name, decides in apart.items():
        # A better question takes the place of the next one, where the app has no answer.
        assert main[name] == 2 + (name == "Inquiry.tsx") and decides in VIEWS[name], name
    assert "{found && !found.instead && shown.follow_ups && <More" in VIEWS["Inquiry.tsx"]
    assert 'action === "approve" && at === 0 ? "main"' in VIEWS["Review.tsx"]
    for name in ("Banner.tsx", "Letter.tsx", "Figures.tsx"):
        assert name not in main, name  # each stands on a page beside another view's
