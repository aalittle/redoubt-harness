"""At rest, under the pointer, pressed, open and busy can be told apart (ADR 0177)."""

import re
from itertools import pairwise
from pathlib import Path

CSS = (Path(__file__).resolve().parents[1] / "web" / "src" / "app" / "globals.css").read_text()
THEME = re.compile(r":root(?:\[data-theme=\"\w+\"\])? \{(.*?)\n\s*\}", re.DOTALL)


def light(color: tuple[float, ...]) -> float:
    parts = [one / 12.92 if one <= 0.04045 else ((one + 0.055) / 1.055) ** 2.4 for one in color]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(one: tuple[float, ...], other: tuple[float, ...]) -> float:
    high, low = sorted((light(one), light(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def themes() -> list[dict[str, tuple[float, ...]]]:
    """Each app's colors, light and dark. What a theme does not say is as in the first one."""
    found: list[dict[str, tuple[float, ...]]] = []
    for block in THEME.findall(CSS):
        colors = {
            name: tuple(int(value[at : at + 2], 16) / 255 for at in (0, 2, 4))
            for name, value in re.findall(r"--([\w-]+): #(\w{6});", block)
        }
        if "side" in colors:
            found.append({**(found[0] if found else {}), **colors})
    assert len(found) == 6
    return found


def mixed(selector: str, colors: dict[str, tuple[float, ...]]) -> tuple[float, ...]:
    """The color that a rule mixes, worked out from the numbers in the rule."""
    rule = (
        re.escape(selector)
        + r"[^\n]*color-mix\(in srgb, var\(--([\w-]+)\) (\d+)%, var\(--([\w-]+)\)\)"
    )
    found = re.search(rule, CSS)
    assert found is not None, selector
    part = int(found[2]) / 100
    pairs = zip(colors[found[1]], colors[found[3]], strict=True)
    return tuple(one * part + other * (1 - part) for one, other in pairs)


def test_each_step_in_a_menu_has_a_color_of_its_own() -> None:
    at_open = ":is(.apps ul, .side, .side .chats-latest) [aria-current]"
    for colors in themes():
        steps = [
            colors["side"],
            mixed("--side-over:", colors),
            colors["side-open"],  # pressed, and open
            mixed(f"{at_open}:hover", colors),
            mixed(f"{at_open}:active", colors),
        ]
        for one, other in pairwise(steps):
            assert contrast(one, other) > 1.1
        for step in steps:
            assert contrast(step, colors["side-ink"]) >= 4.5


def test_each_step_of_a_button_has_a_color_of_its_own_and_can_be_read() -> None:
    for colors in themes():
        plain = [colors["field"], colors["tick"], colors["line"]]
        main = [
            colors["act"],
            *(mixed(f"button.main:{one}:not", colors) for one in ("hover", "active")),
        ]
        for steps, words in ((plain, "ink"), (main, "on-act")):
            for one, other in pairwise(steps):
                assert contrast(one, other) > 1.05
            for step in steps:
                assert contrast(step, colors[words]) >= 4.5


def test_the_open_place_is_told_by_more_than_a_color_and_moves_nothing() -> None:
    assert '.side [aria-current]::before { content: "";' in CSS
    assert ".side [aria-current] { -webkit-text-stroke: 0.5px currentColor; }" in CSS
    assert not re.search(
        r"\.(?:side|five|rest|chats-latest) \[aria-current\][^{]*\{[^}]*font-weight", CSS
    )


def test_a_color_under_the_pointer_changes_at_once() -> None:
    for moves in re.findall(r"transition: ([^;]+);", CSS):
        assert not re.search(r"background|color|\ball\b", moves), moves


def test_a_wait_is_shown_after_a_moment_and_changes_no_size() -> None:
    rule = CSS.split("button[data-busy]::after {")[1].split("}")[0]
    assert "position: absolute;" in rule and "transition: opacity 0.1s 0.2s;" in rule
    assert "@starting-style { button[data-busy]::after { opacity: 0; } }" in CSS
    # A system's high contrast takes an author's background away, and keeps a border.
    assert "border-top: 3px solid;" in rule and "background" not in rule


def test_an_open_tab_keeps_its_line_under_the_pointer() -> None:
    assert ".tabs a:not([aria-current]):hover { border-bottom-color: var(--line); }" in CSS
    for rule in re.findall(r"\.tabs a:(?:hover|active) \{[^}]*\}", CSS):
        assert "border" not in rule


def test_a_list_that_is_off_does_not_look_as_if_it_works() -> None:
    (waits,) = re.findall(r"([^\n]*) \{ cursor: progress; \}", CSS)
    assert waits == 'button[aria-disabled]:not([data-off], [role="combobox"])'


def test_safari_can_follow_the_color_of_the_open_app() -> None:
    """It takes the color of `body`, and none from a bar that has a filter (ADR 0178)."""
    assert "background: linear-gradient(var(--ground) 0 0) var(--side);" in CSS
    assert ".apps { position: relative; z-index: 12; backdrop-filter: saturate(1);" in CSS
