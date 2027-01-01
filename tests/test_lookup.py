"""What the search in the bar finds, and in which order. Runs web/src/lookup.ts as it is."""

import json
import subprocess
from pathlib import Path
from typing import Any

import nodejs_wheel

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"

PAGES = [
    ("Overview", "Home"),
    ("Work list", "Home"),
    ("Costs", "Home"),
    ("People and permissions", "Home, Settings"),
    ("Overview", "Allotment"),
    ("Crème beds", "Allotment"),
    ("Coworking", "Allotment"),
]


def run(script: str) -> Any:
    source = f"import {{ counted, find, opens }} from {json.dumps((WEB / 'lookup.ts').as_uri())};"
    hits = [{"name": name, "where": where} for name, where in PAGES]
    done = subprocess.run(
        [
            *(NODE, "--experimental-strip-types", "--input-type=module", "-e"),
            f"{source} const all = {json.dumps(hits)}; console.log(JSON.stringify({script}));",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def found(typed: str) -> list[tuple[str, str]]:
    script = f"find(all, {json.dumps(typed)}).map((hit) => [hit.name, hit.where])"
    return [(name, where) for name, where in run(script)]


def test_nothing_typed_shows_all_in_their_order() -> None:
    assert found("") == found("  ") == PAGES


def test_every_word_has_to_be_there() -> None:
    assert found("allot over") == [("Overview", "Allotment")]
    assert found("over nothing") == []


def test_capitals_and_accents_do_not_matter() -> None:
    assert found("CREME") == found("crème") == [("Crème beds", "Allotment")]


def test_the_start_of_a_name_comes_before_its_middle() -> None:
    assert [name for name, _ in found("work")] == ["Work list", "Coworking"]
    assert [name for name, _ in found("perm")] == ["People and permissions"]


def test_equal_ones_keep_their_order() -> None:
    assert found("overview") == [("Overview", "Home"), ("Overview", "Allotment")]


def test_a_sign_in_what_was_typed_is_only_a_sign() -> None:
    assert found(".*") == found("(") == []


def test_how_many_there_are_is_said() -> None:
    assert run("[0, 1, 2].map(counted)") == ["Nothing found.", "1 found.", "2 found."]


def test_command_on_a_mac_and_control_elsewhere() -> None:
    def opens(mac: bool, **held: Any) -> bool:
        keys = {"metaKey": False, "ctrlKey": False, "altKey": False, "shiftKey": False}
        event = {"key": "k"} | keys | held
        return run(f"opens({json.dumps(event)}, {json.dumps(mac)})")

    assert opens(True, metaKey=True)
    assert opens(False, ctrlKey=True)
    assert not opens(True, ctrlKey=True)  # it cuts the rest of a line there
    assert not opens(False, metaKey=True)
    assert not opens(False)  # one letter is no shortcut
    assert not opens(False, ctrlKey=True, shiftKey=True)
    assert not opens(False, ctrlKey=True, key="j")
