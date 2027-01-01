"""The real page in a real browser, on a server and a database of its own for each test.

What keeps these tests steady, as in the finance app's daily test:
- Nothing waits a fixed time. A step waits for what a person would wait for.
- Nothing is tried again when it fails.
- Today, the time zone, the language and the window are always the same, and no model runs.
"""

import os
from collections.abc import Iterator
from datetime import datetime, time
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from counting import Counter
from databases import build_database, template_database
from garden.pack import DB as GARDEN
from garden.surface import save_rows, suggest_crops
from home_maintenance.demo import HOUSE, load_house
from home_maintenance.pack import DB as HOME
from home_world import TODAY
from model import Model, serving
from playwright.sync_api import (
    Browser,
    ConsoleMessage,
    Error,
    Page,
    Response,
    expect,
    sync_playwright,
)
from served import PATIENCE, Redoubt, Visit, running

from redoubt.db.bootstrap import APP_ROLE
from redoubt.db.packs import PackDb
from redoubt.db.settings import DbSettings

HARVESTS = [
    ("North", 1200, "runner beans"),
    ("North", 400, "runner beans"),
    ("South", 300, "mystery squash"),
    ("South", 250, "mystery squash"),
    ("South", 90, "small leeks"),
    ("South", 800, "pumpkin"),
]
FAILED = pytest.StashKey[bool]()

expect.set_options(timeout=PATIENCE * 1000)


def _form(url: str) -> str:
    """Of /api/apps/garden/forms/crop, or the same with one app, `crop`."""
    return urlsplit(url).path.partition("/forms/")[2]


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item: pytest.Item) -> Iterator[None]:
    report: pytest.TestReport = yield  # type: ignore[assignment]
    if report.failed:
        item.stash[FAILED] = True
    return report  # type: ignore[return-value]


@pytest.fixture(scope="session")
def packs() -> list[PackDb]:
    return [GARDEN, HOME]


@pytest.fixture(scope="session")
def template(base_settings: DbSettings, packs: list[PackDb]) -> Iterator[str]:
    with template_database(base_settings, packs) as name:
        yield name


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    """Set REDOUBT_REQUIRE_BROWSER=1 to turn the skip into a failure."""
    with sync_playwright() as playwright:
        try:
            chromium = playwright.chromium.launch()
        except Error as error:
            get = "uv run playwright install --only-shell chromium"
            message = f"these tests need a browser. Run: {get} ({error})"
            if os.environ.get("REDOUBT_REQUIRE_BROWSER"):
                pytest.fail(message)
            pytest.skip(message)
        yield chromium
        chromium.close()


@pytest.fixture
def model() -> Model:
    """For a test that wants a model: with this, `both`, `empty` and `planted` have one."""
    return Model()


@pytest.fixture
def model_port(request: pytest.FixtureRequest) -> Iterator[int | None]:
    if "model" not in request.fixturenames:
        yield None
        return
    with serving(request.getfixturevalue("model")) as port:
        yield port


@pytest.fixture
def both(built_settings: DbSettings, tmp_path: Path, model_port: int | None) -> Iterator[Redoubt]:
    """Redoubt Home with its house, and the made-up garden app beside it."""
    with built_settings.connect(APP_ROLE, autocommit=True) as conn:
        load_house(conn, TODAY, HOUSE)
    with running(
        built_settings, tmp_path, "home_maintenance,garden", model_port=model_port
    ) as redoubt:
        yield redoubt


@pytest.fixture(scope="session")
def garden_template(base_settings: DbSettings) -> Iterator[str]:
    with template_database(base_settings, [GARDEN]) as name:
        yield name


@pytest.fixture
def empty(
    fresh_settings: DbSettings, garden_template: str, tmp_path: Path, model_port: int | None
) -> Iterator[Redoubt]:
    """The garden app alone, before its first file, with nobody in it yet."""
    build_database(fresh_settings, garden_template, [GARDEN])
    with running(fresh_settings, tmp_path, "garden", model_port=model_port) as redoubt:
        yield redoubt


@pytest.fixture
def planted(
    fresh_settings: DbSettings, garden_template: str, tmp_path: Path, model_port: int | None
) -> Iterator[Redoubt]:
    """The garden app alone, with six harvests to sort into two crops."""
    build_database(fresh_settings, garden_template, [GARDEN])
    with fresh_settings.connect(APP_ROLE, autocommit=True) as conn:
        save_rows(conn, None, b"made up", "raised", HARVESTS)
        conn.execute("insert into crop (name) values ('Beans'), ('Leeks')")
        suggest_crops(conn)
    with running(fresh_settings, tmp_path, "garden", model_port=model_port) as redoubt:
        yield redoubt


@pytest.fixture
def refusals() -> set[str]:
    """The forms that the server is meant to refuse in this test, by name."""
    return set()


@pytest.fixture
def visit(
    browser: Browser, request: pytest.FixtureRequest, tmp_path: Path, refusals: set[str]
) -> Iterator[Visit]:
    """Opens the link in a browser of its own. The test fails if anything breaks behind the page.

    With REDOUBT_BROWSER_RESULTS set to a folder, a failed test leaves its picture, its recording
    (`uv run playwright show-trace FILE`) and what the server said there.
    """
    results = os.environ.get("REDOUBT_BROWSER_RESULTS")
    context = browser.new_context(
        viewport={"width": 1440, "height": 900},
        locale="en-CA",
        timezone_id="America/Halifax",
        color_scheme="light",
        reduced_motion="reduce",
    )
    context.set_default_timeout(PATIENCE * 1000)
    context.clock.install(time=datetime.combine(TODAY, time(12)))
    if results:
        context.tracing.start(screenshots=True, snapshots=True)
    page = context.new_page()
    counter = Counter(page)
    broken: list[str] = []

    def answered(response: Response) -> None:
        meant = response.status == 400 and _form(response.url) in refusals
        if response.status >= 400 and not meant:
            broken.append(f"{response.status} for {response.request.method} {response.url}")

    def logged(said: ConsoleMessage) -> None:
        meant = "status of 400" in said.text and _form(said.location["url"]) in refusals
        if said.type == "error" and not meant:
            broken.append(f"console: {said.text}")

    page.on("pageerror", lambda error: broken.append(f"error in the page: {error}"))
    page.on("console", logged)
    page.on("response", answered)
    load_again = page.reload

    def reload() -> None:
        counter.write()
        load_again()

    page.reload = reload  # type: ignore[method-assign, assignment]

    def opened(redoubt: Redoubt) -> Page:
        page.goto(redoubt.link)
        return page

    yield opened
    counter.write()
    failed = request.node.stash.get(FAILED, False) or bool(broken)
    if results and failed:
        folder = Path(results) / request.node.name
        folder.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=folder / "page.png", full_page=True)
        context.tracing.stop(path=folder / "recording.zip")
        (folder / "server.log").write_text((tmp_path / "server.log").read_text())
    context.close()
    assert broken == []
