"""What the page shows while a model works, and what becomes of what it said."""

import re
from pathlib import Path

from model import Model
from playwright.sync_api import expect
from served import Redoubt, Visit
from steps import choose, enter, press, said


def test_the_first_list(empty: Redoubt, model: Model, visit: Visit, tmp_path: Path) -> None:
    """The model suggests the first list. The person changes it, and only then is it saved."""
    file = tmp_path / "june.csv"
    file.write_text("North,1200,runner beans\n")
    page = visit(empty)
    page.locator("input[type=file]").set_input_files(file)
    page.get_by_role("button", name="Next").click()
    choose(page, "Kind of bed", "ground")
    with model.thinking():
        press(page.get_by_role("button", name="Add what is new"))
        expect(page.get_by_role("progressbar", name="Read the notes")).to_be_visible()
        model.says("Beans\nRunner beans\nSquash")
    name = page.get_by_role("textbox", name=re.compile("^Name for"))
    expect(name).to_have_count(3)
    page.get_by_role("button", name="Drop Squash").click()
    page.get_by_role("button", name="Bring back Squash").click()
    page.get_by_role("button", name="Drop Squash").click()
    page.get_by_role("textbox", name="Name for Runner beans").fill("beans ")
    expect(page.get_by_text("Rename one, or join them.")).to_be_visible()
    choose(page, "Join Runner beans with", "Beans")
    press(page.get_by_role("button", name="Save 1"))
    expect(page.get_by_role("heading", name="Saved")).to_be_visible()
    assert empty.stored("select name from pack_garden.crop") == [("Beans",)]
    page.get_by_role("button", name="Go to the overview").click()


def test_guesses_wait_for_an_answer(planted: Redoubt, model: Model, visit: Visit) -> None:
    """The model guesses. Each guess is a question, and none is stored by itself."""
    filed = "select count(*) from pack_garden.harvest where crop_id is not null"
    page = visit(planted)
    enter(page, "Allotment", "Review")
    with model.thinking():
        page.get_by_role("button", name="Look for suggestions").click()
        expect(page.get_by_role("progressbar", name="Read the notes")).to_be_visible()
        model.says("1: Leeks\n2: Leeks")
    expect(page.get_by_role("heading", name=re.compile("^Is .* Leeks"))).to_be_visible()
    expect(page.get_by_text("The model on this computer guessed this.")).to_be_visible()
    assert planted.stored(filed) == [(0,)]
    press(page.get_by_role("button", name="Yes, Leeks"))
    said(page, "in Leeks.")
    assert planted.stored(filed)[0][0] > 0


def test_stopping_the_agent(planted: Redoubt, model: Model, visit: Visit) -> None:
    """The agent is seen at work and can be stopped. Started again, it says what it found."""
    page = visit(planted)
    enter(page, "Allotment", "Ask")
    field = page.get_by_role("main").get_by_role("textbox")
    field.fill("Why did the north bed give so much?")
    with model.thinking():
        field.press("Enter")
        expect(page.get_by_role("progressbar", name="Find the answer")).to_be_visible()
        page.get_by_role("main").get_by_role("button", name="Stop").click()
        expect(page.get_by_text("Stopping after what it is doing now.")).to_be_visible()
    expect(page.get_by_text("You stopped it, so there is no answer.")).to_be_visible()
    model.says("It had the most sun.")
    page.get_by_role("button", name="Start again").click()
    expect(page.get_by_text("It had the most sun.").first).to_be_visible()
    model.says("It rained in June.")
    more = page.get_by_role("textbox", name="Your question")
    with model.thinking():
        more.fill("Was it the rain?")
        more.press("Enter")
        expect(page.get_by_role("progressbar", name="Read your question")).to_be_visible()
    expect(page.get_by_text("It rained in June.")).to_be_visible()
