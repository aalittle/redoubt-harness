"""An answer's rows in words, with amounts in their unit. Runs web/src/cells.ts as it is."""

import json
import subprocess
from dataclasses import asdict
from pathlib import Path

import nodejs_wheel
import pytest

from redoubt.surface import ColumnName, PackSurface

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"

NAMES = {"dug": ColumnName("Dug on"), "cost": ColumnName("Cost", "£")}


def run(call: str) -> str:
    names = json.dumps({name: asdict(column) for name, column in NAMES.items()})
    page = json.dumps((WEB / "cells.ts").as_uri())
    source = f"import {{ called, headed, holds, written }} from {page};"
    done = subprocess.run(
        [
            *(NODE, "--experimental-strip-types", "--input-type=module", "-e"),
            f"{source} const names = {names}; console.log(JSON.stringify({call}));",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def test_a_column_has_the_pack_s_name_or_its_own() -> None:
    assert run("headed(names, 'dug')") == "Dug on"
    assert run("headed(names, 'seeds')") == "seeds"
    assert run("headed(names, 'seeds_left_over')") == "seeds left over"
    assert run("called(names, 'seeds_left_over')") == "Seeds left over"
    assert run("headed(names, 'constructor')") == "constructor"  # every object has one


def test_a_part_of_a_question_is_in_words() -> None:
    days = "2026-10-26 to 2026-11-01 (from 'last week')"
    assert (
        run(f'holds(names, "days", "{days}")') == "Oct 26, 2026 to Nov 1, 2026 (from 'last week')"
    )
    assert run("holds(names, 'cost', 'over 19.99')") == "over £19.99"
    assert run("holds(names, 'months', '2026-10')") == "October 2026"
    assert run("holds(names, 'n', '20')") == "20"
    # The code's own name is for the terminal. What it means is for the page.
    assert run("holds(names, 'kind', 'top_n (the top few, by money)')") == "the top few, by money"
    assert run("holds(names, 'kind', 'spending (net)')") == "spending (net)"


@pytest.mark.parametrize(
    ("column", "text", "shown"),
    [
        ("cost", "512.74", "£512.74"),
        ("cost", "-1234567.50", "-£1,234,567.50"),
        ("cost", "0.00", "£0.00"),
        ("cost", "12", "12"),  # a count that a query gave this name is no amount
        ("cost", "2026-12-01", "Dec 1, 2026"),
        ("seeds", "2026-12-01", "Dec 1, 2026"),
        ("seeds", "2026-12", "December 2026"),
        ("cost", "", ""),
        ("dug", "512.74", "512.74"),  # no unit
        ("seeds", "512.74", "512.74"),  # not named
    ],
)
def test_only_an_amount_gets_a_unit(column: str, text: str, shown: str) -> None:
    assert run(f"written(names, {json.dumps(column)}, {json.dumps(text)})") == shown


def test_the_harness_names_no_column() -> None:
    assert PackSurface().columns == {}


def test_both_places_that_show_rows_use_the_names() -> None:
    """Where a model wrote the SQL, a column can be named after what it isn't. So no unit there."""
    figures, ask = ((WEB / f"{name}.tsx").read_text() for name in ("Figures", "Ask"))
    rows = figures.split("export function Rows(")[1]
    assert "headed(names, name)" in rows and "written(names, name, asText(row[at]))" in rows
    assert ask.count("headed(names, column)") == 1
    assert "written(fields.length > 0 ? names : {}," in ask
