# ADR 0098: The page ships inside the package

Status: accepted, Dec 31, 2026 (#331). Adds to ADR 0015.

## Context

`redoubt web` read the built page from `web/out/`, a path that exists only in the repository. An installed copy had no page and refused to start. It also told the person to run a script they didn't have. With no app installed, the page asked for a file it had no way to import.

## Decision

1. **The built page lives in `src/redoubt/api/page/`.** `web/build.py` puts it there, and `redoubt web` reads it from there, in the repository and in an installed copy. One place means the repository runs what the package ships.
2. **The page is not in git.** `pyproject.toml` names it as a build artifact, because hatch leaves out ignored files otherwise. Run `web/build.py` before `uv build`.
3. **A package built without the page is allowed.** `uv sync` has to work before the page is built. `redoubt web` then says that the page is missing, and in the repository it gives the command that builds it.
4. **With no app installed, the page opens and says so.** It shows Review, Notes, and People and permissions, which belong to the harness. Ask, Rules and the import need an app, so they are not shown. An app without screens gets its own message.

## Rejected

- **Building the page when the package is built.** It would run npm, with the network, each time someone installs from source.
- **Failing the package build when the page is missing.** `uv sync` builds the package too, so a new clone could not start.

## Consequences

- Nothing stops a release from being made without the page. The release steps have to check for it.
- After this change, run `uv run python web/build.py` once more. An old `web/out/` is no longer read.
