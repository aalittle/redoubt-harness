"""The shapes a pack fills for the page, used by a pack that has nothing to do with money.

If this pack needed anything in the harness that only a finance pack has, that would show here.
"""

import json
import re
from dataclasses import asdict, replace
from decimal import Decimal
from pathlib import Path

import pytest
from garden.screens import ANSWERS, GardenLetter, GardenScreen

from redoubt.about import about_page
from redoubt.surface import (
    Bar,
    Bars,
    Branch,
    Fact,
    Figure,
    Filters,
    Flow,
    Notice,
    Notices,
    Option,
    PackSurface,
    Paragraph,
    Past,
    Row,
    Screen,
    ScreenView,
    Step,
    SurfaceError,
    Tab,
    Way,
    Word,
    screen_json,
)
from redoubt.surface.screen import BLOCK_NAMES, ON_LETTER

WEB = Path(__file__).parents[1] / "web/src"


def test_a_pack_with_nothing_to_do_with_money_can_offer_a_screen() -> None:
    screen: Screen = GardenScreen()
    assert PackSurface(screens=(screen,)).screens == (screen,)
    shown = json.loads(json.dumps(screen_json(screen.draw(ANSWERS), screen.questions())))
    assert [block["type"] for block in shown["blocks"]] == [
        "figure",
        "past",
        "listing",
    ]
    figure, past, listing = shown["blocks"]
    assert (figure["value"], figure["question"]) == ("3.5 L", "water")
    first = past["steps"][0]
    assert (first["label"], first["size"], first["value"]) == ("Monday", 2.5, "2.5 L")
    assert [step["unfinished"] for step in past["steps"]] == [False, True]
    assert [row["size"] for row in listing["rows"]] == [4.0, 11.0]
    assert shown["limits"] == ["Pots are not counted."]


def test_a_number_with_no_question_behind_it_is_refused() -> None:
    view = ScreenView("h", "s", [Figure("Water", "9 L", "made_up")])
    with pytest.raises(SurfaceError, match="did not ask"):
        screen_json(view, GardenScreen().questions())


def test_a_notice_names_its_question_and_the_change_that_settles_it() -> None:
    asked = GardenScreen().questions()

    def noticed(question: str) -> Notices:
        found = Notice("Dry bed", "No water in 3 days", question, "It is fine", "f", {"bed": "N"})
        return Notices("Look at this", [found])

    (block,) = screen_json(ScreenView("h", "s", [noticed("water")]), asked)["blocks"]
    assert block["type"] == "notices" and block["items"][0]["values"] == {"bed": "N"}
    with pytest.raises(SurfaceError, match="did not ask"):
        screen_json(ScreenView("h", "s", [noticed("made_up")]), asked)


def test_a_flow_is_refused_when_its_parts_do_not_come_to_the_whole() -> None:
    def flow(whole: str, *parts: str, inside: tuple[str, ...] = (), asked: str = "water") -> Flow:
        rows = [Row(f"Part {at}", Decimal(size), size) for at, size in enumerate(inside)]
        branches = [Branch(size, Decimal(size), size, rows) for size in parts]
        return Flow("Where it went", "In all", Decimal(whole), whole, branches, asked)

    asked = GardenScreen().questions()
    (block,) = screen_json(ScreenView("h", "", [flow("3.5", "2.5", "1")]), asked)["blocks"]
    assert (block["type"], block["size"]) == ("flow", 3.5)
    assert [one["size"] for one in block["branches"]] == [2.5, 1]
    assert flow("2", "2", inside=("1.5", "0.5")) and flow("0")
    with pytest.raises(ValueError, match=r"to the whole: Where it went$"):
        flow("3", "2.5", "1")
    with pytest.raises(ValueError, match="don't come to the whole: Where it went, 2"):
        flow("2", "2", inside=("1.5",))
    with pytest.raises(ValueError, match="thinner than nothing"):
        flow("1", "2", "-1")
    with pytest.raises(SurfaceError, match="did not ask"):
        screen_json(ScreenView("h", "s", [flow("1", "1", asked="made_up")]), asked)


