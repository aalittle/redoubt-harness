"""Which rows stay ticked while a change is checked. Runs web/src/ticks.ts as it is."""

import json
import subprocess
from pathlib import Path

import nodejs_wheel

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
SOURCE = WEB / "ticks.ts"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"

ALL = "const all = [{value: 'a', ticked: true}, {value: 'b', ticked: true}];"
NONE = "const none = [{value: 'a', ticked: false}, {value: 'b', ticked: false}];"


def on(ticks: str, rows: str) -> list[str]:
    """The rows that are ticked."""
    script = (
        f"import {{ first, isOn, moved, set }} from {json.dumps(SOURCE.as_uri())}; {ALL} {NONE}"
        f"const ticks = {ticks}; const rows = {rows};"
        "console.log(JSON.stringify(rows.filter((row) => isOn(ticks, row)).map((r) => r.value)));"
    )
    done = subprocess.run(
        [NODE, "--experimental-strip-types", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def test_rows_start_as_the_pack_ticks_them() -> None:
    assert on("first('x', all)", "all") == ["a", "b"]
    assert on("first('x', none)", "none") == []


def test_an_unticked_row_stays_unticked_when_a_list_is_set_to_something_else() -> None:
    assert on("moved(set(first('x', all), ['a'], false), 'y', all)", "all") == ["b"]


def test_a_ticked_row_stays_ticked_where_the_pack_ticks_none() -> None:
    assert on("moved(set(first('x', none), ['b'], true), 'y', none)", "none") == ["b"]


def test_a_row_that_left_the_list_comes_back_as_the_person_left_it() -> None:
    away = "moved(set(first('x', all), ['a'], false), 'y', [all[1]])"
    assert on(away, "[all[1]]") == ["b"]
    assert on(f"moved({away}, 'x', all)", "all") == ["b"]


def test_rows_that_another_list_brings_start_as_the_pack_ticks_them() -> None:
    more = "[...all, {value: 'c', ticked: true}, {value: 'd', ticked: false}]"
    assert on(f"moved(set(first('x', all), ['a'], false), 'y', {more})", more) == ["b", "c"]


def test_a_row_that_changed_since_it_was_listed_is_not_ticked() -> None:
    """The rows were read again and the lists were not touched. The pack would tick this one."""
    assert on("first('x', all)", "[all[0], {value: 'b, filed since', ticked: true}]") == ["a"]


def test_the_page_starts_again_only_for_a_change_that_was_typed() -> None:
    """With `key={pick}`, every list that was set to something else made a new one of these."""
    figures = (WEB / "Figures.tsx").read_text()
    check = figures[figures.index("<Check\n") :]
    assert check[: check.index("/>")].count("key=") == 1
    assert "key={begun}" in check[: check.index("/>")]
    assert figures.count("setBegun(") == 1
    assert "void load(next, true);" in figures
