"""Which point of a chart a pointer or a key is on. This runs web/src/pointed.ts as it is, as
test_what_if.py does for the sliders."""

import json
import subprocess
from pathlib import Path
from typing import Any

import nodejs_wheel

SOURCE = Path(__file__).resolve().parents[1] / "web" / "src" / "pointed.ts"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"


def run(expression: str) -> Any:
    script = (
        f"import {{ inside, nearest, moved }} from {json.dumps(SOURCE.as_uri())};"
        f"console.log(JSON.stringify({expression}));"
    )
    done = subprocess.run(
        [NODE, "--experimental-strip-types", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def test_a_pointer_finds_the_nearest_of_13_months() -> None:
    assert run("[0, 0.04, 0.05, 0.5, 0.95, 0.96, 1].map((x) => nearest(x, 13))") == [
        *(0, 0, 1, 6, 11, 12, 12)
    ]


def test_a_pointer_just_outside_the_chart_stays_on_its_ends() -> None:
    assert run("[nearest(-0.1, 13), nearest(1.1, 13)]") == [0, 12]


def test_a_chart_of_one_point_has_only_that_one() -> None:
    assert run("[nearest(0.9, 1), moved('ArrowLeft', 0, 1), moved('ArrowRight', 0, 1)]") == [0] * 3


def test_all_of_a_column_belongs_to_its_point() -> None:
    assert run("[-0.1, 0, 0.08, 0.09, 0.5, 0.99, 1].map((x) => inside(x, 12))") == [
        *(0, 0, 0, 1, 6, 11, 11)
    ]


def test_keys_move_as_on_a_slider_and_stop_at_the_ends() -> None:
    keys = ["ArrowLeft", "ArrowDown", "ArrowRight", "ArrowUp", "Home", "End"]
    assert run(f"{keys}.map((key) => moved(key, 5, 13))") == [4, 4, 6, 6, 0, 12]
    assert run("[moved('ArrowLeft', 0, 13), moved('ArrowRight', 12, 13)]") == [0, 12]


def test_other_keys_are_left_to_the_browser() -> None:
    assert run("['Tab', 'Enter', ' ', 'PageDown', 'a'].map((k) => moved(k, 5, 13))") == [None] * 5
