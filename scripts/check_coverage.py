"""Say how much of the Python the tests ran, and fail if it is under the limit in pyproject.toml.

scripts/check.sh runs this after the tests. It joins the .coverage.* files that they left. On
GitHub the result is also on the run's summary page. See docs/adr/0180-tests-run-80-percent.md.
"""

import io
import os
import sys
from pathlib import Path

from coverage import Coverage
from coverage.exceptions import NoDataError

ROOT = Path(__file__).resolve().parents[1]
SHOWN = 10  # files


def main() -> int:
    os.chdir(ROOT)  # the paths in pyproject.toml start here
    counted = Coverage()
    table = io.StringIO()
    try:
        counted.combine()
        total = counted.report(file=table, sort="-miss")
    except NoDataError as error:
        print(f"error: the tests left no count of the lines they ran: {error}", file=sys.stderr)
        return 1
    limit = float(counted.get_option("report:fail_under") or 0)  # type: ignore[arg-type]
    # Cut, not rounded, so that 79.96 is not shown as the 80.0 that it isn't.
    result = f"The tests run {int(total * 10) / 10}% of the Python. The limit is {limit:g}%."
    most = "\n".join(table.getvalue().splitlines()[: SHOWN + 2])
    said = f"{result}\n\nThe files with the most lines that no test runs:\n\n{most}"
    print(said)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a") as page:
            page.write(f"### Test coverage\n\n```\n{said}\n```\n")
    if total >= limit:
        return 0
    print("\nAdd tests for the code that has none. Without Postgres many tests skip, and then this")
    print("number is too low. `uv run coverage html` shows each line, in htmlcov/index.html.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
