"""What the web server does with each part of an app: its queue, its forms, its screens, its first
list and its agent. The garden app has the smallest one of each."""

import base64
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Event
from typing import Any
from uuid import uuid4

import pytest
from fakes import FakeProvider, answer
from garden.pack import build_pack
from garden.surface import save_rows
from test_web_server import IMPORT, add_crop
from test_web_server import owner as owner
from test_web_server import world as world
from web_world import Browser, World, promises, questions, section_types

from redoubt.api.app import create_app
from redoubt.providers.base import ChatRequest, ChatResponse, ModelProvider, ProviderError


class Slow(FakeProvider):
    """Waits before each reply until the test lets it go on."""

    def __init__(self, *script: Any) -> None:
        super().__init__(*script)
        self.asked, self.go = Event(), Event()

    def chat(self, request: ChatRequest) -> ChatResponse:
        self.asked.set()
        assert self.go.wait(20)
        return super().chat(request)


def with_model(world: World, provider: ModelProvider | None) -> Browser:
    """The owner's browser, on a server that has this model."""

    def pack() -> Any:
        return build_pack(world.settings)

    browser = Browser(create_app(replace(world.services, local=provider, pack=pack)))
    browser.become(str(world.owner()))
    return browser


def until[T](look: Callable[[], T], done: Callable[[T], bool]) -> T:
    end = time.monotonic() + 20
    while not done(found := look()):
        assert time.monotonic() < end, "it never ended"
        time.sleep(0.02)
    return found


# --- what the app has ---


def test_the_page_learns_what_the_app_has(owner: Browser) -> None:
    pack = owner.http.get("/api/pack").json()
    assert pack["queue"] == {"title": "Crops"} and pack["starting"] is True
    assert [form["name"] for form in pack["forms"]] == ["crop", "remove_crops"]
    assert [field["name"] for field in pack["forms"][0]["fields"]] == ["names"]
    assert (pack["importer"]["questions"], pack["importer"]["intro"]) == (
        3,
        "One line for each harvest.",
    )
    assert pack["screens"] == [{"name": "garden", "title": "The garden"}]
    assert pack["tabs"] == []  # it names no places, and every screen still opens
    assert (pack["letter"], pack["asking"]) == ({"name": "garden_letter"}, "asking")
    assert pack["to_do"] is None  # a pack need not have one
    assert pack["inquirer"] == {"title": "Garden agent"}
    assert (pack["wording"]["item"], pack["wording"]["group"]) == ("harvest", "note")
    assert owner.http.get("/api/model").json() == {"loaded": True}


def test_the_agent_screen_has_the_apps_limits_after_the_harnesss(owner: Browser) -> None:
    shown = owner.http.get("/api/agent").json()
    assert shown["limits"][-1] == {"what": "Beds it may look into", "allowed": "two"}
    assert shown["limits"][1]["allowed"] == "Only after a person approves it"
    said = shown["inquirer"]
    assert (said["title"], said["suite"], said["tests"]) == ("Garden agent", "beds", None)


def test_a_file_that_needs_an_answer_is_not_imported_before_it(world: World) -> None:
    browser = Browser(world.app)
    first = {**IMPORT, "values": {}, "sure": False}
    asked = browser.post("/api/import", first).json()
    assert asked["added"] is None and asked["question"]["reads"] == []
    # An answer alone is not enough: the person has to see what it comes to.
    asked = browser.post("/api/import", {**first, "values": {"kind": "raised"}}).json()
    assert len(asked["question"]["reads"]) == 3
    assert world.value("select count(*) from import_batch") == 0
    done = browser.add(IMPORT).json()
    assert done["question"] is None and done["added"]["title"] == "3 harvests are in."
    assert len(done["added"]["rows"]) == 3


