"""Two apps with screens in one Redoubt, through `redoubt web` itself: the sample app and the
garden that the harness's tests use (#112, ADR 0171)."""

import json
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from datetime import UTC, datetime
from importlib.metadata import EntryPoint
from pathlib import Path
from threading import Event
from typing import Any
from uuid import UUID, uuid4

import pytest
from databases import template_database
from fakes import FakeProvider, answer, calls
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
from redoubt.db.settings import SUPERUSER, DbSettings
from redoubt.messages import AssistantMessage, UserMessage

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


@pytest.fixture
def scripted(server: Guard, monkeypatch: pytest.MonkeyPatch) -> Callable[..., FakeProvider]:
    """A model that says these things, for both apps."""

    def put(*script: AssistantMessage) -> FakeProvider:
        model = FakeProvider(*script)
        monkeypatch.setattr("redoubt.api.server.Server.to_look", lambda _: model)
        return model

    return put


def sql(tool: str, text: str) -> AssistantMessage:
    return calls((tool, json.dumps({"looking_for": "a test", "sql": text})))


def chat_in_house(tab: Browser, text: str, *others: str) -> dict[str, Any]:
    return chat_in(IN_HOUSE, tab, text, *others)


def chat_in(app: str, tab: Browser, text: str, *others: str) -> dict[str, Any]:
    reply = tab.post(f"{app}/chat", {"text": text, "others": list(others)})
    assert reply.status_code == 200, reply.text
    for _ in range(400):
        shown = tab.http.get(f"{app}/chat").json()
        if not shown["busy"]:
            return shown["turns"][-1]
        time.sleep(0.02)
    raise AssertionError("the chat did not get there")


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


def test_each_app_says_how_much_waits_in_it(home: Home, owner: Browser) -> None:
    """What the bar shows beside each name, whichever app is open (#158)."""

    def waits() -> tuple[int, int]:
        house, garden = (
            owner.http.get(f"{at}/needs").json()["count"] for at in (IN_HOUSE, IN_GARDEN)
        )
        return house, garden

    house, garden = waits()
    assert house > garden == 0  # late jobs, which are the house's alone
    forms = owner.http.get(f"{IN_GARDEN}/pack").json()["forms"]
    crop = next(form for form in forms if form["name"] == "crop")
    values = {field["name"]: field["default"] or "Kale" for field in crop["fields"]}
    made = owner.post(f"{IN_GARDEN}/forms/crop", {"values": values})
    assert made.status_code == 200, made.text
    assert waits() == (house + 1, 1)  # a change can be approved in either, so it waits in both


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


def test_a_look_in_another_app_does_not_stop_the_chat(home: Home, tmp_path: Path) -> None:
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
        house.looking.chatting = member

    assert house.looking.start(lambda _: str(go_on.wait(20)), begin_chat)
    # One that ended in the garden, which is the same member's.
    garden.looks["garden", member, "North"] = Looked(datetime.now(UTC))
    assert owner.post("/api/apps/garden/look/stop", {"pick": "North"}).status_code == 403
    # The chat is one for both, so it can be stopped from where the person is by now.
    assert owner.post("/api/apps/garden/chat/stop").status_code == 200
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


def test_the_chat_looks_in_another_app_only_when_it_is_chosen(
    owner: Browser, scripted: Callable[..., FakeProvider]
) -> None:
    shown = owner.http.get(f"{IN_HOUSE}/chat").json()
    assert shown["others"] == [{"name": "garden", "called": "Allotment"}]
    model = scripted(answer("One."), answer("Two."))
    chat_in_house(owner, "How many beds are there?")
    chat_in_house(owner, "How many beds are there?", "garden")
    alone, both = (request for request in model.requests)
    names = [{tool.function.name for tool in request.tools} for request in (alone, both)]
    assert names[1] - names[0] == {"run_query_garden"} and "run_query" in names[0]
    assert "ask.beds" not in str(alone.messages) and "ask.beds" in str(both.messages[0])


