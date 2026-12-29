"""One row open beside its list (#413), as the harness checks it and the page draws it."""

import re
from pathlib import Path

import pytest

from redoubt.surface import Act, FormField, Opened, Option, ScreenView, SurfaceError, screen_json

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
OPENED = (WEB / "Opened.tsx").read_text()
SHEET = (WEB / "Sheet.tsx").read_text()
FIGURES = (WEB / "Figures.tsx").read_text()
STYLES = (WEB / "app" / "globals.css").read_text()
FIELD = FormField("kind", "Kind", options=("A", "B"))


def test_what_an_act_opens_has_a_button() -> None:
    Act("Do it", "form", {})  # done on the press
    Act("Do it", "form", {}, (FIELD,), does="Do it", most=2)
    for wrong, why in (
        ({"fields": (FIELD,)}, "needs a button"),
        ({"note": "What it does."}, "needs a button"),
        ({"most": 2}, "no fields"),
    ):
        with pytest.raises(ValueError, match=why):
            Act("Do it", "form", {}, **wrong)  # type: ignore[arg-type]


def test_it_names_the_question_behind_it() -> None:
    found = Opened(
        "Rose", "$9.00", "", "gone", "Kind", "A", None, "1", "A", None, (), (), ("", ""), "",
        Option("all", "Back"),
    )  # fmt: skip
    with pytest.raises(SurfaceError, match="did not ask"):
        screen_json(ScreenView("H", "", [found]), [])


def test_every_change_goes_the_one_way_that_saves_with_an_undo() -> None:
    assert OPENED.count("await ask(form, values)") == 1 and "useAsk()" in OPENED
    assert "post(" not in OPENED and "/api/" not in OPENED
    assert "if (!meant()) return;" in OPENED  # a press meant for what stood there before
    assert "off={act.off || false}" in OPENED  # it says why, and can't be pressed
    assert "since: block.pick" in OPENED  # refused if it is not as shown any more


def test_the_keyboard_goes_in_and_back_to_the_row() -> None:
    assert "heading.current?.focus({ preventScroll: true })" in OPENED
    assert re.search(r"<Opened\s+key=\{pick\}", FIGURES)  # another one starts afresh
    assert "data-opens={opens}" in SHEET and "aria-expanded={open}" in SHEET
    assert "one.dataset.opens === from.current)?.focus(" in FIGURES


def test_the_page_and_its_styles_agree_on_when_it_takes_the_place_of_the_list() -> None:
    (width,) = re.findall(
        r'NARROW = \(\) => window\.matchMedia\("\(max-width: (\d+)px\)"\)', FIGURES
    )
    beside = STYLES.split(f"@media (min-width: {int(width) + 1}px) {{\n")[1]
    assert beside.startswith("  :is(.opened-one, .gathered) { position: sticky")
    alone = STYLES.split(f"@media (max-width: {width}px) {{ /* it takes the place of the list")[1]
    assert ".narrow-only { display: inline; }" in alone.split("\n}\n")[0]
