"""Dates in words. Runs web/src/dates.ts as it is."""

import json
import os
import subprocess
from pathlib import Path

import nodejs_wheel
import pytest

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"


def run(call: str, zone: str = "America/Halifax") -> str:
    source = (
        f"import {{ clock, dated, short, when }} from {json.dumps((WEB / 'dates.ts').as_uri())};"
    )
    done = subprocess.run(
        [
            *(NODE, "--experimental-strip-types", "--input-type=module", "-e"),
            f"{source} console.log(JSON.stringify({call}));",
        ],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "TZ": zone},
    )
    return " ".join(json.loads(done.stdout).split())  # a narrow space stands before PM


@pytest.mark.parametrize("zone", ["Pacific/Honolulu", "America/Halifax", "Pacific/Auckland"])
def test_a_day_is_the_same_day_everywhere(zone: str) -> None:
    assert run("dated('2026-12-27')", zone) == "Dec 27, 2026"
    assert run("dated('2026-12')", zone) == "December 2026"


@pytest.mark.parametrize("text", ["2026", "2026-13", "2026-02-30", "2026-12-27T10:00", "12.50", ""])
def test_what_is_no_day_stays_as_it_came(text: str) -> None:
    assert run(f"dated({json.dumps(text)})") == text


def test_a_moment_has_its_day_and_time() -> None:
    assert run("when('2026-12-28T01:50:22Z')") == "December 27, 2026, 9:50 PM"
    at = "new Date('2026-12-28T01:50:22Z')"
    assert (run(f"clock({at})"), run(f"short({at})")) == ("9:50 PM", "Dec 27")


def test_no_view_writes_a_date_or_a_time_its_own_way() -> None:
    for path in WEB.rglob("*.ts*"):
        if path.name != "dates.ts":
            assert not any(
                way in path.read_text() for way in ("toLocaleDateString", "toLocaleTimeString")
            ), path.name
