# ADR 0140: The sample app is a package of its own

Status: accepted, Dec 31, 2026 (#334). Adds to [ADR 0100](0100-one-public-interface-for-apps.md) and ADR 0105.

## Context

Finance is the only real app on the harness, and it is too large to learn from. The harness needs an example that a new reader can follow in one sitting. It has to be a real app, because an example that is not run goes stale. But an install shows one app: `redoubt web` refuses two that have screens, and this repository's environment has finance.

## Decision

1. **`examples/home_maintenance/` is the sample app.** It has a made-up log of one house: things in it, work done, and what people noticed. An agent chooses which checks to run and what to fix first, and proposes a reminder. It imports only `redoubt.app`, `redoubt.app.screens` and `redoubt.app.evals`.
2. **It is a package with its own `pyproject.toml`**, as an app from anyone else would be. The repository's own `pyproject.toml` doesn't name it.
3. **`scripts/sample_app.py` runs it.** It makes an environment with the harness and the sample and no other app, then runs `redoubt` there. The sample has its own database, `redoubt_sample`, and its own folder, `~/.redoubt/sample/`. These are never taken from the person's settings, so trying it can't touch their household. The signing key and the choice of model are shared.
4. **The model works with ids.** It names a job and the checks that are the reason. Code reads the log, works out every date and writes every sentence.
5. **The fixed order is the measure, and what a person gets with no model.** Both use the same checks. The suite `house` scores them on the same 16 made-up houses.
6. **An app says what its page calls things.** `Wording.detail` names a row under a reason, and `PackSurface.follow_ups = False` leaves out the place for further questions. Before this, the shared page said "payments" for every app.

## Rejected

- **Register it beside finance.** The page shows one app, so finance would not start.
- **Choose the app with a setting.** Adding and removing apps is #340.
- **Real data or an importer.** Out of scope, and it would hide the parts an app needs.

## Consequences

- A planted instruction in a note can still sway which job the model picks. It can't change anything: the one tool that isn't a read makes a proposal, and a person decides. Tests have a model that obeys the note.
- The first run needs a network, to fetch what the harness depends on.
- The script goes away once the harness and finance are separate packages (#339).
- `scripts/check.sh` runs the sample's tests with finance's, in the usual environment. One test runs the script itself.