def test_each_query_runs_as_the_read_role_of_its_own_app(
    owner: Browser, scripted: Callable[..., FakeProvider]
) -> None:
    beds, jobs = "SELECT count(*) FROM ask.beds", "SELECT count(*) FROM home.jobs"
    role = "SELECT current_user::text AS who"
    scripted(
        sql("run_query_garden", role),
        sql("run_query", role),
        sql("run_query_garden", beds),
        sql("run_query", jobs),
        answer("There are some."),
    )
    steps = chat_in_house(owner, "How many of each?", "garden")["steps"]
    assert [step["app"] for step in steps] == ["Allotment", "", "Allotment", ""]
    who = [step["table"]["rows"][0][0] for step in steps[:2]]
    assert who == ["redoubt_ask", "redoubt_read_home_maintenance"]
    # Kept, and read again, with the app that each query was put to.
    kept = owner.http.get(f"{IN_HOUSE}/chats").json()["chats"][0]["id"]
    owner.post(f"{IN_HOUSE}/chat/new")
    owner.post(f"{IN_HOUSE}/chat/open", {"id": kept})
    again = owner.http.get(f"{IN_HOUSE}/chat").json()["turns"][0]["steps"]
    assert again == steps


@pytest.mark.parametrize(
    ("tool", "text"),
    [
        ("run_query", "SELECT count(*) FROM ask.beds"),
        ("run_query_garden", "SELECT count(*) FROM home.jobs"),
        ("run_query_garden", "SELECT (SELECT count(*) FROM ask.beds), count(*) FROM home.jobs"),
    ],
)
def test_no_query_sees_two_apps(
    owner: Browser, scripted: Callable[..., FakeProvider], tool: str, text: str
) -> None:
    scripted(sql(tool, text), answer("I can't tell."), answer("I can't tell."))
    turn = chat_in_house(owner, "Both?", "garden")
    [step] = [step for step in turn["steps"] if step["kind"] == "query"]
    assert step["table"] is None and "permission" in step["error"]


@pytest.mark.parametrize(
    "text", ["SELECT nothing FROM ask.beds", "SELECT name FROM ask.beds WHERE name = 'nowhere'"]
)
def test_a_model_that_stopped_too_early_is_sent_back_to_the_same_app(
    owner: Browser, scripted: Callable[..., FakeProvider], text: str
) -> None:
    model = scripted(sql("run_query_garden", text), answer("None."), answer("I can't tell."))
    chat_in_house(owner, "Which bed is nowhere?", "garden")
    said = str(model.requests[2].messages[-1])
    assert "run_query_garden" in said and "run_query " not in said


def test_an_offer_to_look_is_taken_up_in_either_app(
    owner: Browser, scripted: Callable[..., FakeProvider]
) -> None:
    model = scripted(answer("Would you like me to look?"), answer("I can't tell."))
    chat_in_house(owner, "Which beds are there?", "garden")
    said = str(model.requests[1].messages[-1])
    assert "run_query or run_query_garden" in said


def test_what_is_kept_names_the_other_app(
    owner: Browser, scripted: Callable[..., FakeProvider], built_settings: DbSettings
) -> None:
    """`redoubt app remove` finds the chats that hold an app's records by this."""
    scripted(sql("run_query_garden", "SELECT count(*) FROM ask.beds"), answer("None."))
    chat_in_house(owner, "How many beds?", "garden")
    with built_settings.connect(SUPERUSER, autocommit=True) as conn:
        steps = conn.execute(
            "select t.came->'steps' from chat_turn t join chat c on c.id = t.chat_id"
            " where c.app = 'home_maintenance'"
        ).fetchall()
    assert [step["app"] for (one,) in steps for step in one] == ["garden"]


def test_a_chat_can_not_look_in_an_app_that_is_not_here(owner: Browser) -> None:
    for name in ("cellar", "home_maintenance"):
        reply = owner.post(f"{IN_HOUSE}/chat", {"text": "What is there?", "others": [name]})
        assert reply.status_code == 409, reply.text


