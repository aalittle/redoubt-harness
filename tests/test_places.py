"""What the page's address says, and when. Runs web/src/places.ts as it is, in a made-up window."""

import json
import subprocess
from pathlib import Path
from typing import Any

import nodejs_wheel
import pytest

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"

# `went` holds each step that Back can take back. Saying more about a place is not one.
WINDOW = """
const said = [], went = [];
const location = {
  at: "",
  get hash() { return this.at; },
  set hash(to) { this.at = to; went.push(to); },
};
globalThis.History = class { replaceState(state, title, to) { location.at = to; } };
globalThis.window = { location, history: new History() };
const beds = (pick, asked = null) => ({ screen: "Letter", part: "beds", asked, pick });
"""


def run(script: str) -> list[Any]:
    """What `script` puts in `said`, and the steps it made."""
    names = "address, belongs, found, keep, read, remark, sent, step"
    source = f"import {{ {names} }} from {json.dumps((WEB / 'places.ts').as_uri())}; {WINDOW}"
    done = subprocess.run(
        [
            *(NODE, "--experimental-strip-types", "--input-type=module", "-e"),
            f"{source} {script}; console.log(JSON.stringify([said, went]));",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def test_the_address_follows_the_lists_without_a_step_for_each() -> None:
    script = "step(beds(null)); keep(beds('may.all')); said.push(read().pick, location.hash)"
    assert run(script) == [["may.all", "#/Letter/beds//may.all"], ["#/Letter/beds"]]


def test_a_question_beside_the_page_stays_in_the_address() -> None:
    script = "step(beds(null, 'q.1')); keep(beds('may')); said.push(read())"
    said = run(script)
    assert said == [
        [{"screen": "Letter", "part": "beds", "asked": "q.1", "pick": "may"}],
        ["#/Letter/beds/q.1"],
    ]


def test_a_view_that_answers_late_does_not_write_over_the_one_that_is_open() -> None:
    script = "step({ ...beds(null), part: 'review' }); keep(beds('may')); said.push(location.hash)"
    assert run(script) == [["#/Letter/review"], ["#/Letter/review"]]


def test_the_first_view_can_say_it_where_the_address_is_empty() -> None:
    assert run(
        "keep(beds(null)); said.push(location.hash); keep(beds('may')); said.push(location.hash)"
    ) == [
        ["", "#/Letter/beds//may"],
        [],
    ]


def test_the_page_s_own_steps_do_not_start_the_open_view_again() -> None:
    script = "step(beds(null)); said.push(sent()); keep(beds('may')); said.push(sent())"
    assert run(script) == [[False, False], ["#/Letter/beds"]]


def test_the_view_s_own_link_starts_it_again() -> None:
    """The bar's link has no pick. Only the address says that something was set."""
    link = "location.at = address(beds(null))"
    script = f"step(beds(null)); keep(beds('may')); {link}; said.push(sent(), sent(), read().pick)"
    assert run(script) == [[True, False, None], ["#/Letter/beds"]]


ALEX, SAM = "aaaaaaaa-1", "bbbbbbbb-2"
# Alex sets the lists of two views, and `back` goes to each of them later.
CHOSEN = f"""
belongs("{ALEX}"); step(beds(null)); keep(beds("may")); const first = location.hash;
step({{ ...beds(null, "q.1"), part: "sheds" }}); const second = location.hash;
const back = () => [second, first].map((one) => {{
  location.at = one; sent();
  const now = found();
  return [now.asked ?? now.pick, location.hash];
}});
"""


def test_what_a_person_chose_has_their_name_on_it() -> None:
    assert run(f"{CHOSEN} said.push(first, second, address(beds(null)))")[0] == [
        "#/Letter/beds//may/aaaaaaaa",
        "#/Letter/sheds/q.1//aaaaaaaa",
        "#/Letter/beds",
    ]


def test_back_does_not_open_what_the_last_person_chose() -> None:
    """The view they were on, and each one before it, opens as it starts."""
    assert run(f"{CHOSEN} said.push(belongs('{SAM}'), back())")[0] == [
        {"screen": "Letter", "part": "sheds", "asked": None, "pick": None},
        [[None, "#/Letter/sheds"], [None, "#/Letter/beds"]],
    ]


@pytest.mark.parametrize("reloaded_as", [[ALEX, SAM], [SAM]])
def test_a_reload_before_or_after_the_switch_changes_nothing(reloaded_as: list[str]) -> None:
    """All that a page remembers is gone then. The address is not."""
    after = "".join(f"belongs('{one}');" for one in reloaded_as)
    script = (
        f"{CHOSEN} location.at = second;"
        f" const again = await import({json.dumps((WEB / 'places.ts').as_uri() + '?again')});"
        f" {after.replace('belongs', 'again.belongs')}"
        " for (const one of [second, first]) { location.at = one;"
        " const now = again.found(); said.push(now.asked, now.pick, location.hash); }"
    )
    assert run(script)[0] == [
        *(None, None, "#/Letter/sheds"),
        *(None, None, "#/Letter/beds"),
    ]


def test_the_same_person_finds_what_they_chose_also_after_someone_else() -> None:
    assert run(f"{CHOSEN} said.push(back().map(([it]) => it))")[0] == [["q.1", "may"]]
    there_and_back = f"belongs('{SAM}'); belongs('{ALEX}');"
    assert run(f"{CHOSEN} {there_and_back} said.push(back().map(([it]) => it))")[0] == [
        ["q.1", "may"]
    ]


def test_an_address_with_nobody_s_name_is_the_person_s_who_opens_it() -> None:
    script = (
        f"location.at = '#/Letter/beds//may'; said.push(found().pick, belongs('{ALEX}'));"
        " said.push(location.hash);"
        f" const at = location.hash; belongs('{SAM}'); location.at = at; said.push(found().pick)"
    )
    assert run(script)[0] == ["may", None, "#/Letter/beds//may/aaaaaaaa", None]


def test_every_switch_says_who_it_is_before_the_views_start_again() -> None:
    """Also one that was made in another tab, which the page learns when it reads the session."""
    page = (WEB / "app" / "page.tsx").read_text()
    load = page.split("const load = useCallback(")[1].split("}, []);")[0]
    assert load.index("settle(now.member?.id ?? null);") < load.index("setSession(now);")
    become = page.split("const become =")[1].split("useEffect(")[0]
    assert become.index("settle(id);") < become.index("setSwitches(")


def test_back_starts_the_view_again_also_when_the_address_was_changed() -> None:
    """`found` writes the address, so whether it was a link or Back is asked before."""
    hook = (WEB / "usePlace.ts").read_text()
    assert hook.index("const turned = sent();") < hook.index("const now = found();")


def test_the_way_back_stays_when_the_lists_are_set_to_something_else() -> None:
    """It is found by the address, and that follows the lists now."""
    page = (WEB / "app" / "page.tsx").read_text()
    assert "const arrived = trip !== null && (here === trip.to || here === trip.now);" in page
    assert "back={arrived ?" in page and "onPick={settled}" in page


def test_a_change_that_is_being_checked_is_not_in_the_address() -> None:
    """A reload in the middle of one goes back to the rows, not to the change."""
    figures = (WEB / "Figures.tsx").read_text()
    assert "if (shown && !checking) onPick(pick);" in figures
    # And a step that belongs in another place, which has nothing to check.
    assert "return onPick(next);" in figures and figures.count("onPick(") == 2
