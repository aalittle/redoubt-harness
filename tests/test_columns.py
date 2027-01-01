"""How tall the columns of a `Past` are, and where its line stands. Runs web/src/columns.ts as it
is."""

import json
import subprocess
from pathlib import Path
from typing import Any

import nodejs_wheel
import pytest

SOURCE = Path(__file__).resolve().parents[1] / "web" / "src" / "columns.ts"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"
TEXT = 18  # px, one amount


def step(
    size: float, line: float | None = None, under: float = 0, above: float = 0, named: bool = False
) -> dict[str, Any]:
    return {
        "size": size,
        "above": above,
        "under": under,
        "under_value": f"{under}" if under else "",
        "line": line,
        "line_over": f"{line}" if named else "",
    }


def placed(*steps: dict[str, Any]) -> Any:
    script = (
        f"import {{ placed }} from {json.dumps(SOURCE.as_uri())};"
        f"console.log(JSON.stringify(placed({json.dumps(steps)})));"
    )
    done = subprocess.run(
        [NODE, "--experimental-strip-types", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def test_all_of_it_is_on_one_scale() -> None:
    drawn = placed(step(200, 100, under=50), step(100, -25, under=25, above=100))
    one, two = drawn["each"]
    per = one["size"] / 200
    assert [one["under"], two["size"], two["above"], two["under"]] == pytest.approx(
        [50 * per, 100 * per, 100 * per, 25 * per]
    )
    assert one["line"] - drawn["zero"] == pytest.approx(100 * per)
    assert two["line"] - drawn["zero"] == pytest.approx(-25 * per)


def test_columns_alone_stand_on_the_bottom() -> None:
    drawn = placed(step(3), step(0), step(-2))
    assert drawn["zero"] == 0
    assert [one["size"] > 0 for one in drawn["each"]] == [True, False, False]
    assert all(one["line"] is None and one["over"] == 4 for one in drawn["each"])


@pytest.mark.parametrize("named", [False, True])
def test_the_line_never_crosses_an_amount_and_all_of_it_fits(named: bool) -> None:
    half = 9 if named else 1.5
    sizes = [(own, owe) for own in range(0, 101, 4) for owe in range(0, 101, 20)]
    drawn = placed(*(step(own, own - owe, under=owe, named=named) for own, owe in sizes))
    for one in drawn["each"]:
        top = drawn["zero"] + one["size"] + one["over"]  # where the amount over the column starts
        bottom = drawn["zero"] - one["under"] - one["below"]
        for low, high in ((top, top + TEXT), (bottom - TEXT, bottom)):
            assert one["line"] + half <= low or one["line"] - half >= high
            assert low >= 0 and high <= drawn["tall"]


def test_a_line_over_a_column_leaves_its_amount_room() -> None:
    each = placed(*(step(size, 100) for size in range(0, 130)))["each"]
    for one in each:
        low = one["size"] + one["over"]
        assert one["line"] + 1.5 <= low or one["line"] - 1.5 >= low + TEXT


def test_nothing_at_all_draws_without_an_error() -> None:
    assert placed()["each"] == []
    (one,) = placed(step(0, 0))["each"]
    assert one["size"] == one["line"] == 0
