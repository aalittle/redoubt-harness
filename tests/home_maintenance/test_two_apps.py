"""Two apps with screens in one Redoubt, through `redoubt web` itself: the sample app and the
garden that the harness's tests use (#112, ADR 0171)."""

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from importlib.metadata import EntryPoint
from pathlib import Path
from threading import Event
from typing import Any
from uuid import UUID, uuid4

import pytest
from databases import template_database
from fastapi.testclient import TestClient
from garden.pack import DB as GARDEN
from garden.pack import build_pack as build_garden
from home_maintenance.pack import DB as HOUSE
from home_world import Home
from web_world import Browser, World

from redoubt.api.app import create_app
from redoubt.api.background import Looked
from redoubt.api.guard import Guard
from redoubt.api.routes.looks import begin
from redoubt.chat import Turn
from redoubt.chats import Talk
from redoubt.cli import main
from redoubt.db.bootstrap import APP_ROLE
from redoubt.db.packs import ENTRY_POINT_GROUP, PackDb
from redoubt.db.settings import DbSettings

IN_HOUSE, IN_GARDEN = "/api/apps/home_maintenance", "/api/apps/garden"
QUESTION = "What is late?"


@pytest.fixture(scope="module")
def packs() -> list[PackDb]:
    return [GARDEN, HOUSE]


@pytest.fixture(scope="module")
def template(base_settings: DbSettings, packs: list[PackDb]) -> Iterator[str]:
    with template_database(base_settings, packs) as name:
        yield name


@pytest.fixture(autouse=True)
def installed_app(monkeypatch: pytest.MonkeyPatch) -> None:
    parts = {
        ENTRY_POINT_GROUP: [
            EntryPoint("home_maintenance", "home_maintenance.pack:DB", ENTRY_POINT_GROUP),
            EntryPoint("garden", "garden.pack:DB", ENTRY_POINT_GROUP),
        ]
    }
    for user in ("redoubt.cli", "redoubt.db.packs"):
        monkeypatch.setattr(f"{user}.entry_points", lambda *, group: parts.get(group, []))


@pytest.fixture
def server(home: Home, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Guard:
    """What `redoubt web` would serve."""
    home.load()
    made: list[Any] = []

    def serve(app: Any, _: Any) -> bool:
        made.append(app)
        return True

    page = tmp_path / "page"
    page.mkdir()
    (page / "index.html").write_text('<!DOCTYPE html><html lang="en"><p>hi</p></html>')
    monkeypatch.setenv("REDOUBT_DATABASE", home.settings.database)
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(home.root))
    monkeypatch.setattr("redoubt.api.command._serve", serve)
    monkeypatch.setattr("redoubt.api.command._erase_every_hour", lambda *_: None)
    monkeypatch.setattr("redoubt.api.command.STATIC", page)
    monkeypatch.setattr("redoubt.api.command.load_or_create_key", lambda: b"k" * 32)
    assert main(["web"]) == 0
    return made[0]


@pytest.fixture
def owner(server: Guard) -> Browser:
    return Browser(server)


def called(browser: Browser, at: str) -> str:
    return browser.http.get(f"{at}/pack").json()["called"]


def asked(browser: Browser) -> str:
    reply = browser.post(f"{IN_HOUSE}/ask", {"question": QUESTION, "corrections": {}})
    assert reply.status_code == 200, reply.text
    return reply.json()["run_id"]


def test_each_address_gives_its_own_app(owner: Browser) -> None:
    listed = owner.http.get("/api/apps").json()
    assert [one["name"] for one in listed["apps"]] == ["garden", "home_maintenance"]
    assert listed["here"] == "garden"
    assert owner.http.get(f"{IN_HOUSE}/apps").json()["here"] == "home_maintenance"
    names = {one["name"]: one["called"] for one in listed["apps"]}
    assert called(owner, IN_HOUSE) == names["home_maintenance"] != names["garden"]
    # An address without a name is about the first one.
    assert called(owner, IN_GARDEN) == called(owner, "/api") == names["garden"]

    assert owner.http.get(f"{IN_HOUSE}/screens/work").status_code == 200
    assert owner.http.get(f"{IN_GARDEN}/screens/work").status_code == 404
    assert owner.http.get(f"{IN_GARDEN}/screens/garden").status_code == 200
    assert owner.http.get(f"{IN_HOUSE}/screens/garden").status_code == 404


def test_the_page_of_each_app_has_its_colors(owner: Browser) -> None:
    themes = {one["name"]: one["theme"] for one in owner.http.get("/api/apps").json()["apps"]}
    assert len(set(themes.values())) == 2
    for name, theme in themes.items():
        for path in (f"/apps/{name}/", f"/apps/{name}"):
            page = owner.http.get(path)
            assert page.status_code == 200 and f'data-theme="{theme}"' in page.text
            assert "script-src 'self'" in page.headers["content-security-policy"]
    assert f'data-theme="{themes["garden"]}"' in owner.http.get("/").text
    assert owner.http.get("/apps/boat/").status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "/api/apps/boat/pack",
        "/api/apps//pack",
        "/api/apps/garden",
        "/api/apps/garden/",
        "/api/apps/garden/apps/home_maintenance/pack",
        "/apps/garden/api/pack",
        "/apps/garden/api/proposals",
    ],
)
def test_no_other_address_reaches_an_app(owner: Browser, path: str) -> None:
    assert owner.http.get(path).status_code == 404


