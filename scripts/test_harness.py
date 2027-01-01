"""Run the harness's own tests where no app is installed.

    uv run python scripts/test_harness.py [pytest options]

It builds the harness's package and installs it, with the locked versions of everything else, in an
environment of its own. The sample app is a package too, and is not in it. The tests
in tests/home_maintenance/ and tests/browser/ need the sample app and are left out.
See docs/adr/0105-harness-tests-need-no-real-app.md.

With COVERAGE_FILE set, as scripts/check.sh does, it also counts the lines that the tests run.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = "home_maintenance"
# Without this check, an app that got in some other way would make the run prove nothing.
RUN = f"""
import importlib.util, os, sys
if importlib.util.find_spec("{APP}"):
    sys.exit("{APP} is installed here, so this can't show that the harness works without it")
import coverage, pytest
if not os.environ.get("COVERAGE_FILE"):
    sys.exit(pytest.main(sys.argv[1:]))
counted = coverage.Coverage()
with counted.collect():
    result = pytest.main(sys.argv[1:])
counted.save()  # collect() only starts and stops
sys.exit(result)
"""


def harness_alone(made: Path, env: dict[str, str]) -> list[str]:
    """Build the harness's package into `made`. Returns the start of a command that runs in an
    environment with only that installed: add `--with` for more, then `python` or a script."""
    build = ["uv", "build", "--quiet", "--package", "redoubt-harness", "--wheel"]
    subprocess.run([*build, "--out-dir", str(made / "built")], cwd=ROOT, env=env, check=True)
    [wheel] = (made / "built").glob("*.whl")
    locked = made / "requirements.txt"
    # `dev` and not every group: the demo runs here too, and needs no model's template.
    export = ["uv", "export", "--quiet", "--locked", "--group", "dev", "--no-emit-workspace"]
    subprocess.run([*export, "--output-file", locked], cwd=ROOT, env=env, check=True)
    run = ["uv", "run", "--isolated", "--no-project", "--python", sys.executable]
    return [*run, "--with-requirements", str(locked), "--with", str(wheel)]


def main() -> int:
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    with tempfile.TemporaryDirectory() as made:
        run = [*harness_alone(Path(made), env), "python", "-c", RUN]
        tests = ["-ra", "tests", *sys.argv[1:]]
        for needs_the_app in ("home_maintenance", "browser"):
            tests += ["--ignore", f"tests/{needs_the_app}"]
        return subprocess.run([*run, *tests], cwd=ROOT, env=env, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
