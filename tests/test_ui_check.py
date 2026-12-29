"""The script that checks what the page's source shows (`.claude/rules/web-ui.md`), run for real."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "ui_check.py"
BASELINE = REPO / "scripts" / "ui_baseline.json"

CSS = ":root { --ink: #111; --paper: #fff; }\np { color: var(--ink); font-size: 16px; }\n"
PAGE = "document.title = view;\n<button aria-disabled={busy} onClick={save}>Save</button>\n"


def run(folder: Path, *args: str) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, str(SCRIPT), str(folder), *args]
    return subprocess.run(command, capture_output=True, text=True, check=False)


def failures(done: subprocess.CompletedProcess[str]) -> list[str]:
    return [line for line in done.stdout.splitlines() if line.startswith("FAIL")]


@pytest.fixture
def page(tmp_path: Path) -> Path:
    """A small page that passes every check."""
    (tmp_path / "a.css").write_text(CSS)
    (tmp_path / "a.tsx").write_text(PAGE)
    return tmp_path


def test_a_good_page_passes(page: Path) -> None:
    done = run(page, "--pairs", "ink/paper")
    assert (done.returncode, failures(done)) == (0, [])


@pytest.mark.parametrize(
    ("file", "added", "name"),
    [
        ("a.css", "b { color: #f00; }", "raw colors outside variables"),
        ("a.css", "b { transition: all 0.1s; }", "transition: all"),
        ("a.css", "b { transition: opacity 0.2s 0.5s, width 0.7s ease; }", "motion longer"),
        ("a.css", "b { animation: open 301ms cubic-bezier(0.3, 0, 0.2, 1); }", "motion longer"),
        ("a.css", ":root { --moment-month: 0.9s; }", "motion longer"),
        ("a.tsx", "row.animate(steps, { duration: 400 });", "motion longer"),
        ("a.css", "".join(f"b {{ font-size: {n}px; }}\n" for n in range(20, 28)), "text sizes"),
        ("a.tsx", "<button disabled={busy}>Save</button>", "disables itself while saving"),
        ("a.tsx", "<div onClick={() => { go({ a: 1 }); }}>x</div>", "click handler on a div"),
        ("a.tsx", "<p tabIndex={2}>x</p>", "positive tabindex"),
        ("a.tsx", 'if (window.confirm("Sure?")) go();', "browser dialogs"),
        ("a.tsx", '<meta content="user-scalable=no" />', "zoom blocked"),
    ],
)
def test_each_fault_is_found_and_nothing_else(page: Path, file: str, added: str, name: str) -> None:
    with (page / file).open("a") as out:
        out.write(added + "\n")
    done = run(page)
    assert done.returncode == 1
    (found,) = failures(done)
    assert name in found


@pytest.mark.parametrize(
    "motion",
    [
        "b { transition: opacity 0.3s 1s cubic-bezier(0.3, 0, 0.2, 1), color 250ms; }",
        "b { animation: turn 2s linear infinite; }",  # it says that something is under way
        ":root { --moment-month: 800ms; }\nb { animation: close var(--moment-month) ease; }",
    ],
)
def test_motion_within_its_limit_passes(page: Path, motion: str) -> None:
    with (page / "a.css").open("a") as out:
        out.write(motion + "\n")
    assert failures(run(page)) == []


def test_a_page_with_one_title_for_every_view_fails(page: Path) -> None:
    (page / "a.tsx").write_text(PAGE.replace("document.title = view;", ""))
    (found,) = failures(run(page))
    assert "share one browser title" in found


def test_weak_contrast_fails(page: Path) -> None:
    (page / "a.css").write_text(CSS.replace("#111", "#999"))
    (found,) = failures(run(page, "--pairs", "ink/paper"))
    assert "2.85" in found


def test_a_baseline_allows_what_was_there_and_nothing_more(page: Path) -> None:
    kept = page / "kept.json"
    with (page / "a.css").open("a") as out:
        out.write("b { color: #f00; }\n")
    run(page, "--write-baseline", str(kept))
    assert json.loads(kept.read_text())["raw colors outside variables"] == 1
    assert run(page, "--baseline", str(kept)).returncode == 0
    with (page / "a.css").open("a") as out:
        out.write("i { color: #0f0; }\n")
    assert run(page, "--baseline", str(kept)).returncode == 1


def test_a_folder_with_no_page_is_an_error(tmp_path: Path) -> None:
    assert run(tmp_path).returncode == 2


def test_this_page_is_no_worse_than_its_baseline() -> None:
    done = run(REPO / "web" / "src", "--baseline", str(BASELINE))
    assert failures(done) == []
