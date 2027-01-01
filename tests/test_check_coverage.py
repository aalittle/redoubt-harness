"""The test coverage check, run for real on a small package with its own count and limit."""

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_coverage.py"
SETTINGS = """
[tool.coverage.run]
source = ["small"]
parallel = true
[tool.coverage.report]
include = ["small/*"]
fail_under = 80
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Ten lines, of which running it runs eight."""
    (tmp_path / "small").mkdir()
    (tmp_path / "small" / "main.py").write_text("a = 1\n" * 7 + "if not a:\n    b = 1\n    c = 1\n")
    (tmp_path / "scripts").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts")
    (tmp_path / "pyproject.toml").write_text(SETTINGS)
    return tmp_path


def run(project: Path, *command: str, **settings: str) -> subprocess.CompletedProcess[str]:
    # Without the settings of the run that these tests are themselves in. GitHub's has two workers.
    env = {k: v for k, v in os.environ.items() if not k.startswith(("COVERAGE_", "PYTEST_"))}
    env |= {"GITHUB_STEP_SUMMARY": str(project / "summary.md")} | settings
    return subprocess.run(
        [sys.executable, *command],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def check(project: Path) -> subprocess.CompletedProcess[str]:
    return run(project, "scripts/check_coverage.py")


def count(project: Path) -> None:
    done = run(project, "-m", "coverage", "run", "small/main.py")
    assert done.returncode == 0, done.stderr


def test_exactly_the_limit_passes(project: Path) -> None:
    count(project)
    done = check(project)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "80.0% of the Python. The limit is 80%." in done.stdout
    assert "80.0% of the Python" in (project / "summary.md").read_text()


def test_under_the_limit_fails_and_names_the_file(project: Path) -> None:
    (project / "small" / "untested.py").write_text(
        "a = 1\n"
    )  # no test opens it, and it still counts
    count(project)
    done = check(project)
    assert done.returncode == 1
    assert "72.7% of the Python" in done.stdout
    assert "small/untested.py" in done.stdout
    assert "Add tests" in done.stdout


def test_no_count_at_all_fails(project: Path) -> None:
    done = check(project)
    assert done.returncode == 1
    assert "left no count" in done.stderr


def test_the_harness_run_keeps_its_count(project: Path) -> None:
    """What `scripts/test_harness.py` runs, on the small package."""
    (project / "test_small.py").write_text("def test_it():\n    import small.main\n")
    spec = importlib.util.spec_from_file_location(
        "the_harness_run", SCRIPT.parent / "test_harness.py"
    )
    assert spec and spec.loader
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    command = script.RUN.replace(script.APP, "no_such_app")
    done = run(project, "-c", command, "-q", COVERAGE_FILE=str(project / ".coverage"))
    assert done.returncode == 0, done.stdout + done.stderr
    assert "80.0% of the Python" in check(project).stdout
