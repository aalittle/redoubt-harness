# ADR 0145: The harness and each app are packages of their own

Status: accepted, Dec 31, 2026 (#339). Adds to [ADR 0007](0007-packs-found-through-entry-points.md) and [ADR 0100](0100-one-public-interface-for-apps.md). The finance app is in a repository of its own now, so two of the three packages are here.

## Context

One `pyproject.toml` built the harness and the finance app together, with one version. Nobody could install the harness without finance, or update one and not the other. The finance app also put 13 commands beside the harness's own. A second app that wanted `redoubt import` could not have been installed next to it.

## Decision

1. **Three packages in one repository:** `redoubt-harness` at the top, and `redoubt-household-finance` and `redoubt-home-maintenance` in `examples/`. They share a lock file (a uv workspace). `uv sync` in the repository installs the harness and finance, as before.
2. **The harness's package is called `redoubt-harness`.** On PyPI, `redoubt` is somebody else's package. An app that asked for `redoubt` could have been given that one. The command and the Python import are still `redoubt`.
3. **The second number of the harness's version is the app interface.** Version 0.4.x has interface 4. An app asks for `redoubt-harness>=0.4,<0.5`, so an installer refuses a pair that doesn't fit. The check at start ([ADR 0100](0100-one-public-interface-for-apps.md)) stays, because installers don't look again when only one of the two is replaced by hand.
4. **An app has one command, named for the app, and its own commands under it:** `redoubt finance import`. If an app wants a command that is there already, every command stops and names the app.
5. **A command typed without the app's name says where it is.** `redoubt import` answers "use `redoubt finance import`". It doesn't run it: with a second app installed, the short name could mean another thing.

## Rejected

- **Keep the short names working.** Two ways to say each thing, and the short one breaks the day another app has the same word.
- **A repository for each package now.** Every change to the interface would need two pull requests that wait for each other.
- **A version of the app interface in the package's name.** Installers can't compare names.

## Consequences

- Everyone types `finance` in 13 commands. Older decision records and spikes show the names without it, and are left as they were.
- Nothing changes in the database. An app's tables are known by its pack's name, `household_finance`, and that is the same.
- When `INTERFACE` goes up, so does the version of the harness, and each app has to say that it works with it. Tests fail until they agree.
- The harness's source package has only `src/redoubt`, so building it can't take an app along.
- `redoubt-harness` is not on PyPI, and nobody has reserved it. Installing an app from its file alone fails until the harness is there too.
- `scripts/test_harness.py` builds the harness's package as it is. It no longer cuts finance out of the settings ([ADR 0105](0105-harness-tests-need-no-real-app.md)).
