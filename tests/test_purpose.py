"""An app says what it answers and what it won't (#59, ADR 0157)."""

from collections.abc import Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any, NoReturn

import pytest
from garden.pack import build_pack
from test_web_server import IMPORT
from web_world import Browser, World, fail_to_write, questions

from redoubt.agents import PackSpec, Registry, RegistryError
from redoubt.api.app import create_app
from redoubt.app import Act, Judge, Limit, LookUp, Purpose, ToolError, unkept
from redoubt.db.bootstrap import APP_ROLE
from redoubt.db.settings import DbSettings
from redoubt.purpose import Advise
from redoubt.trace import ReadingEvent, read_trace

WHY = "The garden has no prices."
BEANS = "How much did the beans give?"
PRICE = Limit("What are my beans worth?", WHY, BEANS, also=["What could I sell them for?"])
LOOKS_UP = LookUp("gardener", [BEANS])
SAYS = Purpose("Counts what a garden gave.", [LOOKS_UP], [PRICE])


@pytest.mark.parametrize(
    ("asked", "met"),
    [
        ("What are my beans worth?", True),
        ("what are the beans worth", True),
        ("  Hello, what are my beans worth now?! ", True),
        ("What could I sell them for", True),
        ("What are my beans worth growing?", False),  # one more word is another question
        ("What are beans?", False),
        ("?", False),
        ("the", False),
        ("", False),
    ],
)
def test_a_limit_is_met_by_its_own_question_only(asked: str, met: bool) -> None:
    assert (SAYS.limit_on(asked) is PRICE) is met


@pytest.mark.parametrize(
    ("asked", "itself"),
    [
        ("What can you do?", True),
        ("help", True),
        ("what can I ask you", True),
        ("What can you do about the beans?", False),
        ("the", False),
        ("", False),
    ],
)
def test_what_an_app_can_do_is_asked_in_plain_ways(asked: str, itself: bool) -> None:
    assert SAYS.asks_what_it_does(asked) is itself


def test_an_example_gets_a_name_from_the_records_or_is_left_out() -> None:
    asks = LookUp("gardener", ["How much did the {crop} give?", "How many notes?"])
    names: Mapping[str, str] = {"crop": "be\x07ans"}
    assert replace(SAYS, answers=[asks], names=lambda: names).examples() == [
        (asks, ["How much did the beans give?", "How many notes?"])
    ]
    assert replace(SAYS, answers=[asks]).examples() == [(asks, ["How many notes?"])]

    def lost() -> Mapping[str, str]:
        raise ToolError("the database is down")

    assert replace(SAYS, answers=[asks], names=lost).examples() == [(asks, ["How many notes?"])]


@pytest.fixture
def web(built_settings: DbSettings, tmp_path: Path) -> Iterator[World]:
    """A garden with three harvests in it."""
    with built_settings.connect(APP_ROLE, autocommit=True) as conn:
        world = World(built_settings, conn, tmp_path, build_pack)
        assert Browser(world.app).add(IMPORT).status_code == 200
        yield world


def garden(web: World, **changed: Any) -> PackSpec:
    return replace(build_pack(web.settings), **{"purpose": SAYS, **changed})


@pytest.mark.parametrize(
    ("changed", "said"),
    [
        ({"answers": []}, "answers nothing"),
        ({"answers": [LookUp("gardener", [])]}, "no example"),
        ({"answers": [LookUp("nobody", [BEANS])]}, "no such agent"),
        ({"answers": [LookUp("sorter", [BEANS])]}, "no reader"),
        ({"answers": [Act("sell", ["Sell the beans"])]}, "no such kind of proposal"),
        ({"answers": [LookUp("gardener", [BEANS, "how much did beans give"])]}, "example twice"),
        ({"answers": [LookUp("gardener", ["What are the beans worth?"])]}, "refuses it"),
        ({"limits": [replace(PRICE, instead="What could I sell them for?")]}, "refuses it"),
        (
            {"answers": [LOOKS_UP], "description": "{x}"},
            "only an example",
        ),
        ({"limits": [replace(PRICE, why="No {crop} has a price.")]}, "only an example"),
        ({"limits": [PRICE, PRICE]}, "same question"),
        ({"limits": [replace(PRICE, also=["Help"])]}, "answers 'Help' itself"),
        ({"limits": [replace(PRICE, why=" ")]}, "plain words"),
        ({"description": "Two\nlines"}, "plain words"),
    ],
)
def test_a_promise_that_nothing_keeps_stops_the_start(
    web: World, changed: dict[str, Any], said: str
) -> None:
    Registry().add_pack(garden(web))
    with pytest.raises(RegistryError, match=said):
        Registry().add_pack(garden(web, purpose=replace(SAYS, **changed)))


@pytest.mark.parametrize("kind", [Judge, Advise])
def test_an_app_that_judges_or_advises_has_somewhere_to_send_the_question(
    web: World, kind: type[Judge | Advise]
) -> None:
    says = replace(SAYS, answers=[kind("gardener", ["What matters most?"])])
    Registry().add_pack(garden(web, purpose=says))
    surface = build_pack(web.settings).surface
    assert surface is not None
    with pytest.raises(RegistryError, match="no inquirer"):
        Registry().add_pack(garden(web, purpose=says, surface=replace(surface, inquirer=None)))


