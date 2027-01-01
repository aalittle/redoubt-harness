# ADR 0180: The tests run at least 80% of the Python

Status: accepted, Jan 1, 2027 (#175). Point 5 is replaced by [ADR 0181](0181-page-tests-in-a-browser.md)

## Context

Nobody knew how much of the code the tests run. Measured on Jan 1, 2027, it was 96% of 13,697 lines: the harness 96%, the sample app 95%. Nothing stopped that from falling.

## Decision

1. **`scripts/check.sh` counts the lines that the tests run, and fails under 80%.** So every pull request is held to it. The limit is `fail_under` in `pyproject.toml`.
2. **One number for the harness and the sample app.** Much of the harness is tested through the sample app.
3. **A file that no test opens counts as 0%.** No file is left out. The sandbox and the local model run only on a Mac, so GitHub counts nearly all of their lines as untested.
4. **coverage.py counts, through `sys.monitoring`,** which Python 3.12 has for this. It is a new dependency, for development only. It counts lines and not branches, because Python 3.12 can't count branches that way.
5. **The page is not in the number.** No test in this repository opens it in a browser, so 80% there would stop every pull request.

## Consequences

- The limit is 16 points under today's number, so a pull request can add untested code and still pass. The run's summary page shows the number and the files with the most untested lines.
- A line that a test runs is not a line that a test checks. Rule 12 stays: a security test must fail when its control is removed.
- Without Postgres many tests skip, so `scripts/check.sh` then fails here too. Its message says so. `scripts/check.sh --fast` counts nothing.
