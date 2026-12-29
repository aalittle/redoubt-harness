"""What is typed into a balance, and what is sent of it. Runs web/src/held.ts as it is."""

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import nodejs_wheel
import pytest

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
SOURCE = WEB / "held.ts"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"


def row(name: str, size: float | None, before: float | None = None, source: str = "") -> Any:
    return dict(name=name, size=size, before=before, source=source, value="", gap="")


BLOCK: dict[str, Any] = {
    "sides": [
        {"key": "own", "rows": [row("Home", 540000, 525000, "Your estimate"), row("Boat", None)]},
        {"key": "owe", "rows": [row("Mortgage", 268400.5), row("Car loan", 0)]},
    ],
    "values": {"year": "2026", "was": "some-id"},
}


def run(expression: str) -> Any:
    script = (
        f"import * as held from {json.dumps(SOURCE.as_uri())};"
        f"const block = {json.dumps(BLOCK)}; const lines = held.first(block);"
        f"console.log(JSON.stringify({expression}));"
    )
    done = subprocess.run(
        [NODE, "--experimental-strip-types", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def test_a_line_with_no_amount_is_not_sent_and_zero_is_an_amount() -> None:
    assert run("held.values(block, lines)") == {
        "year": "2026",
        "was": "some-id",
        "rows": "own\tHome\t540000\tYour estimate\nowe\tMortgage\t268400.5\t\nowe\tCar loan\t0\t",
    }


def test_a_line_that_was_added_is_sent_without_the_tabs_and_lines_in_its_name() -> None:
    new = "{...held.added('own'), name: ' Tax\\tfree\\nsavings ', size: '12'}"
    assert run(f"held.values(block, [{new}]).rows") == "own\tTax free savings\t12\t"


@pytest.mark.parametrize(
    ("text", "kept", "shown"),
    [
        ("$540,000", "540000", "540,000"),
        ("1234.5", "1234.5", "1,234.5"),
        ("", "", ""),
        ("1.2.3", "1.2.3", "1.2.3"),  # no amount: it stays to be seen, and the form refuses it
    ],
)
def test_what_is_typed_is_read_as_it_looks(text: str, kept: str, shown: str) -> None:
    assert run(f"held.typed({json.dumps(text)})") == kept
    assert run(f"held.read({json.dumps(kept)})") == shown


def test_typing_takes_the_place_of_an_amount() -> None:
    """72,300 became 7230080000 when 80000 was typed after a Tab. A field that keeps its text can
    select it at once. This one loses its commas first, which drops a selection made before."""
    balance, planner, goals = (
        (WEB / name).read_text() for name in ("Balance.tsx", "Planner.tsx", "Goals.tsx")
    )
    fields = re.findall(
        r"<input\b(?:(?!/>).)*inputMode=\"decimal\".*?/>", balance + goals, re.DOTALL
    )
    assert len(fields) == 3
    for field in fields:
        if "read(line.size)" not in field:
            assert "onFocus={(event) => event.target.select()}" in field
            continue
        focus = field[field.index("onFocus=") : field.index("onBlur=")]
        assert "typing.current = event.target;" in focus and "setLast(at);" in focus
        assert "typing.current = null;" in field[field.index("onBlur=") :]
        assert ".select()" not in field
    assert re.search(
        r"useEffect\(\(\) => \{\s+typing\.current\?\.select\(\);\s+\}, \[last\]\);", balance
    )
    assert planner.count('inputMode="decimal"') == 1  # every amount of a plan is this one field
    assert re.search(
        r"useEffect\(\(\) => \{\s+if \(typing\) field\.current\?\.select\(\);\s+\}, \[typing\]\);",
        planner,
    )


def test_differences_are_shown_in_money_or_in_percent() -> None:
    """One switch for both lists, and only where there is a period to compare with. This only sees
    that the code is there."""
    page, blocks = ((WEB / name).read_text() for name in ("Balance.tsx", "Figures.tsx"))
    assert re.search(r"\{block\.before && \(\s+<Switch", page)
    assert "{percent ? row.gap_percent : row.gap}" in page
    assert "{percent ? side.gap_percent : side.gap}" in page
    # Balanced is drawn anew for each year and each save, so the choice is kept above it.
    assert "useState(false); // here, so that it stays when another period is shown" in blocks
    assert "percent={percent}" in blocks and "onPercent={setPercent}" in blocks
