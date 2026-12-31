# ADR 0105: The harness's tests need no real app

Status: accepted, Dec 31, 2026 (#333). Adds to [ADR 0005](0005-agents-over-domain-packs.md) and [ADR 0096](0096-check-the-same-code-once.md). `tests/home_maintenance/` has the place of `tests/finance/` here.

## Context

The harness must work without the finance app, and nothing showed that it does. The shared test setup loaded finance's tables and rows, so most database tests of the harness needed finance installed.

## Decision

1. **`tests/` holds the harness's tests, and `tests/finance/` holds those that need the finance app.** A test that imports `household_finance`, or a helper that does, belongs in `tests/finance/`.
2. **The harness's tests use a made-up app, `tests/garden/`**, where they need one. It has the smallest one of each part an app can have: tables and views, agents, kinds of notes, an importer, a review queue, forms, screens and eval suites. A fixture makes the harness see only that app, whatever is installed.
3. **`scripts/test_harness.py` runs them where finance is not installed.** It builds the harness as a package by itself, and stops if `household_finance` can be imported.
4. **`scripts/check.sh` runs each test once**: the harness's in that environment, and finance's in the usual one. `uv run pytest` still runs all of them in the usual one.
5. **Finance's own database keeps the checks that depend on its tables**: the audit, the read role's privileges on each view, and a backup that comes back whole.

## Rejected

- **Hiding finance in the usual environment.** A forgotten import would still work there.
- **Running the harness's tests in both environments.** It would add over a minute to each run, for the same tests on the same made-up app.
- **No app at all.** The read role, the audit and proposals can't be tested without tables that belong to an app.

## Consequences

- The tests of the web server and of the evals command run on the garden app too (#368). `tests/web_world.py` has the server and the browser that both folders use. Finance keeps the tests of its own screens, queue, forms and importer.
- A new part of the web server needs its place in the garden app, or no harness test can reach it.
- The script takes finance out of `pyproject.toml` by its text. It goes away once the two are separate packages (#339).
- A new test file has to go in the right folder. In the wrong one it fails in CI, because `household_finance` isn't there.
