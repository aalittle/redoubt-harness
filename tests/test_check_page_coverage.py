"""The page's coverage check, on counts with known answers. CI runs it on the real page as well."""

import runpy
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "check_page_coverage.py"
CHECK = runpy.run_path(str(SCRIPT))

Files = dict[str, tuple[list[int], list[int]]]


@pytest.fixture(autouse=True)
def summary(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Not the summary page of the run that these tests are in."""
    page = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(page))
    return page


def test_exactly_the_limit_passes(summary: Path, capsys: pytest.CaptureFixture[str]) -> None:
    files: Files = {"Ask.tsx": ([1, 2, 3], [1, 2, 3, 4]), "ask.ts": ([1], [1])}
    assert CHECK["report"](files, 80) == 0
    assert "80.0% of the page's code: 4 of 5 lines. The limit is 80%." in capsys.readouterr().out
    assert "80.0%" in summary.read_text()


def test_just_under_the_limit_fails_and_names_the_lines(capsys: pytest.CaptureFixture[str]) -> None:
    every = list(range(1, 10_001))
    missed = [7, 8, 9, 20, *range(8001, 9998)]
    files: Files = {"Ask.tsx": ([n for n in every if n not in missed], every), "ok.ts": ([1], [1])}
    assert CHECK["report"](files, 80) == 1
    said = capsys.readouterr().out
    assert "The tests run 79.9% of the page's code: 8000 of 10001 lines." in said
    assert "2001 of 10000   7-9, 20, 8001-9997" in said
    assert "ok.ts" not in said  # nothing is missing there
    assert "Add a test" in said


def test_counts_of_nothing_are_not_a_pass(capsys: pytest.CaptureFixture[str]) -> None:
    assert CHECK["report"]({}, 0) == 1
    assert "no file" in capsys.readouterr().err


def test_no_browser_fails_and_says_how_to_get_one(tmp_path: Path) -> None:
    command = [sys.executable, str(SCRIPT), str(tmp_path)]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    assert done.returncode == 1
    assert "playwright install --only-shell chromium" in done.stderr


def test_a_page_without_its_maps_fails(tmp_path: Path) -> None:
    (tmp_path / "scripts").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts")
    (tmp_path / "counts" / "browser").mkdir(parents=True)
    (tmp_path / "counts" / "browser" / "one.json").write_text("[]")
    command = [sys.executable, str(tmp_path / "scripts" / SCRIPT.name), str(tmp_path / "counts")]
    done = subprocess.run(command, capture_output=True, text=True, check=False)
    assert done.returncode == 1
    assert "web/build.py --maps" in done.stderr