def test_a_chat_goes_on_in_another_app(
    owner: Browser, scripted: Callable[..., FakeProvider]
) -> None:
    """Each query of an earlier turn has the name that its app's tool has in this one. Under the
    names of the first app, the model would read beds out of a query on the house."""
    model = scripted(
        sql("run_query", "SELECT count(*) FROM home.jobs"),
        sql("run_query_garden", "SELECT count(*) FROM ask.beds"),
        answer("Both."),
        sql("run_query", "SELECT count(*) FROM ask.beds"),
        answer("Some beds."),
    )
    chat_in_house(owner, "How many of each?", "garden")
    talk = owner.http.get(f"{IN_HOUSE}/chat").json()["id"]
    last = chat_in(IN_GARDEN, owner, "And only beds?")
    assert last["app"] == {"name": "garden", "called": "Allotment"}
    assert last["steps"][0]["error"] == ""  # it ran as the garden's role
    told = model.requests[3].messages
    names = [
        call.function.name
        for message in told
        if isinstance(message, AssistantMessage)
        for call in message.tool_calls or ()
    ]
    assert names == ["run_query_home_maintenance", "run_query"]
    shown = [owner.http.get(f"{app}/chat").json() for app in (IN_HOUSE, IN_GARDEN)]
    assert [one["id"] for one in shown] == [talk, talk]
    assert shown[0]["turns"] == shown[1]["turns"] and len(shown[0]["turns"]) == 2
    assert [one["app"] for one in shown] == ["home_maintenance", "garden"]


def test_the_list_is_the_same_in_every_app(
    owner: Browser, scripted: Callable[..., FakeProvider]
) -> None:
    scripted(answer("One."), answer("Two."), answer("Three."))
    chat_in_house(owner, "First?")
    chat_in(IN_GARDEN, owner, "Second?")
    owner.post(f"{IN_GARDEN}/chat/new")
    assert owner.http.get(f"{IN_HOUSE}/chat").json()["turns"] == []
    chat_in(IN_GARDEN, owner, "Third?")
    lists = [owner.http.get(f"{app}/chats").json() for app in (IN_HOUSE, IN_GARDEN)]
    assert lists[0] == lists[1]
    house = owner.http.get("/api/apps").json()["apps"][1]["called"]
    assert [(one["asked"], one["apps"]) for one in lists[0]["chats"]] == [
        ("Third?", ["Allotment"]),
        ("First?", ["Allotment", house]),
    ]
    first = lists[0]["chats"][1]["id"]
    assert owner.post(f"{IN_GARDEN}/chat/open", {"id": first}).status_code == 200
    assert owner.http.get(f"{IN_HOUSE}/chat").json()["id"] == first
    assert owner.post(f"{IN_GARDEN}/chat/delete", {"id": None}).json() == {"deleted": 2}
    assert owner.http.get(f"{IN_HOUSE}/chats").json()["total"] == 0


def test_a_change_from_one_app_is_followed_and_undone_from_the_other(
    owner: Browser, scripted: Callable[..., FakeProvider]
) -> None:
    note = {"item": "Furnace", "noticed_on": "2026-01-02", "said": "It hums."}
    model = scripted(calls(("propose_note", json.dumps(note))), answer("It is saved."))
    change = chat_in_house(owner, "Write it down")["change"]
    seen = owner.http.get(f"{IN_GARDEN}/chat").json()["turns"][0]
    assert seen["change"]["id"] == change["id"] and seen["undo"] is None
    assert owner.post(f"{IN_GARDEN}/proposals/{change['id']}/approve").status_code == 200
    seen = owner.http.get(f"{IN_GARDEN}/chat").json()["turns"][0]
    assert seen["decided"] == "saved" and seen["undo"]["change"] == change["id"]
    chat_in(IN_GARDEN, owner, "Was it saved?")
    assert "'status': 'saved'" in str(model.requests[1].messages)
    back = owner.post(
        f"{IN_HOUSE}/forms/{seen['undo']['form']}", {"values": {"change": change["id"]}}
    ).json()
    assert owner.post(f"{IN_GARDEN}/proposals/{back['proposal']}/approve").status_code == 200
    assert owner.http.get(f"{IN_GARDEN}/chat").json()["turns"][0]["decided"] == "undone"


