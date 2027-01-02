"""The demo on the website: the app's own page, with no server behind it. See docs/website.md."""

import re
import shutil
import sys
import threading
from collections.abc import Iterator
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import Browser, FrameLocator, Page, expect
from served import PATIENCE

from redoubt.db.settings import DbSettings

sys.path.append(str(Path(__file__).resolve().parents[2] / "scripts"))
import website_demo  # pyright: ignore[reportMissingImports]

AT = "/redoubt-harness/demo/"


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture(scope="session")
def website(base_settings: DbSettings, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """The demo as the website has it, with one late job in place of three. Each job doubles the
    time that the recording takes."""
    site = tmp_path_factory.mktemp("site")
    demo = site / AT.strip("/")
    website_demo.build(AT, demo, late=1)
    for shared in ("logo", "fonts"):  # the frame around the app has these from the website
        shutil.copytree(website_demo.ROOT / "site" / shared, demo.parent / shared)
    server = HTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}{AT}"
    server.shutdown()
    server.server_close()


@pytest.fixture
def demo(browser: Browser, website: str) -> Iterator[Page]:
    """The demo in a browser. The test fails if anything breaks, or asks for what isn't there."""
    context = browser.new_context(
        viewport={"width": 1440, "height": 900}, locale="en-CA", timezone_id="America/Halifax"
    )
    context.set_default_timeout(PATIENCE * 1000)
    page = context.new_page()
    broken: list[str] = []
    page.on("pageerror", lambda error: broken.append(f"error in the page: {error}"))
    page.on("console", lambda said: broken.append(said.text) if said.type == "error" else None)
    home = website.removesuffix("demo/")
    page.on("request", lambda sent: None if sent.url.startswith(home) else broken.append(sent.url))
    page.goto(website)
    yield page
    context.close()
    assert broken == []


def app_of(page: Page) -> FrameLocator:
    app = page.frame_locator("iframe")
    expect(app.get_by_role("heading", name="3 jobs are late")).to_be_visible()
    return app


def go(app: FrameLocator, place: str) -> None:
    app.get_by_role("banner").get_by_role("link", name=place).click()


def press(page: Page, app: FrameLocator, name: str | re.Pattern[str]) -> None:
    """The page takes a press in the first half second of a button for a slip."""
    button = app.get_by_role("button", name=name).first
    expect(button).to_be_visible()
    page.wait_for_timeout(700)
    button.click()


def test_every_place_opens_and_asks_nobody(demo: Page) -> None:
    app = app_of(demo)
    sent: list[str] = []
    demo.on("request", lambda request: sent.append(request.url))
    menu = app.get_by_role("banner").get_by_role("link")
    for place in range(menu.count()):
        menu.nth(place).click()
        expect(menu.nth(place)).to_have_attribute("aria-current", "page")
        main = app.get_by_role("main")
        expect(main.locator("[aria-busy=true], .loading")).to_have_count(0)
        expect(main.locator(".failed, .note.bad")).to_have_count(0)
    assert menu.count() == 6
    assert sent == []


def test_a_change_from_the_chat(demo: Page) -> None:
    """Nothing is saved before a yes. Then every page has it, and Undo takes it back."""
    app = app_of(demo)
    press(demo, app, re.compile("^The kitchen tap drips"))
    expect(app.get_by_role("heading", name="Save this?")).to_be_visible()
    expect(app.get_by_role("heading", name="5 repairs are open")).to_be_visible()
    press(demo, app, re.compile("^Save it"))
    expect(app.get_by_role("heading", name="6 repairs are open")).to_be_visible()
    go(app, "Work list")
    expect(app.get_by_role("button", name="Kitchen tap: drips", exact=True)).to_be_visible()
    press(demo, app, re.compile("^Undo"))
    go(app, "Overview")
    expect(app.get_by_role("heading", name="5 repairs are open")).to_be_visible()


def test_each_question_of_the_chat_has_an_answer(demo: Page) -> None:
    app = app_of(demo)
    chat = app.locator("#chat")
    for question in website_demo.CHAT[1:]:
        press(demo, app, question)
        expect(chat.locator("li").filter(has_text=question).locator(".replied")).to_be_visible()
    expect(chat.get_by_role("textbox")).to_have_count(0)


