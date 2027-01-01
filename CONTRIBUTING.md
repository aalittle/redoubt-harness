# Take part

Thank you for looking. One person maintains this project, so there is no promised time to answer.

**Please never put anybody's real data in an issue, a test or a screenshot.** To report a security problem, use [SECURITY.md](SECURITY.md) and not an issue.

## Where to start

- **Something is broken or unclear.** Open an issue. Say what you did, what you saw and what you expected, and give the version or commit.
- **You want to build something.** [Build an app](docs/build-an-app.md) needs no change to the harness.
- **You want to change the harness.** Look for [issues marked "good first issue"](https://github.com/aalittle/redoubt-harness/labels/good%20first%20issue), or open one, so that we agree on the change before you write it.

## Set up

You need [uv](https://docs.astral.sh/uv/) and Docker. Linux is fine for most of the work. The model that Redoubt runs itself and the sandbox need a Mac.

```bash
uv sync
uv run python scripts/demo.py      # makes the passwords in .env and starts Postgres; Ctrl-C stops the page
scripts/check.sh --fast            # lint, format, types and screens, in a few seconds; no tests
```

`scripts/check.sh` runs every check of the workflow named CI. GitHub also tests the sandbox on a Mac, compares the prompts with the models' own templates, and looks up known problems in the packages, when a change touches those. To run only some tests:

```bash
uv run python scripts/test_harness.py      # the harness's tests, where no app is installed
uv run pytest tests/home_maintenance       # the sample app's tests
uv run pytest tests/browser                # the page in a browser, after the two commands below
```

The browser tests need the built page and a browser: `uv run python web/build.py --maps`, and once `uv run playwright install --only-shell chromium`. With `REDOUBT_BROWSER_RESULTS=FOLDER`, a test that fails leaves a picture and a recording there.

The tests that use the database skip without Postgres. `REDOUBT_REQUIRE_DB=1` makes that a failure. To run the tests in two halves at once, start a second Postgres with `REDOUBT_DB_PORT=5433 docker compose -p redoubt-5433 up -d --wait`, then add `-n 2` to a test command.

## Make a change

1. **One issue, one branch, one pull request.** Fork the repository if you can't push to it. Name the branch `<type>/<issue>-<short-slug>`, such as `fix/12-limit-tool-results`.
2. **Keep the rules.** [CLAUDE.md](CLAUDE.md#rules-that-must-never-break) has twelve that must never break. They hold for people and for coding agents.
3. **Test it.** A test about security has to fail when its protection is taken away.
4. **Keep the docs true.** A change of behaviour changes [the design](docs/technical-design.md) too, and a decision gets a record in [docs/adr](docs/adr/).
5. **Say what you did not check.** The pull request's template asks for it.

You may use a coding agent. You answer for what it writes, so read it first.

The maintainer reviews and merges. Claude also [reviews a pull request](docs/pull-request-reviews.md) from a branch of this repository, and not one from a fork, so that a fork never gets the key it runs on.
