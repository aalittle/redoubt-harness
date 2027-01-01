"""The styles use the design's tokens and nothing else (docs/design, ADR 0109)."""

import json
import re
from pathlib import Path

import pytest

from redoubt.surface import THEMES

ROOT = Path(__file__).resolve().parents[1]
TOKENS = json.loads((ROOT / "docs" / "design" / "tokens.json").read_text())
STYLES = re.sub(r"/\*.*?\*/", "", (ROOT / "web/src/app/globals.css").read_text(), flags=re.DOTALL)
# What the design calls a color, and what the styles do.
NAMES = {
    "rail": "side",
    "ri": "side-ink",
    "rq": "side-quiet",
    "ron": "side-open",
    "rn": "name",
    "rcb": "count",
    "rc": "on-count",
    "ground": "ground",
    "ink": "ink",
    "q": "quiet",
    "line": "line",
    "act": "act",
    "on": "on-act",
    "need": "need",
    "needb": "need-bar",
    "tick": "tick",
    "band": "band",
    "fld": "field",
    "err": "error",
    "errb": "on-error",
}
# Each is read on each that follows it, and needs 4.5 to 1. After a colon, a border or a line that
# has to be seen, and needs 3 to 1.
READ = {
    "ink": ("ground", "tick", "need", "field", "on-error", "band"),
    "quiet": ("ground", "tick", "need", "field"),
    "act": ("ground", "tick"),
    "on-act": ("act",),
    "error": ("on-error", "ground"),
    "on-error": ("error",),
    "side-ink": ("side", "side-open"),
    "side-quiet": ("side",),
    "name": ("side", "side-open"),
    "on-count": ("count",),
}
SEEN = {"need-bar": ("need", "ground"), "count": ("side",), "side-quiet": ("side-open",)}


OTHERS = TOKENS["themes, where they differ from the above"]
MODES = pytest.mark.parametrize("mode", ["light", "dark"])


def written(theme: str, mode: str) -> dict[str, str]:
    """What the styles say for one theme. The first is for every page, and has no name."""
    of = "" if theme == THEMES[0] else f'[data-theme="{theme}"]'
    start = "\n:root" if mode == "light" else "\n@media (prefers-color-scheme: dark) {\n  :root"
    [text] = [
        part.split("}")[0]
        for part in STYLES.split(f"{start}{of} {{")[1:]
        if "--ground" in part.split("}")[0]
    ]
    return dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6});", text))


def colors(theme: str, mode: str) -> dict[str, str]:
    return written(THEMES[0], mode) | written(theme, mode)


def contrast(one: str, other: str) -> float:
    def light(color: str) -> float:
        parts = [int(color[at : at + 2], 16) / 255 for at in (1, 3, 5)]
        parts = [p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]

    high, low = sorted((light(one), light(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@MODES
def test_the_colors_are_the_design_s(mode: str) -> None:
    drawn = {NAMES[name]: color.lower() for name, color in TOKENS[mode].items() if name in NAMES}
    assert written(THEMES[0], mode) == drawn
    # The words on the open place are drawn a little lighter than the side's. One color does both.
    assert set(TOKENS[mode]) - set(NAMES) == {"roni"}


def test_every_theme_an_app_can_pick_is_drawn() -> None:
    assert set(OTHERS) == set(THEMES[1:])
    assert set(re.findall(r'data-theme="(\w+)"', STYLES)) == set(OTHERS)


@MODES
@pytest.mark.parametrize("theme", THEMES[1:])
def test_another_theme_changes_every_color_but_the_ones_that_say_something(
    theme: str, mode: str
) -> None:
    assert written(theme, mode) == {NAMES[name]: c for name, c in OTHERS[theme][mode].items()}
    kept = {"need", "need-bar", "count", "error", "on-error"}  # yellow waits, and red is an error
    assert set(written(theme, mode)) == set(NAMES.values()) - kept


@MODES
@pytest.mark.parametrize("theme", THEMES)
def test_words_and_borders_can_be_read(theme: str, mode: str) -> None:
    found = colors(theme, mode)
    for pairs, least in ((READ, 4.5), (SEEN, 3.0)):
        for front, backs in pairs.items():
            for back in backs:
                assert contrast(found[front], found[back]) >= least, (front, back)


def test_every_size_is_on_a_scale() -> None:
    rules = re.findall(r"(?<![\w-])([a-z][a-z-]*)\s*:\s*([^;{}]+)(?=[;}])", STYLES)

    def used(which: str, least: float = 0) -> set[float]:
        values = [value for name, value in rules if re.fullmatch(which, name)]
        found = {float(n) for v in values for n in re.findall(r"(?<![\w.#-])(\d+(?:\.\d+)?)px", v)}
        return {size for size in found if size > least}

    assert used("font-size") <= {float(size) for size in TOKENS["text px: line px"]}
    assert used("(padding|margin)(-[a-z]+)*|(row-|column-)?gap", 1) <= set(TOKENS["space px"])
    assert used("border(-[a-z]+)*-radius") <= set(TOKENS["corner px"])
    assert used("(border|outline)(-(top|right|bottom|left|width|block|inline))?") <= set(
        TOKENS["border px"]
    )
    weights = {value.strip() for name, value in rules if name == "font-weight"}
    assert weights <= {str(weight) for weight in TOKENS["weights"]}
    short = [value.split("px")[0] for name, value in rules if name == "font" and "px" in value]
    assert {value.split()[-1] for value in short} <= set(TOKENS["text px: line px"])


def test_what_the_browser_draws_itself_is_the_design_s_too() -> None:
    """Seen in a browser: words in bold at 700 and 900, blue tick boxes, and small print in the
    typeface for large words."""
    assert "\nstrong, b { font-weight: 600; }" in STYLES
    assert re.findall(r"accent-color: ([^;]+);", STYLES) == ["var(--act)"]
    assert "\nlabel, .by { font-family: var(--plain); }" in STYLES


def test_the_typefaces_and_their_licenses_ship_with_the_page() -> None:
    layout = (ROOT / "web/src/app/layout.tsx").read_text()
    licenses = (ROOT / "web/public/font-licenses.txt").read_text()
    for package, family in (("hanken-grotesk", "Hanken Grotesk"), ("newsreader", "Newsreader")):
        assert f'import "@fontsource-variable/{package}' in layout
        assert f'"{family} Variable"' in STYLES and f"\n{family}\n" in licenses
    assert licenses.count("SIL OPEN FONT LICENSE Version 1.1") == 2