def test_each_question_of_ask_has_an_answer(demo: Page) -> None:
    app = app_of(demo)
    go(app, "Ask")
    offered = app.locator(".question-page").get_by_role("button")
    expect(offered.first).to_be_visible()
    asked = offered.all_inner_texts()
    assert len(asked) >= 6
    for question in asked:
        go(app, "Ask")
        press(demo, app, question)
        expect(offered.first).to_be_hidden()
        expect(app.get_by_role("main").get_by_role("heading").first).to_be_visible()
        expect(app.get_by_role("button", name="Stop")).to_have_count(0)
        expect(app.get_by_role("main").locator(".failed, .note.bad")).to_have_count(0)


def test_find_out_proposes_a_reminder(demo: Page) -> None:
    app = app_of(demo)
    press(demo, app, "Find out")
    expect(
        app.get_by_role("main").get_by_text("It is saved only if you approve it.")
    ).to_be_visible()
    go(app, "Review")
    expect(app.get_by_role("heading", name="4 things need you.")).to_be_visible()
    press(demo, app, re.compile("^Reject"))
    expect(app.get_by_role("heading", name="3 things need you.")).to_be_visible()


def test_late_work_is_done(demo: Page) -> None:
    app = app_of(demo)
    go(app, "Review")
    press(demo, app, "I did this today")
    expect(app.get_by_role("heading", name="4 things need you.")).to_be_visible()
    press(demo, app, re.compile("^Approve"))
    expect(app.get_by_role("heading", name="2 things need you.")).to_be_visible()
    go(app, "Overview")
    expect(app.get_by_role("heading", name="2 jobs are late")).to_be_visible()


def test_each_decision_opens_its_own_steps(demo: Page) -> None:
    """A change that is rejected, asked for again, saved and undone is three decisions in the
    record, and each keeps the steps of what was decided then."""
    app = app_of(demo)
    tap = re.compile("^The kitchen tap drips")
    for answer in ("Don.t save it", "Save it"):
        press(demo, app, tap)
        press(demo, app, re.compile(f"^{answer}"))
        if answer != "Save it":
            press(demo, app, "New chat")
    press(demo, app, re.compile("^Undo"))
    said = ("taken_back approved, written", "repair approved, written", "repair rejected, nothing")
    for entry, words in enumerate(said):  # the newest first
        go(app, "Overview")
        press(demo, app, "See the proof")
        app.get_by_text("No reminder changes without approval").first.click()
        app.get_by_role("button", name="Show the steps").nth(entry).click()
        kind, decision = words.split(" ", 1)
        expect(app.get_by_role("main")).to_contain_text(re.compile(f"{kind}.*{decision}", re.S))


def test_stop_stops_it(demo: Page) -> None:
    """And what it would have proposed doesn't come."""
    app = app_of(demo)
    press(demo, app, re.compile("^The kitchen tap drips"))
    press(demo, app, "Stop")
    expect(app.get_by_text("You stopped it.", exact=True)).to_be_visible()
    go(app, "Overview")
    press(demo, app, "Find out")
    press(demo, app, "Stop")
    expect(app.get_by_text("You stopped it, so there is no answer.").first).to_be_visible()
    demo.wait_for_timeout(8000)  # longer than either would have taken
    go(app, "Review")
    expect(app.get_by_role("heading", name="3 things need you.")).to_be_visible()


def test_it_does_not_say_where_it_was_made(website: str) -> None:
    said = httpx.get(f"{website}app/recorded.js", trust_env=False).text
    assert "~/redoubt-harness" in said
    assert str(Path.home()) not in said
    assert str(website_demo.ROOT) not in said


def test_what_the_demo_leaves_out_says_so(demo: Page) -> None:
    app = app_of(demo)
    go(app, "Work list")
    press(demo, app, "Immediate")
    expect(app.get_by_text("in the demo, so nothing was changed.").first).to_be_visible()
    demo.get_by_role("button", name="Start again").click()
    app_of(demo)
