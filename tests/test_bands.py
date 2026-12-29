"""Where the bands of a flow go. Runs web/src/bands.ts as it is, as test_pointed.py does."""

import json
import subprocess
from itertools import pairwise
from pathlib import Path
from typing import Any

import nodejs_wheel
import pytest

SOURCE = Path(__file__).resolve().parents[1] / "web" / "src" / "bands.ts"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"


def part(label: str, size: float) -> dict[str, Any]:
    return {"label": label, "size": size, "value": f"${size}"}


def branch(label: str, *sizes: float, rest: bool = False) -> dict[str, Any]:
    parts = [] if rest else [part(f"{label} {n}", size) for n, size in enumerate(sizes)]
    return {**part(label, sum(sizes)), "parts": parts, "rest": rest}


def drawing(branches: list[dict[str, Any]], whole: float, deep: bool = True) -> Any:
    script = (
        f"import {{ drawing }} from {json.dumps(SOURCE.as_uri())};"
        f"console.log(JSON.stringify(drawing(...{json.dumps([branches, whole, deep])})));"
    )
    done = subprocess.run(
        [NODE, "--experimental-strip-types", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


YEAR = [branch("Home", 600, 200), branch("Food", 100), branch("Left over", 100, rest=True)]


def test_each_band_is_as_thick_as_its_amount() -> None:
    whole, *posts = drawing(YEAR, 1000)["posts"]
    each = [post["height"] / whole["height"] for post in posts]
    assert each == pytest.approx([0.8, 0.6, 0.2, 0.1, 0.1, 0.1])


@pytest.mark.parametrize("deep", [True, False])
def test_names_never_lie_on_each_other_even_beside_thin_bands(deep: bool) -> None:
    thin = [branch(f"Thin {n}", *([1] * 6)) for n in range(7)]
    drawn = drawing([branch("Home", 9000), *thin], 9042, deep)
    for tags, room in ((drawn["tags"], 46), (drawn["ends"], 23)):
        tops = [tag["top"] for tag in tags]
        assert all(b - a >= room - 0.01 for a, b in pairwise(tops))
        assert all(0 <= top <= drawn["height"] for top in tops)


def test_a_narrow_page_gets_the_branches_without_their_parts() -> None:
    drawn = drawing(YEAR, 1000, deep=False)
    assert [tag["label"] for tag in drawn["tags"]] == ["Home", "Food", "Left over"]
    assert drawn["ends"] == [] and len(drawn["bands"]) == 3


def test_what_is_left_over_has_its_own_colour_and_no_parts() -> None:
    drawn = drawing(YEAR, 1000)
    assert drawn["bands"][-1]["colour"] == "rest"
    assert [tag["label"] for tag in drawn["ends"]] == ["Home 0", "Home 1", "Food 0"]


def test_nothing_at_all_draws_without_an_error() -> None:
    assert drawing([], 0)["bands"] == []
