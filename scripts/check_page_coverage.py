"""Say how much of the page's code the tests ran, and fail if it is under the limit.

    uv run python scripts/check_page_coverage.py [FOLDER]

scripts/check.sh runs this after the tests, which leave their counts in the folder: .page-coverage,
unless another is named. The limit is in pyproject.toml, under [tool.page_coverage]. On GitHub the
result is also on the run's summary page. See docs/adr/0181-page-tests-in-a-browser.md.
"""

import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import nodejs_wheel

ROOT = Path(__file__).resolve().parents[1]
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"
SHOWN = 10  # files


def in_short(numbers: list[int]) -> str:
    """4, 5, 6, 9 as "4-6, 9"."""
    runs: list[list[int]] = []
    for number in sorted(numbers):
        if runs and number == runs[-1][-1] + 1:
            runs[-1].append(number)
        else:
            runs.append([number])
    return ", ".join(str(run[0]) if len(run) == 1 else f"{run[0]}-{run[-1]}" for run in runs)


def main() -> int:
    named = sys.argv[1] if len(sys.argv) > 1 else ROOT / ".page-coverage"
    counts = Path(named).resolve()
    if not any((counts / "browser").glob("*.json")):
        print("error: no test opened the page in a browser, so there is no count.", file=sys.stderr)
        print("Get the browser: uv run playwright install --only-shell chromium", file=sys.stderr)
        return 1
    if not any((ROOT / "web" / "maps").glob("*.map")):
        print("error: build the page with: uv run python web/build.py --maps", file=sys.stderr)
        return 1
    command = [NODE, ROOT / "web" / "coverage.mjs", counts]
    done = subprocess.run(command, stdout=subprocess.PIPE, text=True, check=False)
    if done.returncode != 0:
        print("error: the counts could not be read", file=sys.stderr)
        return 1
    files: dict[str, tuple[list[int], list[int]]] = json.loads(done.stdout)
    settings = tomllib.loads((ROOT / "pyproject.toml").read_text())
    return report(files, settings["tool"]["page_coverage"]["fail_under"])


def report(files: dict[str, tuple[list[int], list[int]]], limit: float) -> int:
    ran = sum(len(one) for one, _ in files.values())
    lines = sum(len(every) for _, every in files.values())
    if lines == 0:
        print("error: the counts name no file of web/src", file=sys.stderr)
        return 1
    # Cut, not rounded, so that 79.96 is not shown as the 80.0 that it isn't.
    shown = ran * 1000 // lines / 10
    missed = {name: sorted({*every} - {*one}) for name, (one, every) in files.items()}
    most = sorted((name for name in missed if missed[name]), key=lambda name: -len(missed[name]))
    table = "\n".join(
        f"{name:<16}{len(missed[name]):>4} of {len(files[name][1]):>3}   {in_short(missed[name])}"
        for name in most[:SHOWN]
    )
    said = f"The tests run {shown}% of the page's code: {ran} of {lines} lines."
    said += f" The limit is {limit:g}%."
    if table:
        said += f"\n\nThe files with the most lines that no test runs:\n\n{table}"
    print(said)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a") as page:
            page.write(f"### Test coverage of the page\n\n```\n{said}\n```\n")
    if 100 * ran >= limit * lines:
        return 0
    print("\nAdd a test for what has none, in tests/browser/.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
