"""What a person does on any page, in words the tests can use."""

import re

from playwright.sync_api import Locator, Page, expect


def enter(page: Page, app: str, place: str = "") -> None:
    """Open an app from the bar, and a place in it. The chat makes room for the page."""
    link = page.get_by_role("navigation", name="Chat and apps").get_by_role("link", name=app).last
    link.click()
    expect(link).to_have_attribute("aria-current", "true")  # the button is the last app's before
    panel = page.get_by_role("button", name="Chat panel")
    expect(panel).to_be_enabled()  # it takes no press while the app changes
    if panel.get_attribute("aria-expanded") == "true":
        panel.click()
    expect(panel).to_have_attribute("aria-expanded", "false")
    if place:
        go(page, place)


def go(page: Page, place: str) -> None:
    page.get_by_role("banner").get_by_role("link", name=place).click()


def choose(page: Page, question: str | re.Pattern[str], answer: str) -> None:
    page.get_by_role("combobox", name=question).click()
    page.get_by_role("option", name=answer, exact=True).click()


def press(button: Locator) -> None:
    """For a button that has just appeared: the page takes a press in its first half second for a
    slip, and does nothing."""
    expect(button).to_be_visible()
    button.page.clock.fast_forward(1000)
    button.click()


def said(page: Page, words: str) -> None:
    """Wait for a message. The page shows these only once the server has answered."""
    expect(page.get_by_role("status").filter(has_text=words).last).to_be_visible()


def undo(page: Page) -> None:
    press(page.get_by_role("button", name=re.compile("^Undo")).last)
    said(page, "Undone.")


def loaded(page: Page) -> None:
    """The page has all it asked for, and nothing on it failed."""
    main = page.get_by_role("main")
    expect(main.get_by_role("heading").first).to_be_visible()
    expect(main.locator("[aria-busy=true], .loading")).to_have_count(0)
    expect(main.locator(".failed, .note.bad")).to_have_count(0)
