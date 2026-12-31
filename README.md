# Redoubt

Redoubt is a harness for agents that work on private data. Use it when an agent must not change anything without you, may read only what you let it, and has to show how it got an answer. It is written in Python, runs on your own computer with a local model, and has no agent framework under it.

An app brings its tables, its questions, its tools and its agents. The harness does the rest:

- **It can't write without you.** A model gets tools that read and tools that propose. A proposal is saved when a person approves it, and not before.
- **A query can only read.** It runs as a database role that sees the app's views and nothing else, with limits on time and size. The database enforces this, not a prompt.
- **What a tool returns is data.** Text from a row or a note goes to the model as a document, with the model's special tokens taken out.
- **Every decision is in a trace.** Which model, which tool, what it returned, who approved.
- **It measures, and shows the misses.** An app brings a score for its agent, beside the same work done in a fixed order with no model.

## Your data stays on your computer

An assistant that runs in the cloud has to send your data to somebody's server to answer you. Then you depend on that company's policy for what is kept, who reads it, and whether it trains a model. Redoubt is built so that you don't have to: the model, the database and the page all run on your computer.

**What Redoubt doesn't do**

- **It sends no usage data.** There is no telemetry, no analytics, no crash report and no check for updates.
- **It has no account.** There is no sign-up, and no server of ours for your data to go to.
- **It trains nothing on your data.** Your questions, your data and your answers stay in files and a database that you can delete.
- **Its page loads nothing from other sites**, not even a font. The page tells the browser to refuse anything that doesn't come from your own computer.

**It works offline.** You need the internet to install it and to download a model. After that you don't. We ran the sample app on a computer with no network connection: asking for what to fix first, reading the reasons and approving the reminder all worked. That test had no model. With one, it has not been repeated yet.

**What could send data out, and what holds it back**

- **A cloud model.** Redoubt can use one, Cohere's, and it is off. It runs only if you add a key, turn it on for yourself, and ask for it on that one question. It is refused if the household holds real data, and a household marked as real can't be changed to made-up later. The code that does this is [one file](src/redoubt/providers/cohere_api.py), and it is the only one that sends your data to another computer.
- **Another model program**, such as LM Studio or Ollama, if you choose to use one. Redoubt talks to it only on your own computer, and refuses the cloud models that Ollama marks. It can't see what that program does with a question.
- **The programs around it.** Docker and your browser have settings of their own for usage data.
- **An app that you add.** An app's code has all of Redoubt's rights, the internet included. Add only one whose author you trust.

**You can check.** Every run leaves a trace on your computer: what was asked, which model answered, what it read, what it proposed, and who approved. The page says each day whether a cloud model answered anything. When it can't tell, it says "Can't confirm" and doesn't guess. And all of the code is here to read.

**What it doesn't protect you from**

- **Somebody who can use your account on this computer.** Redoubt's files are closed to other accounts, but its database and backups are not encrypted. Turn on your computer's disk encryption, such as FileVault on a Mac.
- **Other people at your page.** Choosing a name on the page is not a login.
- **A wrong answer.** A model can be wrong, and text in your data can mislead it. It still can't save a change without you, but read what it proposes before you approve it.
- **Old traces.** They can hold your questions. Redoubt deletes them after 30 days, and tells you before it starts to.

No outside firm has reviewed the security. To report a problem, see [SECURITY.md](SECURITY.md). The design, with its trust boundaries, is in [the architecture](docs/architecture.md#processes-and-trust-boundaries).

## The sample app: Redoubt Home

A harness does nothing by itself, so a small app comes with it. [Redoubt Home](examples/home_maintenance/README.md) is about looking after a house. It keeps a log of four things: what is in the house, what work was done and when, what people noticed, such as "Small puddle on the floor beside it", and one-time repairs.

Its main agent has one task: **decide what should be fixed first.** It reads the log, checks what is late and what people noticed, and picks one job. Then it proposes a reminder for it. It can't save that reminder. Only you can, by approving it. With a local model, a second agent answers open questions, such as "What is the most important thing to fix next?" Code looks up the facts, and the model weighs them.

A house log is easy to follow. An agent that works on bank or health records would have the same limits.

## See it work

The demo runs Redoubt Home on a made-up house. It has eleven things in it, from a furnace to a front door, and nothing in it is real.

You need a Mac or Linux, [uv](https://docs.astral.sh/uv/), and Docker, running. You don't need a model.

```bash
git clone https://github.com/aalittle/redoubt-harness.git
cd redoubt-harness
uv run python scripts/demo.py
```

This sets up a database on your computer, fills in the made-up house and its log, and starts a web page. On a Mac the page opens in your browser. On Linux, open the link it prints. The first time takes a few minutes, mostly downloads.

**To see an agent choose,** let it use a model. On a Mac with Apple Silicon, add `--with-model`. The first time, it shows the licence of Gemma 4 E4B and asks before it downloads 6.86 GB:

```bash
uv run python scripts/demo.py --with-model
```

The demo keeps that choice to itself, and uses it from then on.

On the page:

1. **Ask the agent.** Press **Find out** under "What should be fixed first in this house?" Without a model, code runs the same checks in a fixed order, and the page says so. It picks the water heater.
2. **See why.** Somebody noticed a puddle beside it, twice. Press **See the details** under a reason to read the notes and dates behind it.
3. **Decide.** The reminder it proposed waits in **To do**. Approve it or reject it. Nothing is saved until you approve.
4. **Ask your own question.** "What is late?" is answered at once by a rule. "What is the most important thing to fix next?" takes a model to weigh it. Without one, the page says so and lists the facts.
5. **Add to the log.** Press **Add to the log** and type something you noticed. That waits for your approval too, and then the agent can read it.

Ctrl-C stops it. Running it again is safe: the made-up house is loaded once, and what you added stays. If port 8321 is taken, add `--port 8400`.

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

- **The agents of Redoubt Home have few scores.** With Gemma 4 E4B, the agents for open questions got 8 of 10 right on questions that need general knowledge and were never tried before. They got 16 of 22 right on questions about the log, measured the way a Mac runs the model. The first ten were judged by the words in them, which is lenient: on a careful read, 7 were good. Without a model, a rule answers 4 of the 19 that the log can answer, and says it can't answer the others.
- **The agent that decides what to fix first got 28 of 31 made-up houses right** with Gemma 4 E4B, in one run where a server held its replies to their form. A Mac has no such help, and it is not measured there. A fixed order of checks, with no model, got 15. Its 3 misses are notes that say all is well, which it took for a problem. Most of these houses were used while the agent was being changed.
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

[Apache 2.0](LICENSE), which means it comes with no warranty. The models have licences of their own.
