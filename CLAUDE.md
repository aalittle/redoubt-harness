# Redoubt

A local, privacy-first agent harness in Python. Apps ("packs" in the code) supply data and tools, and agents are declared on top of an app. The harness is the product. `examples/home_maintenance/` is the sample app.

Read before changing anything: `docs/architecture.md`, `docs/technical-design.md`, and the ADRs in `docs/adr/` that bear on it.

## How we work

Every task goes **issue → branch → pull request → review → merge**. Nothing lands on `main` directly.

1. **One issue per task.** Use the template in `.github/ISSUE_TEMPLATE/task.md`. It says why the work matters, what changes, what is out of scope, and has a "Done when" checklist someone else could verify.
2. **One branch per issue**, named `<type>/<issue>-<short-slug>`, e.g. `feat/7-query-isolation`. Types: `feat`, `fix`, `docs`, `test`, `chore`, `spike`.
3. **One pull request per issue**, using `.github/pull_request_template.md`. The body says `Closes #<issue>`. Keep it small enough to review in one sitting.
4. **Review before merge.** The author reviews their own change as an attacker would first, with a fresh reviewer for a security boundary or a published number, and lists in the pull request what was and was not verified. `scripts/check.sh` passes, which needs tests that run at least 80% of the Python (ADR 0180), and the page's limit, which only goes up (ADR 0181). A Claude that did not write the change then reviews it on GitHub, once it is no draft (`docs/pull-request-reviews.md`). Andrew decides on each finding, and `/address-review` carries that out.
5. **Work found along the way becomes a new issue**, not scope creep.

## Documentation

`docs/README.md` is the index; update it when adding a doc.

- `docs/technical-design.md`: keep it true to the code. A pull request that changes behaviour updates it.
- `docs/adr/NNNN-short-title.md`: one record per decision, never renumbered. A reversed decision gets a new record that supersedes the old one.
- `docs/build-an-app.md`: `tests/test_guide.py` runs every block of it.
- `docs/spikes/`: results of experiments, with numbers.

## Rules that must never break

1. **Nothing in `src/redoubt/` imports from `examples/`, and packs don't import each other.** A pack imports nothing private: only `redoubt.app` (ADR 0100). A pack has no SQL on the harness's tables (ADR 0103). No domain knowledge in the harness. `tests/test_harness_boundary.py` enforces the import rules.
2. **No implicit writes.** Tools have effect `read`, `propose_write`, or `exec`. A `propose_write` tool returns a proposal; only `approvals.approve()` writes, after a human approves.
3. **Generated SQL runs only as its pack's read role**, through `query_isolation.py`. Never run model-written SQL on the app connection.
4. **No row-level security keyed on session variables for anything model SQL can reach.** Generated SQL can call `set_config`.
5. **Tool results and memory enter the prompt as data**, sanitized by `injection.py`. Never paste them into a system or user message.
6. **Every decision emits a trace event** (route, capability check, tool call, proposal, approval, memory read/write, block, error). If it is not in the trace, it did not happen.
7. **No cloud model for real data.** The API route requires member opt-in and `household.data_origin = 'synthetic'`.
8. **No real personal data in the repository**, fixtures, screenshots, or video.
9. **No silent retry loops.** One repair attempt, then stop with a clear message and a trace entry.
10. **Model output and data render as plain text** in the CLI and web UI: no markdown, no HTML, terminal control characters stripped.
11. **Memory text lives only in `memory_entry`.** Proposals, the write log and traces hold an id and a hash.
12. **Security tests call production code paths**, and each must fail when the control is removed. A test that passes for the wrong reason is a bug.

Generated Python runs only through `sandbox.py`, on a Mac (ADR 0024).

## Stack

Python 3.12, uv, ruff, pyright (strict on `src/` and `examples/`), pytest, pydantic v2, psycopg 3 (no ORM), FastAPI with sync `def` endpoints, mlx-lm, httpx. Postgres 16 in Docker. Next.js static export in `web/`. No agent framework (ADR 0003). New dependencies need a reason in the pull request, and are pinned.

The harness runs natively, not in a container (MLX needs Metal). `compose.yaml` runs Postgres only.

## Commands

```bash
uv run python scripts/demo.py   # one command: passwords, Postgres, the page, the sample app's house, and opens it
uv run python scripts/demo.py --with-model   # the same with Gemma, which it downloads the first time (Apple Silicon)
uv run python scripts/sample_app.py ARGS   # redoubt with the sample app and a database of its own: db setup, house load, house first, web
uv run python scripts/sample_app.py --app FOLDER ARGS   # the same for an app in any folder, as in docs/build-an-app.md
uv run python scripts/sample_app.py evals --suite house   # or house_questions; needs a model
scripts/prepare.sh [MODEL]  # downloads a model, gemma-4-e4b or command-r7b, and uses it
uv run python web/build.py  # builds the page into src/redoubt/api/page/; again after any change in web/src/
scripts/check.sh            # every check CI runs; --fast is lint, format, types and screens only
uv run coverage html        # after scripts/check.sh: which lines no test runs, in htmlcov/index.html
uv run python scripts/test_harness.py   # the harness's tests, where no app is installed (ADR 0105)
uv run pytest tests/home_maintenance    # the sample app's tests
uv run pytest tests/browser     # the page in a browser, after web/build.py and `playwright install --only-shell chromium` (ADR 0181)
uv run redoubt --help       # db, app, household, model, memory, trace, proposals, approve, web and more
```

A Stop hook (`.claude/settings.json`) runs `scripts/check.sh --fast` when Claude finishes a turn, and sends a failure back once. It does not run tests.

## Conventions

- Internal message format is Cohere Chat v2 everywhere; providers translate at the edge.
- Every UI inspector element gets an info disclosure linking to the relevant doc.
- A change to the page's words or steps changes its test in `tests/browser/` in the same pull request.
- A new or changed screen follows `.claude/rules/web-ui.md`, and its review is in the pull request.
- Public docs explain choices on their merits.
