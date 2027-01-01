# ADR 0181: Every pull request opens the page in a browser, and counts its lines

Status: accepted, Jan 1, 2027 (#181, #188, #197, #198)

## Context

The checks of a pull request built the page and never opened it. Only the finance app's daily test did, a day later and in another repository. ADR 0180 left the page out of the 80% for that reason. Andrew asked for 80% of it too, on the same day.

## Decision

1. **`tests/browser/` opens the real page in Chromium, on `redoubt web` as a person starts it.** Each test has a database and a server of its own. The sample app is there with its made-up house, and the garden app of the tests beside it. The day, the time zone, the language and the window never change. No model runs: where a test needs one, a stand-in says what the test tells it to, over the same connection as a real model that another program serves. A test reads what the page says and what the database holds. It fails on any error in the page's console, and on any answer of 400 or above.
2. **`scripts/check.sh` counts which lines of `web/src` ran, and fails under a limit.** It is `fail_under` in `[tool.page_coverage]` of `pyproject.toml`. It is 80%, as for the Python. It got there in three steps: 68% with the first nine tests, 77% with 13 more for changing rows in a table, looking into an answer and sorting, and 80% with nine for the chat and for the model at work.
3. **Chromium does the counting,** and the maps that Next.js writes lead back to the source. So the page that is tested is the one that ships, with nothing added to it. `web/build.py --maps` keeps the maps outside the page.
4. **Tests that run a file of `web/src` in Node count too.** `web/coverage.mjs` joins the two.
5. **A line is a line on which a statement starts.** That is how the usual tools for this language count, and why `web/src` has far fewer of them than lines of text.

## Consequences

- Two more packages for development only, pinned: `monocart-coverage-reports` reads Chromium's count with the maps, and `@jridgewell/trace-mapping` flattens the sections that Next.js writes its maps in. Neither is in the page.
- A change of the page's words or steps changes its test, in the same pull request.
- `scripts/check.sh` needs the browser: `uv run playwright install --only-shell chromium`. Without it the page tests skip and the count fails, with that command in the message. On GitHub a missing browser fails the tests.
- On GitHub, a failed test leaves its picture, its recording and what the server said, in the run's `browser-results`.
- Only Chromium is tried. Safari is not.
- How well a real model answers is not tested here. `redoubt evals` measures that.
- This replaces point 5 of ADR 0180.