def test_a_file_can_be_followed_while_its_rows_go_in(
    world: World, owner: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The page that sent it may have been left, or loaded again."""
    going, go = Event(), Event()

    def slow(*given: Any) -> Any:
        going.set()
        assert go.wait(20)
        return save_rows(*given)

    named = {**owner.shown(IMPORT), "name": "beds.csv"}
    monkeypatch.setattr("garden.surface.save_rows", slow)
    with ThreadPoolExecutor(1) as pool:
        sent = pool.submit(owner.post, "/api/import", named)
        assert going.wait(20)
        now = owner.http.get("/api/import").json()
        assert (now["state"], now["name"], now["done"], now["of"]) == ("working", "beds.csv", 0, 3)
        refused = owner.post("/api/import", named)
        assert refused.status_code == 409 and "being added already" in refused.json()["error"]
        # A question about another file saves nothing, so it needn't wait.
        asked = owner.post("/api/import", {**named, "values": {}, "sure": False}).json()
        assert asked["question"]["title"] == "What beds are in beds.csv?"
        go.set()
        assert sent.result().status_code == 200
    now = owner.http.get("/api/import").json()
    assert (now["state"], now["done"], now["of"]) == ("done", 3, 3)
    assert now["added"]["title"] == "3 harvests are in." and now["problem"] == ""
    # It is only for the one who added it, and only until they have seen it.
    owner.become(world.add_viewer())
    assert owner.http.get("/api/import").json()["state"] == "idle"
    owner.post("/api/import/close")
    owner.become(str(world.owner()))
    assert owner.http.get("/api/import").json()["state"] == "done"
    owner.post("/api/import/close")
    assert owner.http.get("/api/import").json()["state"] == "idle"


def test_the_first_file_can_be_followed_by_the_person_it_made(world: World) -> None:
    browser = Browser(world.app)
    assert browser.http.get("/api/import").json()["state"] == "idle"
    browser.add(IMPORT)
    browser.reload()
    assert len(browser.http.get("/api/import").json()["added"]["rows"]) == 3
    world.add_viewer()  # now it can't be told whose it was
    assert browser.http.get("/api/import").json()["state"] == "idle"


def test_a_refused_file_says_so_to_a_page_that_comes_back(world: World, owner: Browser) -> None:
    bad = {**IMPORT, "data": base64.b64encode(b"SECRET").decode()}
    assert owner.post("/api/import", bad).status_code == 400
    now = owner.http.get("/api/import").json()
    assert (now["state"], now["problem"]) == ("done", "this is not a list of harvests")
    # A question alone has nothing to follow.
    owner.post("/api/import/close")
    owner.post("/api/import", {**IMPORT, "sure": False, "values": {}})
    assert owner.http.get("/api/import").json()["state"] == "idle"


# --- the queue and the forms ---


@pytest.fixture
def ready(world: World, owner: Browser) -> Iterator[Browser]:
    """Three harvests, and two crops to choose from."""
    owner.post(f"/api/proposals/{add_crop(world, owner, 'Beans, Odd')}/approve")
    yield owner


def choices(browser: Browser, crop: str, start: str = "") -> list[dict[str, Any]]:
    items = browser.http.get("/api/queue").json()["items"]
    found = [item for item in items if item["label"].startswith(start)]
    return [{"id": item["id"], "current": None, "choice": crop} for item in found]


SORTED = "select count(*) from harvest where crop_id is not null"


def test_a_choice_and_what_goes_with_it_are_one_approval(world: World, ready: Browser) -> None:
    items = choices(ready, "Odd", "<img")
    shown = ready.post("/api/queue/next", {"items": items}).json()["next"]
    assert shown["values"] == {"crop": "Odd", "word": "<img"}
    assert world.value(SORTED) == 0  # looking changes nothing
    other = {"items": items, "values": {**shown["values"], "word": "x"}}
    refused = ready.post("/api/queue/decide-next", other)
    assert refused.status_code == 400 and "changed since" in refused.json()["error"]
    assert world.value(SORTED) == 0
    done = ready.post("/api/queue/decide-next", {"items": items, "values": shown["values"]})
    assert (done.json()["status"], done.json()["changes"]) == ("done", 2)
    assert world.value("select hint from crop where name = 'Odd'") == "<img"
    beans = choices(ready, "Beans", "BEANS")
    assert ready.post("/api/queue/next", {"items": beans}).json() == {"next": None}


def test_a_correction_may_leave_something_to_approve(world: World, ready: Browser) -> None:
    items = choices(ready, "Odd", "<img")
    reply = ready.post("/api/queue/correct", {"items": items}).json()
    (waiting,) = ready.http.get("/api/proposals").json()["proposals"]
    assert reply["changes"] == 1 and waiting["id"] == reply["proposal"]
    assert waiting["summary"] == [["Remember", "<img means Odd"]]
    assert world.value("select hint from crop where name = 'Odd'") is None
    beans = ready.post("/api/queue/correct", {"items": choices(ready, "Beans")}).json()
    assert beans["changes"] == 2 and beans["proposal"] is None


def test_one_signature_can_be_looked_up_and_taken_back(world: World, ready: Browser) -> None:
    signature = str(uuid4())
    signed = [
        {"how": "chosen", "items": choices(ready, "Beans", "BEANS"), "values": None},
        {"how": "chosen", "items": choices(ready, "Odd", "<img"), "values": None},
    ]
    assert ready.http.get("/api/queue/signed").json() == {"last": None}
    assert ready.http.get(f"/api/queue/signed/{signature}").json() == {"changes": None}
    body = {"signature": signature, "signed": signed, "changes": 3}
    guess = {**body, "signature": str(uuid4()), "signed": [{**signed[0], "how": "before"}]}
    refused = ready.post("/api/queue/sign", guess)
    assert refused.status_code == 409 and "nobody has decided" in refused.json()["error"]
    assert world.value(SORTED) == 0
    done = ready.post("/api/queue/sign", body).json()
    assert (done["status"], done["changes"], world.value(SORTED)) == ("done", 3, 3)

    last = ready.http.get("/api/queue/signed").json()["last"]
    assert (last["id"], last["by"], last["changes"]) == (signature, "owner", 3)
    assert ready.http.get(f"/api/queue/signed/{signature}").json() == {"changes": 3}
    back = {"signature": signature, "changes": 3}
    owner_id, viewer = str(world.owner()), world.add_viewer()
    ready.become(viewer)
    assert ready.post("/api/queue/take-back", back).status_code == 403
    ready.become(owner_id)
    assert ready.post("/api/queue/take-back", back).json()["changes"] == 3
    assert world.value(SORTED) == 0
    assert ready.http.get("/api/queue/signed").json() == {"last": None}
    assert ready.post("/api/queue/take-back", back).status_code == 409


def test_a_form_that_takes_back_says_what_it_would_undo(world: World, ready: Browser) -> None:
    last = ready.http.get("/api/forms/remove_crops/last").json()["last"]
    assert last["changes"] == 2
    for name in ("crop", "nope"):  # one that undoes nothing, and none at all
        assert ready.http.get(f"/api/forms/{name}/last").status_code == 404
    asked = ready.post("/api/forms/remove_crops", {"values": {"change": last["id"]}}).json()
    assert world.value("select count(*) from crop") == 2  # only asked for
    assert ready.post(f"/api/proposals/{asked['proposal']}/approve").status_code == 200
    assert world.value("select count(*) from crop") == 0
    assert ready.http.get("/api/forms/remove_crops/last").json() == {"last": None}


# --- typed words ---


def test_typed_words_pick_a_place_on_the_screen(owner: Browser) -> None:
    typed = owner.post("/api/screens/asking/typed", {"text": "the north one"}).json()
    assert (typed["pick"], typed["declined"], typed["inquiry"]) == ("north", False, None)
    assert typed["search"] is None  # this screen looks for no words
    assert owner.http.get("/api/screens/asking?pick=north").status_code == 200
    unread = owner.post("/api/screens/asking/typed", {"text": "the dry one"}).json()
    assert unread["declined"] and unread["title"] == "Which bed?"
    assert unread["model"] is False  # there is none to ask
    assert owner.post("/api/screens/garden/typed", {"text": "hello"}).status_code == 404
    assert owner.post("/api/screens/asking/typed", {"text": "x" * 501}).status_code == 422


def test_a_question_that_belongs_elsewhere_is_sent_there(owner: Browser) -> None:
    said = owner.post("/api/ask", {"question": "The north bed"}).json()
    assert said["missing"] and said["elsewhere"]["screen"] == "asking"
    said = owner.post("/api/ask", {"question": "How much did the north bed give?"}).json()
    assert said["table"] is not None and said["elsewhere"] is None


def test_the_model_reads_typed_words_for_the_owner_who_asked(world: World, owner: Browser) -> None:
    provider = Slow(answer("south"))
    browser = with_model(world, provider)
    words = {"text": "the dry one"}
    assert browser.post("/api/screens/asking/typed", words).json()["model"] is True
    assert browser.post("/api/screens/garden/read", words).status_code == 404
    mine = browser.post("/api/screens/asking/read", words).json()["id"]
    assert provider.asked.wait(20)
    assert browser.http.get(f"/api/read/{mine}").json()["working"] is True
    assert browser.post("/api/screens/asking/read", words).status_code == 409  # one at a time
    provider.go.set()
    read = until(
        lambda: browser.http.get(f"/api/read/{mine}").json(), lambda now: not now["working"]
    )
    assert read["reply"]["pick"] == "south"
    assert section_types(browser, read["reply"]["run_id"])[0][0] == "Run"

    browser.become(world.add_viewer())
    assert browser.http.get(f"/api/read/{mine}").json()["reply"] is None
    assert browser.post("/api/screens/asking/typed", words).json()["model"] is False
    assert browser.post("/api/screens/asking/read", words).status_code == 403
    assert browser.post("/api/read/stop").status_code == 403


def test_a_stop_drops_what_the_model_read(world: World, owner: Browser) -> None:
    provider = Slow(answer("south"))
    browser = with_model(world, provider)
    mine = browser.post("/api/screens/asking/read", {"text": "the dry one"}).json()["id"]
    assert provider.asked.wait(20)
    assert browser.post("/api/read/stop").json() == {"stopping": True}
    provider.go.set()
    read = until(
        lambda: browser.http.get(f"/api/read/{mine}").json(), lambda now: not now["working"]
    )
    assert read["reply"] is None
    without = owner.post("/api/screens/asking/read", {"text": "the dry one"})
    assert without.status_code == 409 and "no local model" in without.json()["error"]


# --- the first list ---


def test_the_first_list_comes_from_the_model_and_is_then_saved(
    world: World, owner: Browser
) -> None:
    def ended(browser: Browser) -> dict[str, Any]:
        return until(
            lambda: browser.http.get("/api/starting").json(),
            lambda now: now["work"]["state"] == "done",
        )

    plain = owner.http.get("/api/starting").json()
    assert plain["model"] is False and plain["view"]["suggested"] is False
    assert owner.post("/api/starting/suggest").status_code == 409  # no model
    provider = Slow(answer("Peas\nKale"), answer("Peas"), ProviderError("full"))
    browser = with_model(world, provider)
    assert browser.post("/api/starting/suggest").json() == {"started": True}
    assert provider.asked.wait(20)
    assert browser.http.get("/api/starting").json()["work"]["state"] == "working"
    assert browser.post("/api/starting/suggest").status_code == 409  # one at a time
    assert browser.post("/api/starting/stop").json() == {"stopping": True}
    provider.go.set()
    stopped = ended(browser)
    assert stopped["work"]["message"] == "Stopped." and not stopped["view"]["suggested"]

    browser.post("/api/starting/suggest")
    made = ended(browser)
    assert [group["name"] for group in made["view"]["groups"]] == ["Peas"]
    browser.post("/api/starting/suggest")
    assert "full" in ended(browser)["work"]["message"]
    saved = browser.post(f"/api/forms/{made['form']}", {"values": {"names": "Peas"}}).json()
    browser.post(f"/api/proposals/{saved['proposal']}/approve")
    assert browser.http.get("/api/starting").json()["view"] is None

    browser.become(world.add_viewer())
    for path in ("suggest", "stop"):
        assert browser.post(f"/api/starting/{path}").status_code == 403


# --- the agent ---

NORTH = {"pick": "north"}


def looked(browser: Browser) -> dict[str, Any]:
    return until(
        lambda: browser.http.get("/api/look", params=NORTH).json(),
        lambda now: not now["working"] and not any(one["working"] for one in now["follows"]),
    )


def test_the_agent_looks_into_it_and_answers_what_follows(world: World, owner: Browser) -> None:
    provider = Slow(answer("It gets the sun"), answer("Until noon"))
    browser = with_model(world, provider)
    assert browser.http.get("/api/look", params=NORTH).json()["at"] is None
    early = browser.post("/api/look/follow", {**NORTH, "text": "How much was it?"})
    assert early.status_code == 409 and "look again" in early.json()["error"]
    assert browser.post("/api/look", NORTH).json() == {"started": True, "opens": None}
    assert provider.asked.wait(20)
    shown = browser.http.get("/api/look", params=NORTH).json()
    assert shown["working"] and shown["found"] is None
    assert [step["found"] for step in shown["steps"]] == ["4250 g"]
    assert browser.post("/api/look", {"pick": "south"}).status_code == 409  # one at a time
    provider.go.set()
    found = looked(browser)["found"]
    assert found["causes"][0]["said"] == "It gets the sun" and found["by_agent"]
    assert browser.http.get(f"/api/runs/{found['run_id']}").status_code == 200

    for text in ("How much was it?", "For how long?"):
        assert browser.post("/api/look/follow", {**NORTH, "text": text}).status_code == 200
        looked(browser)
    follows = looked(browser)["follows"]
    assert [one["told"]["by_agent"] for one in follows] == [False, True]
    assert follows[0]["told"]["said"] == "4250 g, after 0 other questions"
    assert follows[1]["told"]["said"] == "Until noon"
    same = browser.post("/api/look/follow", {**NORTH, "text": "Why north?"})
    assert same.status_code == 409 and "answered above" in same.json()["error"]
    other = browser.post("/api/look/follow", {**NORTH, "text": "Why south?"}).json()
    assert other["inquiry"]["pick"] == "south"


def test_an_app_can_leave_out_follow_up_questions(world: World, owner: Browser) -> None:
    browser = with_model(world, None)
    browser.post("/api/look", NORTH)
    shown = looked(browser)
    assert shown["follow_ups"] is True and shown["detail"] == "detail"
    surface = replace(world.services.surface, follow_ups=False)
    without = Browser(create_app(replace(world.services, surface=surface)))
    without.become(str(world.owner()))
    without.post("/api/look", NORTH)
    assert looked(without)["follow_ups"] is False
    refused = without.post("/api/look/follow", {**NORTH, "text": "For how long?"})
    assert refused.status_code == 404 and "no questions" in refused.json()["error"]


def test_an_answer_is_only_for_who_asked_and_only_they_stop_it(
    world: World, owner: Browser
) -> None:
    provider = Slow(answer("It gets the sun"))
    browser = with_model(world, provider)
    browser.post("/api/look", NORTH)
    assert provider.asked.wait(20)
    owner_id = str(world.owner())
    browser.become(world.add_viewer())
    other = browser.http.get("/api/look", params=NORTH).json()
    assert other["at"] is None and other["steps"] == [] and not other["working"]
    assert browser.post("/api/look/stop", NORTH).status_code == 403
    browser.become(owner_id)
    assert browser.post("/api/look/stop", NORTH).json() == {"stopping": True}
    provider.go.set()
    shown = looked(browser)
    assert shown["stopped"] and shown["found"] is None and shown["problem"] == ""


def test_what_goes_wrong_is_said_and_only_known_things_are_looked_into(
    world: World, owner: Browser
) -> None:
    browser = with_model(world, FakeProvider(ProviderError("out of memory")))
    browser.post("/api/look", NORTH)
    assert "ut of memory" in looked(browser)["problem"]
    without = with_model(world, None)
    without.post("/api/look", NORTH)
    assert looked(without)["found"]["by_agent"] is False
    without.post("/api/look/follow", {**NORTH, "text": "For how long?"})
    assert looked(without)["follows"][0]["problem"] == "No rule can read that."
    for pick in ("west", "x' or '1'='1"):
        assert browser.post("/api/look", {"pick": pick}).status_code == 404
        assert browser.http.get("/api/look", params={"pick": pick}).status_code == 404


def test_a_typed_why_goes_to_the_agent_and_an_amount_does_not(world: World, owner: Browser) -> None:
    why = owner.post("/api/ask", {"question": "Why did the north bed give so much?"}).json()
    label = "Why did the north bed give so much?"
    assert why == {"inquiry": {"pick": "north", "label": label}}
    much = owner.post("/api/ask", {"question": "How much did the north bed give?"}).json()
    assert much["inquiry"] is None and much["table"]["rows"] == [["42.50"]]
    typed = owner.post("/api/screens/asking/typed", {"text": "Why north?"}).json()
    assert typed["inquiry"]["pick"] == "north"
    traces = "".join(path.read_text() for path in world.traces.glob("*/*.jsonl"))
    assert f"a question of {world.owner()} goes to the agent: north" in traces
    assert promises(owner)["not_checked"] == 0


# --- a question has an address ---


def test_a_question_opens_again_by_its_run_alone(world: World, owner: Browser) -> None:
    asked = {"text": "the north one", "ask": True}
    typed = owner.post("/api/screens/asking/typed", asked).json()
    run = owner.http.get(f"/api/runs/{typed['run_id']}").json()["run"]
    assert (run["input"], run["opens"], run["again"]) == ("the north one", "north", False)
    assert [r["id"] for r in questions(owner)] == [typed["run_id"]]
    # Only to fill in the lists, or not understood: it is no question of theirs.
    owner.post("/api/screens/asking/typed", {"text": "the south one"})
    owner.post("/api/screens/asking/typed", {"text": "the dry one", "ask": True})
    assert len(questions(owner)) == 1
    assert owner.post("/api/screens/garden/typed", asked).status_code == 404

    why = {"text": "Why did the north bed give so much?", "ask": True}
    sent = owner.post("/api/screens/asking/typed", why).json()
    assert sent["inquiry"]["pick"] == "north"
    newest = questions(owner)[0]
    assert (newest["id"], newest["opens"]) == (sent["run_id"], "look:north")


def test_an_answer_is_worked_out_again_and_is_no_new_question(world: World, owner: Browser) -> None:
    asked = {"question": "How much did the north bed give?"}
    first = owner.post("/api/ask", asked).json()
    again = owner.post(f"/api/runs/{first['run_id']}/answer").json()
    assert (again["table"], again["fields"]) == (first["table"], first["fields"])
    assert again["run_id"] != first["run_id"]
    fixed = {**asked, "corrections": {"kind": "count"}, "corrects": first["run_id"]}
    second = owner.post("/api/ask", fixed).json()
    count = owner.post(f"/api/runs/{second['run_id']}/answer").json()
    assert count["table"] == second["table"] != first["table"]
    listed = [run["id"] for run in questions(owner)]
    assert listed == [second["run_id"], first["run_id"]]

    assert owner.post(f"/api/runs/{uuid4()}/answer").status_code == 404
    typed = owner.post("/api/screens/asking/typed", {"text": "north", "ask": True}).json()
    assert owner.post(f"/api/runs/{typed['run_id']}/answer").status_code == 409  # a sentence is
    owner.become(world.add_viewer())
    assert owner.post(f"/api/runs/{first['run_id']}/answer").status_code == 404
    assert owner.http.get("/api/runs").json()["runs"] == []
