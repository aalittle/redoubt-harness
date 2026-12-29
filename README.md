# Redoubt

Redoubt is a harness for agents that work on private data. Use it when an agent must not change anything without you, may read only what you let it, and has to show how it got an answer. It is written in Python, runs on your own computer with a local model, and has no agent framework under it.

An app brings its tables, its questions, its tools and its agents. The harness does the rest:

- **It can't write without you.** A model gets tools that read and tools that propose. A proposal is saved when a person approves it, and not before.
- **A query can only read.** It runs as a database role that sees the app's views and nothing else, with limits on time and size. The database enforces this, not a prompt.
- **What a tool returns is data.** Text from a row or a note goes to the model as a document, with the model's special tokens taken out.
- **Every decision is in a trace.** Which model, which tool, what it returned, who approved.
- **It measures, and shows the misses.** An app brings a score for its agent, beside the same work done in a fixed order with no model.

A small app comes with it, to try and to learn from: [Redoubt Home](examples/home_maintenance/README.md), which looks through a house's log and says what to fix first.

## See it work

You need a Mac or Linux, [uv](https://docs.astral.sh/uv/), and Docker, running. You don't need a model.

```bash
git clone https://github.com/aalittle/redoubt-harness.git redoubt
cd redoubt
uv run python scripts/demo.py
```

It makes passwords, starts Postgres, builds the page, and loads a made-up house with a log of what was fixed and what people noticed. On a Mac it opens the page in your browser. On Linux, open the link it prints. The first time takes a few minutes, mostly downloads.

Then:

1. Press **Find out** under what to fix first. With no model on your computer, the checks run in a fixed order, and the page says so.
2. Read which checks it rests on. Each one opens the rows it came from.
3. It has proposed a reminder, which waits in **To do**. Approve it there. Nothing was saved until then.
4. Press **Add to the log** and type something you noticed. That waits for you in **To do** too.

Ctrl-C stops it. Running it again is safe: the house is loaded once. If port 8321 is taken, add `--port 8400`.

## Build your own

[Build an app](docs/build-an-app.md) makes a small app in five steps: tables, a page, a change that a person approves, a question, and an agent with a tool. A test follows that page from start to end.

## Add a local model

On a Mac with Apple Silicon, Redoubt runs one of two models itself. This asks which one, shows its licence, and downloads it:

```bash
scripts/prepare.sh
```

| | Gemma 4 E4B (recommended) | Command R7B |
|---|---|---|
| Download | 6.86 GB | 4.54 GB |
| Memory while it runs | about 6.1 GB | about 5.5 GB |
| Licence | Apache 2.0. Commercial use is allowed | CC-BY-NC 4.0 plus Cohere's acceptable use policy. **You may not use it commercially** |

After that, nothing needs the network. Models are kept in `~/.redoubt/models/`. On Linux, or to use a model you already have in LM Studio, Ollama or llama.cpp, see [the runbook](docs/runbook.md#use-another-model).

## What was measured

[docs/evals.md](docs/evals.md) has every number. All of it is on made-up data:

- **The agents of Redoubt Home are not scored yet.** Without a model, a fixed order of checks finds the right job in 8 of 16 made-up houses. A rule answers 4 of the 10 open questions that the log can answer, and says it can't answer the other 6.
- **The sandbox, the database role and the approvals each have tests that attack them.**

## Status

It works, and it is early. The version is 0.x, so what an app may import can still change. When it does, the second number of the version goes up, and Redoubt refuses an app that was made for another one.

**Not built, or not shown to work:**

- No app uses the sandbox for Python that a model writes. The sandbox itself is built and tested, on a Mac only.
- The cloud model has been tested only against a stand-in for its API. It is off by default, and refuses to run on real data.
- The page's profile switcher says who is acting. It is not a login.
- **An app's Python has all of Redoubt's rights.** Install only an app whose author you trust.

**Check answers before you rely on them.** A small local model often writes SQL that looks right and is wrong. That is why an app can read the question in code first, and why each answer shows its reading.

## Layout

| Path | What it is |
|---|---|
| `src/redoubt/` | The harness. It knows no domain. An app imports only `redoubt.app`. |
| `examples/home_maintenance/` | [Redoubt Home](examples/home_maintenance/README.md), the sample app. |
| `web/` | The page. An app says what is on it, and draws nothing itself. |
| `tests/` | The harness's tests, which run with no app installed. |
| `tests/home_maintenance/` | The sample app's tests. |
| `docs/` | The design. Start with [docs/README.md](docs/README.md). |

## Take part

Open an issue first, so that we agree on the change. [CLAUDE.md](CLAUDE.md) has the rules that must never break and how work happens here, for people and for coding agents. `scripts/check.sh` runs every check that CI runs. With `--fast` it takes a few seconds and runs no tests.

The database tests need Postgres (`docker compose up -d --wait`) and skip without it. `REDOUBT_REQUIRE_DB=1` makes that a failure. To run the tests in two halves at once, start a second one with `REDOUBT_DB_PORT=5433 docker compose -p redoubt-5433 up -d --wait`, then add `-n 2` to a test command.

Please never put anybody's real data in an issue, a test or a screenshot.

## License

[Apache 2.0](LICENSE). The models have licences of their own.
