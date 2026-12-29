"""The list with one line for each row (#412), as the page draws it."""

import re
from pathlib import Path

import pytest

from redoubt.surface import (
    Aside,
    Column,
    Edit,
    Entry,
    Fact,
    Option,
    Paragraph,
    ScreenView,
    Sheet,
    SurfaceError,
    screen_json,
)

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
SHEET = (WEB / "Sheet.tsx").read_text()
FIGURES = (WEB / "Figures.tsx").read_text()
PARTS = (WEB / "parts.tsx").read_text()
STYLES = (WEB / "app" / "globals.css").read_text()
KIND = Column("Kind", edit=Edit("form", "kind", [Option("", "None"), Option("a", "A")]))


def test_what_stands_beside_a_cell_fits_the_row_and_its_list() -> None:
    Sheet("S", [KIND], [Entry(["A?"], "1", [""], [Aside("a guess", "guess", "a")])], [], "q")
    for wrong, why in (
        ([Aside("x"), None], "another number of cells"),
        ([Aside("a guess", "guess", "b")], "not in the list"),
    ):
        with pytest.raises(ValueError, match=why):
            Sheet("S", [KIND], [Entry(["A?"], "1", [""], wrong)], [], "q")


def test_a_number_in_the_headline_has_a_question_too() -> None:
    fact = Fact("$9", "q", "all")
    with pytest.raises(SurfaceError, match="did not ask"):
        screen_json(ScreenView("", "", (), title=Paragraph(["It is ", fact])), [])
    with pytest.raises(SurfaceError, match="names no question"):
        screen_json(ScreenView("", "", (), title=Paragraph(["It is 9"])), [])
    assert screen_json(ScreenView("", "", ()), [])["title"] is None


def test_a_guess_is_marked_in_words_and_in_shape() -> None:
    assert 'guess={aside.how === "guess"}' in SHEET and "what={aside.text}" in SHEET
    assert ".mark-of > .guessed { border-bottom-style: dashed; }" in STYLES


def test_a_list_opens_on_the_guess_and_only_a_press_chooses_it() -> None:
    assert "first={mine ? undefined : (aside?.pick ?? undefined)}" in SHEET
    assert "option.value === (first ?? value)" in PARTS
    # Opening it moves the mark, and `choose` is called for a press, Enter or a space alone.
    assert "setAt(open ? null : start);" in PARTS
    assert PARTS.count("choose(") == 2 and "onClick={() => choose(index)}" in PARTS


def test_what_was_just_chosen_takes_the_place_of_the_guess() -> None:
    assert "const face = mine ? undefined :" in SHEET


def test_ticks_stay_when_the_page_is_turned_and_are_counted() -> None:
    assert "key={`${index} ${block.rows_of || pick}`}" in FIGURES
    assert "const ticked = [...seen, ...away];" in SHEET
    assert "on another page" in SHEET and "Untick all" in SHEET
    # One that is not as it was when it was ticked is no longer what the person ticked.
    assert "seen === at ? [] : [[value, seen]]" in SHEET


def test_a_filter_that_narrows_the_rows_is_never_out_of_view() -> None:
    hidden = re.findall(r"\.filters\.named:not\(\.all\) > (\S+) \{ display: none; \}", STYLES)
    assert sorted(hidden) == [".more:not(.set)", ".next:not(.set)"]
    assert "aria-expanded={every}" in FIGURES and "More filters" in FIGURES


def test_many_rows_fit_in_the_window() -> None:
    """36 px each. The board has 15 or more of them in a window of 1440 by 900."""
    assert ".lined :is(th, td) { height: 36px;" in STYLES
    # A phone shows two lines: the name and the amount, then what it is filed under and the day.
    assert ".stacks.lined tbody td.phone-hidden { display: none; }" in STYLES
    assert "white-space: nowrap" in STYLES.split(".stacks.lined tbody td.size {")[1].split("}")[0]


def test_only_what_is_known_is_said_while_other_rows_are_on_their_way() -> None:
    assert "`Getting ${one.label}.`" in FIGURES
    assert (
        "{wanted && named ? coming() : owner ? view.summary : view.viewer || view.summary}"
        in FIGURES
    )


def test_the_page_says_that_no_model_guesses_only_when_there_is_none() -> None:
    assert "noModel={around.pack.no_model !== null}" in FIGURES
    assert "{noModel && block.no_model && " in SHEET
