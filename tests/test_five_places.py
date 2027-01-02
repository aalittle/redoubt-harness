"""The places of the page. Runs web/src/views.ts as it is, and reads how the page draws them."""

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import nodejs_wheel
import pytest

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"
NAV = (WEB / "Nav.tsx").read_text()
PAGE = (WEB / "app" / "page.tsx").read_text()
STYLES = (WEB / "app" / "globals.css").read_text()


def tab(place: str, screen: str, title: str, *parts: str) -> dict[str, Any]:
    return {"place": place, "screen": screen, "title": title, "parts": parts}


FULL: dict[str, Any] = {
    "letter": {"name": "letter"},
    "screens": [{"name": name, "title": name.title()} for name in ("beds", "season", "pond")],
    "tabs": [
        tab("items", "beds", "Beds"),
        tab("back", "pond", "The pond"),
        tab("back", "season", "A season", "sown", "grown"),
        tab("plan", "season", "Next season", "next"),
    ],
    "setup": [
        {"name": "plots", "title": "Plots", "within": None},
        {"name": "many", "title": "Many plots", "within": "plots"},  # no tab of its own
    ],
    "importer": {"title": "Add a list"},
    "inquirer": {"title": "Garden agent"},
    "no_app": None,
}
NO_PLACES = {**FULL, "tabs": []}
NO_APP: dict[str, Any] = {
    **{"letter": None, "screens": [], "tabs": [], "setup": [], "importer": None},
    **{"inquirer": None, "no_app": "No app is installed."},
}


def run(call: str) -> Any:
    source = f"import {{ spots, viewOf }} from {json.dumps((WEB / 'views.ts').as_uri())};"
    done = subprocess.run(
        [
            *(NODE, "--experimental-strip-types", "--input-type=module", "-e"),
            f"{source} console.log(JSON.stringify({call}));",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def places(pack: dict[str, Any], owner: bool = True) -> dict[str, list[str]]:
    found = run(f"spots({json.dumps(pack)}, {json.dumps(owner)})")
    return {one["title"]: [view["title"] for view in one["views"]] for one in found}


def test_everything_has_a_place_and_the_five_come_first() -> None:
    assert places(FULL) == {
        "Overview": ["Overview"],
        "Beds": ["Beds"],
        "Look back": ["The pond", "A season"],
        "Plan": ["Next season"],
        "Review": ["Review"],
        "Ask": ["Ask"],
        "Add a list": ["Add a list"],
        "Settings": ["Plots", "Many plots", "Rules and notes", "Model", "People and permissions"],
    }
    five = [one["title"] for one in run(f"spots({json.dumps(FULL)}, true)") if one["five"]]
    assert five == ["Overview", "Beds", "Look back", "Plan", "Review"]


def test_review_keeps_its_place_on_a_phone_when_an_app_has_many_screens() -> None:
    """Four others fit beside it. The rest are behind Menu there, and still down the side."""
    many = [{"name": name, "title": name} for name in ("a", "b", "c", "d", "e")]
    pack = json.dumps({**NO_PLACES, "screens": many})
    call = f"(({{ without, spots }}) => without(spots({pack}, true)))"
    views = json.dumps((WEB / "views.ts").as_uri())
    assert [one["title"] for one in run(f"{call}(await import({views}))")] == ["d", "e"]
    assert run(f"{call}(await import({views}))".replace(pack, json.dumps(FULL))) == []
    assert ".five .review, .rest .extra { display: none; }" in STYLES
    assert ".rest .review, .five .extra { display: none; }" in STYLES


def test_who_can_only_look_has_nothing_to_do_and_adds_no_file() -> None:
    assert set(places(FULL)) - set(places(FULL, owner=False)) == {"Review", "Add a list"}


def test_a_pack_that_names_no_places_loses_nothing() -> None:
    found = places(NO_PLACES)
    assert list(found)[:5] == ["Overview", "Beds", "Season", "Pond", "Review"]
    assert "Look back" not in found and "Plan" not in found
    assert places(NO_APP) == {
        "Review": ["Review"],
        "Settings": ["Notes", "Model", "People and permissions"],
    }


@pytest.mark.parametrize(
    ("name", "pick", "title", "place"),
    [
        (None, None, "Overview", "overview"),
        ("review", None, "Review", "review"),  # as the address has always said
        ("season", None, "A season", "back"),
        ("season", "2026.grown.x", "A season", "back"),
        ("season", "next", "Next season", "plan"),
        ("season", "2026.next.x", "Next season", "plan"),
        ("season", "2026.gone.x", "A season", "back"),
        ("plots", None, "Plots", "settings"),
        ("many", None, "Many plots", "settings"),
        ("notes", None, "Rules and notes", "settings"),  # they had a page each
        ("look:2026", None, "Garden agent", ""),
        ("gone", None, "Overview", "overview"),  # an old bookmark opens the first
    ],
)
def test_an_address_opens_the_right_place(
    name: str | None, pick: str | None, title: str, place: str
) -> None:
    given = f"{json.dumps(FULL)}, {json.dumps(name)}, {json.dumps(pick)}"
    found = run(f"viewOf({given}, true)")
    assert (found["title"], found["place"]) == (title, place)


def test_an_address_that_nothing_leads_to_still_opens() -> None:
    found = run(f"viewOf({json.dumps(FULL)}, 'review', null, false)")
    assert (found["name"], found["place"]) == ("review", "")
    assert run(f"viewOf({json.dumps(NO_APP)}, 'gone', null, false)")["title"] == "Notes"


def test_the_page_says_where_a_person_is_and_what_waits() -> None:
    letter = (WEB / "Letter.tsx").read_text()
    assert "{session && member && all.length > 0 && (\n          <Nav " in PAGE
    assert "<Tabs spot={spot} open={view} to={way} />" in PAGE
    assert "spot.views.filter(({ within }) => within === null)" in NAV
    assert "one.name === (open.within ?? open.name)" in NAV
    assert NAV.count('? "page" : undefined}') == 2  # the place, and the tab in it
    assert "id === REVIEW && waiting !== null && waiting > 0" in NAV  # never 0 before it is known
    assert '<span className="heard"> waiting</span>' in NAV
    for name in ("REVIEW", "TAUGHT", "MODEL", "LIMITS", "FILES"):
        assert f"open === {name} ?" in letter, name
    moved = re.search(r"MOVED: Record<string, string> = \{(.*?)\}", PAGE)
    assert moved is not None
    assert re.findall(r"(\w+):", moved[1]) == ["Ask", "Review", "Memory", "Agent"]


def test_nothing_that_sticks_to_the_window_is_under_the_places() -> None:
    """The row along the bottom of a phone covers what is at the bottom of the window."""
    bottoms = re.findall(r"position: sticky;[^}]*?bottom: ([^;]+);", STYLES)
    assert set(bottoms) <= {"var(--under)"}
    # The chat covers the places too where it lies over the page, and only there.
    assert "  .talk { position: fixed; z-index: 30; inset: 0 0 0 auto;" in STYLES
    assert "bottom: calc(var(--under) + 16px)" in STYLES  # the message with Undo
    assert ".page { min-width: 0; padding-bottom: calc(var(--under) + 64px); }" in STYLES
    whole = re.findall(r"100vw[^;]*", STYLES.split(":root { --beside: 216px; }")[1])
    assert all("--beside" in one or "- 16px" in one or "- 32px" in one for one in whole), whole
    height = re.search(r"--under: (\d+)px; \}\n  html", STYLES)
    assert height is not None and int(height[1]) >= 44
