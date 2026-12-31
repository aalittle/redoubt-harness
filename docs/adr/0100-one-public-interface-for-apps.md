# ADR 0100: One public interface for apps

Status: accepted, Dec 31, 2026 (#332). Adds to [ADR 0005](0005-agents-over-domain-packs.md) and [ADR 0007](0007-packs-found-through-entry-points.md).

## Context

The finance app imported from 24 harness modules. Any of them could change and break it, and nothing said which names an app may count on. An app also had no way to say which harness it was made for. One made for a different harness would stop at the first missing name, with an error that means nothing to the person who installed it.

## Decision

1. **An app imports only `redoubt.app`.** It has two parts for special uses: `redoubt.app.screens` describes screens, and `redoubt.app.evals` is for measuring the app. They hold no logic of their own beyond `local_model()`, which loads the model late. `tests/test_harness_boundary.py` keeps every pack to them.
2. **The interface has a version, one whole number**, `INTERFACE` in `src/redoubt/apps.py`. It goes up when a change could break an app: a name taken away, or one that means or needs something else. A new name doesn't raise it.
3. **An app states its number** as `REDOUBT_INTERFACE` in the `__init__.py` of its top package, which imports nothing. The harness reads that before it loads any part of the app.
4. **An app with another number, or none, stops every command.** The message names the app, both versions, and which of the two to update.

## Rejected

- **One module with every name.** Two parts of the harness have a `Notice` and a `Source` of their own. An app would need to rename them each time.
- **Skipping an app that doesn't fit, and carrying on.** Its commands and screens would be gone without a word. `db setup` would leave its tables behind the code.
- **Only a version range in the app's package data.** Installers check that when they install, and not when the harness is updated later. It is still worth having once the two are separate packages.
- **Several versions served at once.** There is one app, and nobody outside depends on this yet.

## Consequences

- Version 1 is what the finance app uses today, some of it more than an app should need. Until the harness is offered to others, names can go without much cost.
- Nothing checks that a breaking change raises the number. The reviewer has to.
- An app still runs its own SQL on the harness's tables in some places. That is a dependency this doesn't cover (#355). Since [ADR 0103](0103-no-app-sql.md), it no longer does.
- An app runs in the harness's own process, with all its rights. This is a promise about names, and not a wall.
