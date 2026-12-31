"""What a model may say in its own words beside a person's records. See docs/adr/0156."""

import pytest

from redoubt.general import LONGEST_POINT, MOST_POINTS, general_knowledge


@pytest.mark.parametrize(
    "said",
    [
        "Clean the gutters every spring and fall.",
        "Smoke alarms last about 10 years.",
        "Paint from before 1978 can hold lead.",
        "Houses of 1900-1950 can have old wiring, e.g. in the attic.",
        "Test it every 30 days, or twice a year.",
        "In the attic, R49 insulation is usual.",
        "You may need two people to lift it.",
        "Look at the roof in March, after the snow.",
    ],
)
def test_general_knowledge_may_say_how_often_and_how_many(said: str) -> None:
    assert general_knowledge([said]).points == (said,)


@pytest.mark.parametrize(
    "said",
    [
        "It costs about $200.",
        "It costs about \uff04200.",
        "A visit is ninety dollars.",
        "Set aside 300 in your budget.",
        "Do it by March 3.",
        "It is due on 2027-04-01.",
        "It was replaced in 2019.",
        "Your roof was replaced in 1998.",
        "You have three late jobs.",
        "There are 12 entries in your log.",
        "It was last serviced nine months ago.",
        "Call 555-123-4567.",
        "Write to help@example.com.",
        "See https://example.com/fix.",
        "See example.com for more.",
        "Book a check at ace-heat.shop today.",
        "See bit.ly/abc for more.",
        "Call 5551234567.",
        "Call 555 1234.",
        "Call (555) 123-4567.",
        "Call +44 20 7946 0958.",
    ],
)
def test_what_only_the_records_can_say_is_left_out(said: str) -> None:
    found = general_knowledge([said, "Change the filter."])
    assert found.points == ("Change the filter.",) and found.left_out == 1
    assert found.missing.startswith("1 point was left out")


def test_a_year_that_the_person_typed_is_theirs() -> None:
    said = "A house from 2004 often has copper pipes."
    assert not general_knowledge([said]).points
    assert general_knowledge([said], "Our house is from 2004. What pipes has it?").points == (said,)


def test_a_number_that_the_person_typed_is_theirs() -> None:
    said = "Your house is 40 years old, so have the wiring checked."
    asked = "Our house is 40 years old, what should we look out for?"
    assert general_knowledge([said], asked).points == (said,)
    assert not general_knowledge([said], "What should we look out for?").points
    assert not general_knowledge(["Your house is 40, and you have 3 late jobs."], asked).points


def test_the_points_are_plain_text_and_not_without_end() -> None:
    found = general_knowledge(["- **Clean** it\nwell\x1b[31m", "2. Dry it", "", "Dry it"])
    assert found.points == ("Clean it well", "Dry it") and not found.left_out
    assert not found.missing
    many = [f"Point {letter}" for letter in "abcdefghijklmnopqrst"]
    long = general_knowledge(["x" * (LONGEST_POINT + 1), *many])
    assert len(long.points) == MOST_POINTS and long.left_out == 1 + 20 - MOST_POINTS
