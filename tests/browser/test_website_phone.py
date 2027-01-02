"""The website's first page on a phone: the fort leaves with the opening, and comes back for the
questions about its walls. See docs/website.md."""

import threading
from collections.abc import Iterator
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, expect
from served import PATIENCE

SITE = Path(__file__).resolve().parents[2] / "site"
HEIGHT = 664


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def phone(browser: Browser) -> Iterator[Page]:
    server = HTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(SITE)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    context = browser.new_context(
        viewport={"width": 390, "height": HEIGHT}, has_touch=True, reduced_motion="reduce"
    )
    context.set_default_timeout(PATIENCE * 1000)
    page = context.new_page()
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    yield page
    context.close()
    server.shutdown()
    server.server_close()


def test_the_fort_scrolls_away_and_comes_back_for_its_questions(phone: Page) -> None:
    fort = phone.locator("#pin")
    expect(fort).to_be_in_viewport()

    phone.get_by_role("heading", name="The best questions").evaluate("e => e.scrollIntoView()")
    expect(fort).not_to_be_in_viewport()

    question = phone.get_by_role("button", name="The AI tries to delete your records")
    question.evaluate("e => e.scrollIntoView({block: 'center'})")
    expect(fort).to_be_in_viewport(ratio=1)
    question.tap()
    expect(phone.locator("#res")).to_contain_text("The middle wall stops it")
    box = fort.bounding_box()
    assert box and box["height"] < HEIGHT / 3

    phone.get_by_role("heading", name="One place for your private").evaluate(
        "e => e.scrollIntoView()"
    )
    expect(fort).not_to_be_in_viewport()

    phone.evaluate("scrollTo(0, 0)")
    expect(fort).to_be_in_viewport()


def test_the_wall_shows_its_label_as_soon_as_a_question_is_in_view(phone: Page) -> None:
    phone.set_viewport_size({"width": 820, "height": 1180})  # a tablet, held upright
    phone.evaluate("scrollBy(0, document.getElementById('near').getBoundingClientRect().top - 650)")
    question = phone.get_by_role("button", name="The AI tries to delete your records")
    expect(question).to_be_in_viewport(ratio=1)
    question.tap()
    label = phone.locator(".tag", has_text="Can only read")
    expect(label).to_have_class("tag on")
    expect(label).to_have_css("opacity", "1")