def test_the_guard_stands_before_every_app(server: Guard, owner: Browser) -> None:
    other_site = {**owner.headers(), "sec-fetch-site": "cross-site"}
    assert owner.http.get(f"{IN_HOUSE}/pack", headers=other_site).status_code == 403
    no_token = {**owner.headers(), "x-csrf-token": ""}
    asks = {"question": QUESTION, "corrections": {}}
    assert owner.http.post(f"{IN_HOUSE}/ask", json=asks, headers=no_token).status_code == 403
    stranger = TestClient(server, base_url=str(owner.http.base_url))
    for path in ("/api/apps", f"{IN_HOUSE}/pack", "/apps/home_maintenance/"):
        assert stranger.get(path).status_code == 403


def test_a_question_belongs_to_the_app_that_was_asked(owner: Browser) -> None:
    run = asked(owner)

    def listed(at: str) -> list[str]:
        return [one["id"] for one in owner.http.get(f"{at}/runs").json()["runs"]]

    assert run in listed(IN_HOUSE) and run not in listed(IN_GARDEN)
    # Its steps can be read in both, but only its own app answers it again.
    assert owner.http.get(f"{IN_HOUSE}/runs/{run}").json()["run"]["again"] is True
    there = owner.http.get(f"{IN_GARDEN}/runs/{run}").json()
    assert there["sections"] and there["run"]["again"] is False
    assert there["run"]["app"] == "home_maintenance"
    assert owner.post(f"{IN_HOUSE}/runs/{run}/answer").status_code == 200
    for path, body in (
        (f"{IN_GARDEN}/runs/{run}/answer", {}),
        (f"{IN_GARDEN}/ask", {"question": QUESTION, "corrections": {}, "corrects": run}),
    ):
        refused = owner.post(path, body)
        assert refused.status_code == 409 and "another app" in refused.json()["error"]


def test_a_change_waits_in_both_and_is_approved_in_either(home: Home, owner: Browser) -> None:
    forms = owner.http.get(f"{IN_GARDEN}/pack").json()["forms"]
    crop = next(form for form in forms if form["name"] == "crop")
    values = {field["name"]: field["default"] or "Kale" for field in crop["fields"]}
    assert owner.post(f"{IN_HOUSE}/forms/crop", {"values": values}).status_code == 404
    made = owner.post(f"{IN_GARDEN}/forms/crop", {"values": values})
    assert made.status_code == 200, made.text
    proposal = made.json()["proposal"]
    for at in (IN_HOUSE, IN_GARDEN):
        waiting = owner.http.get(f"{at}/proposals").json()["proposals"]
        assert [one["id"] for one in waiting] == [proposal]
    was = home.log()
    assert owner.post(f"{IN_HOUSE}/proposals/{proposal}/approve").status_code == 200
    assert home.conn.execute("select name from crop").fetchall() == [("Kale",)]
    assert home.log() == was


def test_looking_at_one_app_is_not_a_visit_to_the_other(home: Home, owner: Browser) -> None:
    assert owner.post(f"{IN_HOUSE}/visit").json() == {"since": None, "items": []}
    assert home.conn.execute("select count(*) from visit").fetchone() == (0,)
    owner.post(f"{IN_GARDEN}/visit")
    assert home.conn.execute("select count(*) from visit").fetchone() == (1,)


def test_a_member_has_one_list_of_notes(owner: Browser) -> None:
    types = [owner.http.get(f"{at}/memory").json()["types"] for at in (IN_HOUSE, IN_GARDEN)]
    assert types[0] == types[1] != []


def test_a_look_is_of_one_app_and_there_is_one_model(world_of_two: tuple[Any, Any]) -> None:
    """The same words can be picked in two apps, and only one thing is looked into at a time."""
    house, garden = world_of_two
    assert house.looking is garden.looking and house.log is garden.log
    member = uuid4()
    begin(house, member, "north", Looked(datetime.now(UTC)))
    begin(garden, member, "north", Looked(datetime.now(UTC)))
    assert len(house.looks) == 2 and list(garden.looks)[-1] == ("garden", member, "north")


def test_nothing_in_one_app_stops_the_chat_in_the_other(home: Home, tmp_path: Path) -> None:
    home.load()
    services = World(home.settings, home.conn, tmp_path, build_garden).services
    guard = create_app(replace(services, app="house"), services)
    inner: Any = guard.app
    house, garden = inner.state.servers
    owner = Browser(guard)
    (member,) = [UUID(one["id"]) for one in owner.http.get("/api/session").json()["members"]]
    go_on = Event()
    turn = Turn("Which bed is best?")

    def begin_chat() -> None:
        house.chats[member] = Talk(turns=[turn])
        house.looking.chatting = ("house", member)

    assert house.looking.start(lambda _: str(go_on.wait(20)), begin_chat)
    # One that ended in the garden, which is the same member's.
    garden.looks["garden", member, "North"] = Looked(datetime.now(UTC))
    assert owner.post("/api/apps/garden/look/stop", {"pick": "North"}).status_code == 403
    garden.chats[member] = Talk(turns=[Turn("How much?")])
    assert owner.post("/api/apps/garden/chat/stop").status_code == 403
    assert owner.post("/api/apps/house/chat/stop").status_code == 200
    go_on.set()


@pytest.fixture
def world_of_two(home: Home, tmp_path: Path) -> tuple[Any, Any]:
    services = World(home.settings, home.conn, tmp_path, build_garden).services
    app: Any = create_app(replace(services, app="house"), services).app
    return tuple(app.state.servers)


def test_the_tables_of_both_are_in_one_database(built_settings: DbSettings) -> None:
    with built_settings.connect(APP_ROLE, autocommit=True) as conn:
        for table in ("pack_garden.bed", "pack_home_maintenance.item"):
            assert conn.execute(f"select count(*) from {table}".encode()).fetchone() == (0,)
