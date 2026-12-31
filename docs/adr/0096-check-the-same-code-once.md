# ADR 0096: Tests copy one database, and the same code is checked once

Status: accepted, Dec 31, 2026 (#344).

## Context

A private repository gets a fixed number of free GitHub minutes a month. The checks used 2,327 in the 30 days to December 27, 2026, most of them in six days: 1,468 on pull requests and 859 on `main`. A run took 9 to 14 minutes, nearly all of it tests. Over half of that was setup, because each database test created the roles' privileges and ran every migration again.

## Decision

1. **Tests copy one database.** The real `bootstrap` and `run_migrations` build it once per run, and Postgres copies it for each test. A copy leaves out who may connect to a database, and an earlier test may have changed a role, so `bootstrap` runs again on each copy. Tests of setup itself still build from nothing.
2. **CI runs the tests in two halves at once**, with `pytest-xdist`. Roles belong to a whole server, so each half has its own Postgres, on the next port up. A private repository's runner has two processors, so there are two halves and not four.
3. **`main` skips the checks when its content is exactly what passed.** A run that passes leaves an empty artifact named after the git tree. If `main` moved between the pull request's run and the merge, the trees differ and everything runs. Artifacts from forks don't count.
4. **A newer push stops the older run**, on a pull request and on `main`.
5. **Postgres in CI doesn't wait for the disk.** Its data is thrown away with the runner.

## Rejected

- **No checks on `main`.** Three of its runs failed in December, on code that had passed as separate pull requests.
- **Running only the tests that a change seems to touch.** A missed security test would look like a pass.
- **Skipping changes that only touch documents.** 4 of 114 merges, and some tests read documents.

## Consequences

- When several merges land within minutes, only the last gets a full run. A failure there can come from any of them.
- The pass is remembered for 7 days.
- `pytest-xdist` is one more development dependency. Without `-n`, tests run as before, on one Postgres.