def test_what_code_told_the_model_names_the_right_tool_in_another_app(
    owner: Browser, scripted: Callable[..., FakeProvider]
) -> None:
    """It was told to look again in the garden. The person's own words stay as they are."""
    model = scripted(
        sql("run_query_garden", "SELECT name FROM ask.beds WHERE name = 'nowhere'"),
        answer("None."),
        answer("I can't tell."),
        answer("Some."),
    )
    chat_in_house(owner, "What does run_query_garden do?", "garden")
    chat_in(IN_GARDEN, owner, "And now?")
    said = [one.content for one in model.requests[3].messages if isinstance(one, UserMessage)]
    assert said[0] == "What does run_query_garden do?"
    assert "run_query once more" in said[1] and "run_query_garden" not in said[1]


def test_a_chat_that_was_deleted_elsewhere_does_not_go_on(
    owner: Browser, scripted: Callable[..., FakeProvider], built_settings: DbSettings
) -> None:
    """`redoubt app remove` deletes chats while the server runs. What was said in one must not reach
    the model again, or be kept again under the name of the app that is still here."""
    model = scripted(answer("The secret is oars."), answer("I can't tell."))
    chat_in_house(owner, "What is the secret?")
    old = owner.http.get(f"{IN_HOUSE}/chat").json()["id"]
    with built_settings.connect(SUPERUSER, autocommit=True) as conn:
        conn.execute("delete from chat")
    shown = owner.http.get(f"{IN_GARDEN}/chat").json()
    assert shown["turns"] == [] and shown["id"] != old
    chat_in(IN_GARDEN, owner, "Sum up what you found")
    assert "oars" not in str(model.requests[1].messages)
    (only,) = owner.http.get(f"{IN_GARDEN}/chats").json()["chats"]
    assert only["id"] != old


def test_an_answer_leads_to_the_page_it_came_from_and_to_what_comes_next(
    owner: Browser, scripted: Callable[..., FakeProvider]
) -> None:
    scripted(
        sql("run_query_garden", "SELECT count(*) FROM ask.beds"),
        sql("run_query", "SELECT r.item, j.id FROM HOME.Jobs j JOIN home.repairs r ON true"),
        sql("run_query", "SELECT nothing FROM home.work"),
        answer("Some."),
        answer("Some more."),
        answer("The furnace."),
    )
    turn = chat_in_house(owner, "What is there?", "garden")
    house = {"name": "home_maintenance", "called": "Redoubt Home"}
    # One button for a page, whatever it was found by. None for a query that the database refused.
    assert turn["opens"] == [
        {"app": house, "screen": "work", "pick": None, "button": "Open the work list"}
    ]
    assert len(turn["next"]) == 3 and "What is late now?" in turn["next"]
    chat_in(IN_GARDEN, owner, "what is late now?")
    first = owner.http.get(f"{IN_GARDEN}/chat").json()["turns"][0]
    assert first["opens"] == turn["opens"]  # also from another app
    assert "What is late now?" not in first["next"]  # it was asked since


def test_a_check_leads_to_its_page(owner: Browser, scripted: Callable[..., FakeProvider]) -> None:
    scripted(calls(("what_is_due", "{}")), answer("Six jobs."))
    turn = chat_in_house(owner, "What is late?")
    assert [one["screen"] for one in turn["opens"]] == ["work"]


def test_the_page_of_the_chat_hears_which_apps_it_can_use(owner: Browser) -> None:
    apps = owner.http.get("/api/apps").json()["apps"]
    assert [(one["name"], one["chat"], one["changes"]) for one in apps] == [
        ("garden", True, False),
        ("home_maintenance", True, True),
    ]