def test_bars_are_refused_when_their_parts_could_not_be_told_apart() -> None:
    def bars(*labels: str, size: int = 1, asked: str = "water") -> Bars:
        parts = [Branch(label, Decimal(size), f"{size} l") for label in labels]
        rest = Branch("Left", Decimal(2), "2 l", rest=True)
        return Bars("Two weeks", [Bar("Now", "3 l used", [*parts, rest])], asked)

    asked = GardenScreen().questions()
    (block,) = screen_json(ScreenView("h", "", [bars("Beds")]), asked)["blocks"]
    assert block["type"] == "bars"
    assert [(one["label"], one["size"], one["rest"]) for one in block["bars"][0]["parts"]] == [
        ("Beds", 1, False),
        ("Left", 2, True),
    ]
    assert bars(*"abcdefgh")  # what is left over takes none of the eight colors
    with pytest.raises(ValueError, match="too many parts"):
        bars(*"abcdefghi")
    with pytest.raises(ValueError, match="the same name: Two weeks, Now"):
        bars("Beds", "Beds")
    with pytest.raises(ValueError, match="less than nothing"):
        bars("Beds", size=-1)
    with pytest.raises(SurfaceError, match="did not ask"):
        screen_json(ScreenView("h", "", [bars("Beds", asked="made_up")]), asked)


SIDES = Step(
    "May",
    "May",
    Decimal(3),
    "3 l",
    "3",
    under=Decimal(1),
    under_value="1 l",
    line=Decimal(2),
    line_value="2 l",
)


def test_a_column_with_more_to_tell_apart_names_all_of_it() -> None:
    both = Past("Water", [SIDES], "", "water", columns="In", under="Out", line="Kept")
    (block,) = screen_json(ScreenView("h", "", [both]), GardenScreen().questions())["blocks"]
    (step,) = block["steps"]
    assert (step["size"], step["under"], step["line"]) == (3, 1, 2)
    for names in ({"under": "Out", "line": "Kept"}, {"columns": "In", "line": "Kept"}):
        with pytest.raises(ValueError, match="name both: Water"):
            Past("Water", [SIDES], "", "water", **names)
    with pytest.raises(ValueError, match="name both: Water"):
        Past("Water", [SIDES], "", "water", columns="In", under="Out")
    with pytest.raises(ValueError, match="as its size: Water"):
        Past("Water", [replace(SIDES, under=Decimal(-1))], "", "water", columns="In", under="Out")
    for silent in (replace(SIDES, under_value=""), replace(SIDES, line_value="")):
        with pytest.raises(ValueError, match="as text too: Water"):
            Past("Water", [silent], "", "water", columns="In", under="Out", line="Kept")


def test_the_chat_is_told_each_amount_of_a_column_and_of_a_bar() -> None:
    past = Past("Water", [SIDES], "", "water", columns="In", under="Out", line="Kept")
    plain = Past("Rain", [Step("May", "May", Decimal(3), "3 l", "3")], "", "water")
    parts = [Branch("Beds", Decimal(2), "2 l"), Branch("Pots", Decimal(1), "1 l")]
    bars = Bars("Two weeks", [Bar("Now", "3 l used", parts)], "water")
    view = screen_json(ScreenView("h", "", [past, plain, bars]), GardenScreen().questions())
    assert about_page("Water", view).data["lines"] == [
        "Water: May, In, 3 l; Out, 1 l; Kept, 2 l",
        "Rain: May, 3 l",
        "Two weeks: Now, 3 l used (Beds, 2 l; Pots, 1 l)",
    ]


def test_the_chat_is_told_what_a_drawing_shows() -> None:
    inside = [Row("Roses", Decimal(2), "2 l"), Row("Peas", Decimal(1), "1 l")]
    branches = [Branch("Beds", Decimal(3), "3 l", inside), Branch("Pots", Decimal(1), "1 l")]
    flow = Flow("Where it went", "In all", Decimal(4), "4 l", branches, "water")
    view = screen_json(ScreenView("h", "", [flow]), GardenScreen().questions())
    assert about_page("Water", view).data["lines"] == [
        "Where it went: In all, 4 l",
        "Where it went: Beds, 3 l (Roses, 2 l; Peas, 1 l)",
        "Where it went: Pots, 1 l",
    ]


def test_a_letter_with_a_block_that_its_page_does_not_draw_is_refused() -> None:
    asked = GardenLetter().questions()
    past = Past("Water", [Step("May", "May", Decimal(3), "3 L", "3")], "", "water")
    (block,) = screen_json(ScreenView("h", "", [past]), asked, letter=True)["blocks"]
    assert block["type"] == "past"
    figure = ScreenView("h", "", [Figure("Water", "3 L", "water")])
    assert screen_json(figure, asked)["blocks"]  # any other screen draws it
    with pytest.raises(SurfaceError, match="can't draw: Figure"):
        screen_json(figure, asked, letter=True)
    # The page has a way to draw each that is let through, and no other.
    part = (WEB / "Letter.tsx").read_text().split("function Part(")[1].split("\nfunction ")[0]
    drawn = set(re.findall(r'block\.type [!=]== "(\w+)"', part))
    assert drawn == {BLOCK_NAMES[kind] for kind in ON_LETTER}