def test_only_the_agent_that_the_page_asks_can_look_things_up(web: World) -> None:
    pack = garden(web)
    with pytest.raises(RegistryError, match="first agent"):
        Registry().add_pack(replace(pack, agents=[*pack.agents[1:], pack.agents[0]]))


def test_an_app_can_test_every_promise(web: World) -> None:
    assert unkept(garden(web)) == []
    wrong = Purpose(
        "Counts.",
        [LookUp("gardener", ["Any beans?", "And the {crop}?"]), Judge("gardener", [BEANS])],
        [replace(PRICE, instead="Any news?")],
    )
    said = unkept(garden(web, purpose=wrong))
    assert len(said) == 4
    assert "a name that is not in the records" in said[0]
    assert "'Any beans?' goes to nobody, not rules" in said[1]
    assert "goes to rules, not a look" in said[2] and "'Any news?' goes to nobody" in said[3]


def test_a_database_that_is_gone_is_not_blamed_on_the_app(
    web: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    pack = garden(web)

    def gone(*_: object) -> NoReturn:
        raise ToolError("the database can't be reached", outage=True)

    reader = pack.agents[0].reader
    assert reader is not None
    monkeypatch.setattr(type(reader), "run", gone)
    with pytest.raises(ToolError, match="can't be reached"):
        unkept(pack)


def says(web: World) -> Any:
    browser = Browser(create_app(replace(web.services, purpose=SAYS)))
    browser.become(str(web.owner()))
    return browser


def only_reading(web: World, run_id: str) -> ReadingEvent:
    (path,) = web.traces.glob(f"*/*{run_id}*.jsonl")
    (reading,) = [event for event in read_trace(path) if isinstance(event, ReadingEvent)]
    return reading


def test_the_page_refuses_with_the_reason_and_a_better_question(web: World) -> None:
    browser = says(web)
    reply = browser.post("/api/ask", {"question": "What are the beans worth?"}).json()
    run = browser.http.get(f"/api/runs/{reply['told']}").json()["run"]
    assert (run["stop_reason"], run["missing"], run["instead"]) == ("declined", [WHY], BEANS)
    assert run["again"] is False and run["opens"] is None
    assert [asked["id"] for asked in questions(browser)] == [reply["told"]]
    reading = only_reading(web, reply["told"])
    assert reading.fields == {"limit": PRICE.question} and reading.sql is None


def test_the_page_says_what_the_app_can_do(web: World) -> None:
    browser = says(web)
    reply = browser.post("/api/ask", {"question": "What can you do?"}).json()
    run = browser.http.get(f"/api/runs/{reply['told']}").json()["run"]
    assert (run["stop_reason"], run["opens"], run["missing"]) == ("answered", "purpose", [])
    shown = browser.http.get("/api/pack").json()["purpose"]
    assert shown["description"] == SAYS.description
    assert [(kind["without"], kind["examples"]) for kind in shown["answers"]] == [("", [BEANS])]
    assert shown["limits"] == [{"question": PRICE.question, "why": WHY, "instead": BEANS}]


def test_an_app_that_does_not_say_works_as_before(web: World) -> None:
    browser = Browser(web.app)
    browser.become(str(web.owner()))
    assert browser.http.get("/api/pack").json()["purpose"] is None
    assert "told" not in browser.post("/api/ask", {"question": "What can you do?"}).json()


def test_a_correction_is_about_a_reading_and_meets_no_limit(web: World) -> None:
    sent = {"question": "What are my beans worth?", "corrections": {"kind": "total"}}
    assert "told" not in says(web).post("/api/ask", sent).json()


def test_with_no_trace_there_is_no_answer(web: World, monkeypatch: pytest.MonkeyPatch) -> None:
    browser = says(web)
    fail_to_write(monkeypatch, ReadingEvent)
    assert browser.post("/api/ask", {"question": "What can you do?"}).status_code >= 500


def test_an_app_with_no_reader_refuses_too(web: World) -> None:
    """There is no agent to name in the trace then."""

    def no_reader() -> Any:
        raise RegistryError("agent x has no reader")

    browser = Browser(create_app(replace(web.services, purpose=SAYS, asker=no_reader)))
    browser.become(str(web.owner()))
    said = browser.post("/api/ask", {"question": "What are the beans worth?"}).json()
    assert only_reading(web, said["told"]).missing == [WHY]


def test_only_an_owner_is_offered_a_change(web: World) -> None:
    crop = next(iter(web.services.kinds))
    offers = replace(SAYS, answers=[LOOKS_UP, Act(crop, ["Add a crop"])])
    browser = Browser(create_app(replace(web.services, purpose=offers)))
    for who, kinds in ((str(web.owner()), 2), (web.add_viewer(), 1)):
        browser.become(who)
        assert len(browser.http.get("/api/pack").json()["purpose"]["answers"]) == kinds
