"""The agent that looks into something, here with no model, so that code runs its checks."""

import re

from playwright.sync_api import expect
from served import Redoubt, Visit
from steps import choose, enter, go, press, said


def test_each_step_of_an_answer(both: Redoubt, visit: Visit) -> None:
    page = visit(both)
    enter(page, "Home")
    press(page.get_by_role("button", name="Find out"))
    first = page.get_by_role("heading", name="Water heater: Check and flush the tank, first")
    expect(first).to_be_visible()
    page.get_by_role("main").get_by_text("See the 3 details").click()
    expect(
        page.get_by_role("main").get_by_role("listitem").filter(has_text="Oil the hinges").first
    ).to_be_visible()
    page.get_by_role("button", name="See every step").click()
    page.get_by_role("button", name="Open all steps").click()
    expect(page.get_by_role("button", name="Close all steps")).to_be_visible()
    proposed = page.get_by_role("button", name=re.compile("^Change proposed"))
    expect(proposed).to_have_attribute("aria-expanded", "true")
    page.go_back()
    expect(first).to_be_visible()
    page.get_by_role("button", name="Look again").click()
    # The water heater has its reminder now, so the next one comes first.
    expect(page.get_by_role("heading", name="Gutters: Clear the leaves, first")).to_be_visible()
    page.get_by_role("button", name="Back to Overview").click()
    expect(page.get_by_role("button", name="Find out")).to_be_visible()


def test_asking_on_about_an_answer(planted: Redoubt, visit: Visit) -> None:
    """A question that needs looking into, two more about the answer, and one to compare with."""
    page = visit(planted)
    enter(page, "Allotment", "Ask")
    field = page.get_by_role("main").get_by_role("textbox")
    field.fill("Why did the north bed give so much?")
    field.press("Enter")
    answer = page.get_by_role("main")
    expect(answer.get_by_text("1600 g").first).to_be_visible()
    press(page.get_by_role("button", name="How much was it?"))
    expect(answer.get_by_text("1600 g, after 0 other questions")).to_be_visible()
    more = page.get_by_role("textbox", name="Your question")
    more.fill("Was it the rain?")
    more.press("Enter")
    expect(answer.get_by_text("There is no answer. No rule can read that")).to_be_visible()
    choose(page, "Compare with", "The south bed")
    page.get_by_role("button", name="Compare", exact=True).click()
    expect(page.get_by_role("heading", name="Why did the south bed give so much?")).to_be_visible()
    expect(answer.get_by_text("1440 g").first).to_be_visible()


def test_a_change_is_turned_down(both: Redoubt, visit: Visit) -> None:
    """Rejecting what waits stores nothing. Its steps can be read before that."""
    page = visit(both)
    enter(page, "Home", "Review")
    press(page.get_by_role("button", name="I did this today").first)
    press(page.get_by_role("button", name=re.compile("^Show the steps: Work done")))
    expect(page.get_by_role("button", name=re.compile("^Change proposed"))).to_be_visible()
    go(page, "Review")
    press(page.get_by_role("button", name=re.compile("^Reject: Work done")))
    said(page, "Rejected. Nothing was changed.")
    expect(page.get_by_text("Nothing is waiting.")).to_be_visible()
    assert both.stored(
        "select count(*) from pack_home_maintenance.work where done_on > '2026-10-01'"
    ) == [(0,)]