def test_a_pack_with_nothing_to_do_with_money_can_write_a_letter() -> None:
    letter = GardenLetter()
    shown = json.loads(json.dumps(screen_json(letter.draw(ANSWERS), letter.questions())))
    (block,) = shown["blocks"]
    assert (block["type"], block["start"], block["title"]) == ("paragraph", "Good morning.", True)
    water, bed = [piece for piece in block["said"] if isinstance(piece, dict)]
    assert water == {
        "text": "3.5 L",
        "question": "water",
        "pick": None,
        "rows": True,
        "opens": None,
    }
    assert (bed["pick"], bed["rows"]) == ("north", False)
    assert block["said"][0] == "This week had "


def test_a_number_in_a_sentence_must_name_a_question_that_was_asked() -> None:
    asked = GardenScreen().questions()

    def told(paragraph: Paragraph) -> None:
        screen_json(ScreenView("h", "", [paragraph]), asked)

    told(Paragraph(["It had ", Fact("9 L", "water"), "."], start="Water."))
    with pytest.raises(SurfaceError, match="did not ask"):
        told(Paragraph([Fact("9 L", "made_up")]))
    with pytest.raises(SurfaceError, match="names no question"):
        told(Paragraph(["It had 9 L."]))
    with pytest.raises(SurfaceError, match="names no question"):
        told(Paragraph([Fact("9 L", "water")], start="2 beds are dry."))


def test_a_number_in_the_headline_has_a_question_too() -> None:
    fact = Fact("$9", "q", "all")
    with pytest.raises(SurfaceError, match="did not ask"):
        screen_json(ScreenView("", "", (), title=Paragraph(["It is ", fact])), [])
    with pytest.raises(SurfaceError, match="names no question"):
        screen_json(ScreenView("", "", (), title=Paragraph(["It is 9"])), [])
    way = Way("Water it", "water", {})
    for lost in (Paragraph(["Hello"], ways=[way]), Paragraph(["Hello"], start="Oh.")):
        with pytest.raises(SurfaceError, match="a headline has no"):  # the page draws neither
            screen_json(ScreenView("", "", (), title=lost), [])
    assert screen_json(ScreenView("", "", ()), [])["title"] is None


def test_a_letter_comes_with_every_screen_the_pack_has() -> None:
    letter, garden = GardenLetter(), GardenScreen()
    assert PackSurface(screens=(garden,), letter=letter).every_screen() == (letter, garden)
    assert PackSurface(screens=(garden,)).every_screen() == (garden,)
    assert PackSurface(screens=(garden,), to_do=letter).every_screen() == (letter, garden)
    with pytest.raises(ValueError, match="same name"):
        PackSurface(screens=(garden,), letter=garden)


def test_a_screen_can_say_which_place_it_belongs_in() -> None:
    garden = GardenScreen()
    way = Tab("back", garden.name, "Beds")
    assert PackSurface(screens=(garden,)).tabs == ()  # none is fine: it is a place of its own
    split = (replace(way, parts=("a", "b")), replace(way, place="plan", parts=("c",)))
    for tabs in ((way,), split):
        assert PackSurface(screens=(garden,), tabs=tabs).tabs == tabs
    with pytest.raises(ValueError, match="no such screen"):
        PackSurface(screens=(garden,), tabs=(replace(way, screen="pond"),))
    with pytest.raises(ValueError, match="has no place"):
        PackSurface(screens=(garden, GardenLetter()), tabs=(way,))
    for twice in ((way, replace(way, place="plan")), (*split, replace(way, parts=("b",)))):
        with pytest.raises(ValueError, match="same thing"):
            PackSurface(screens=(garden,), tabs=twice)


def test_the_harness_has_no_words_of_its_own_for_what_the_data_is() -> None:
    assert set(asdict(PackSurface())["wording"].values()) == {
        "What would you like to know?",
        "Ask a question",
        "A rule does the same thing each time.",
        (),
        "item",
        "detail",
        "Its own guess.",
        "group",
        "choice",
        "choice or rule",
    }


def test_filters_must_be_able_to_send_back_what_they_show() -> None:
    with pytest.raises(ValueError, match="full stop"):
        Filters([Word("Bed", [Option("a.b", "North")], "a.b")])
    with pytest.raises(ValueError, match="not in its list"):
        Filters([Word("Bed", [Option("a", "North")], "b")])
