# Redoubt

**Use AI on your private data without sending it to the cloud.**

Redoubt is open source software for your own computer. You chat with an AI about your private records, and you add apps for things like your house. The AI changes nothing until you say yes. Underneath is a harness in Python, which you can build your own apps on.

[The website](https://aalittle.github.io/redoubt-harness/) · [Try the demo](#see-it-work) · [Build an app](docs/build-an-app.md) · [The design](docs/README.md)

![Redoubt Home's list of work for a made-up house. Beside it, the chat answers a question about three painting quotes, and shows what it looked up.](site/img/hub-home.webp)

## What you get

- **Apps you can depend on.** An app looks after one kind of record, such as the work on your house. Each screen does one job, and it works the same way every time. Code adds up the amounts, not the AI.
- **A chat,** on a page of its own or right beside the app you have open. It's the same chat in both places. Ask in your own words, and keep asking. A model on your computer decides what to look up, and you see each query and what came back.
- **Several apps in one Redoubt.** You tick the ones the chat may look in.

An AI can make mistakes, and it can be tricked. So the harness doesn't count on it to behave. It sets limits:

- **It can't write without you.** A model can read and propose. A change is saved when a person approves it, and not before.
- **Its queries can only read.** They run as a database role that sees the app's views and nothing else. The database enforces this, not a prompt.
- **What a tool returns is data.** Text from a row or a note goes to the model as a document, not as an instruction.
- **Every decision is in a trace.** Which model, which tool, what it returned, who approved.

There is no account and no usage data, and after the install it works without the internet. [What stays on your computer](docs/privacy.md) has the details, and what could send data out.

## See it work

The demo runs the sample app, [Redoubt Home](examples/home_maintenance/README.md), on a made-up house. You need a Mac or Linux, [uv](https://docs.astral.sh/uv/), and Docker, running. You don't need a model.

```bash
git clone https://github.com/aalittle/redoubt-harness.git
cd redoubt-harness
uv run python scripts/demo.py
```

On a Mac the page opens in your browser. On Linux, open the link it prints. The first time takes a few minutes, mostly downloads.

**To chat, and to see an agent choose,** it needs a model. On a Mac with Apple Silicon, add `--with-model`. The first time, it shows the licence of Gemma 4 E4B and asks before it downloads 6.86 GB. On Linux, [use a model from another program](docs/runbook.md#use-another-model).

```bash
uv run python scripts/demo.py --with-model
```

On the page:

1. **Ask the agent.** Press **Find out** under "What should be fixed first in this house?" Without a model, code runs the same checks in a fixed order, and the page says so. It picks the water heater.
2. **See why.** Somebody noticed a puddle beside it, twice. Open the details under a reason to read the notes and dates behind it.
3. **Decide.** The reminder it proposed waits in **Review**. Approve it or reject it. Nothing is saved until you approve.
4. **Chat.** With a model, ask something of your own in the panel beside the page.

Ctrl-C stops it. Running it again is safe, and what you added stays. If port 8321 is taken, add `--port 8400`.

## Build your own

An app brings its tables, its questions, its tools and its agents. The harness does the rest. [Build an app](docs/build-an-app.md) makes a small one in five steps, and a test follows that page from start to end.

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

## Where it stands

The chat and the app for your house work today, and it takes a developer to set them up. It is early, so check the answers before you rely on them.

- **A small model is often wrong, and sounds sure.** With Gemma 4 E4B, the agents got 16 of 22 questions about the house's log right, and 8 of 10 on general knowledge that they had never been asked (7 on a careful read). The agent that decides what to fix first got 28 of 31 made-up houses. The chat got [38 of 50](docs/spikes/open-chat.md), after its instructions were improved with those same questions. None of these is from a Mac, and most of the questions were used to improve it. [How the agents were measured](docs/evals.md).
- **There is no login, and the database and backups are not encrypted.** Turn on your computer's disk encryption. Choosing a name on the page doesn't prove who you are.
- **An app's Python has all of Redoubt's rights**, the internet included. Add only one whose author you trust.
- **No outside firm has reviewed the security.** [Scanning tools have been run](docs/security-scan.md). To report a problem, see [SECURITY.md](SECURITY.md).
- **A cloud model is off, and refused for real data.** It has been tested only against a stand-in for its API.
- **No app uses the sandbox for Python that a model writes.** The sandbox is built and tested, on a Mac only.
- **The version is 0.x**, so what an app may import can still change. When it does, the second number goes up, and Redoubt refuses an app that was made for another one.

## How it was built

Claude writes code here, and it works to [twelve rules that never break](CLAUDE.md#rules-that-must-never-break). A second Claude [reviews the changes](docs/pull-request-reviews.md), and a person decides. If a test about security still passes with its protection taken away, it wasn't testing anything, so each one has to be able to fail.

[The decision records](docs/adr/) say what was decided, why, and usually what was turned down, such as [an agent framework](docs/adr/0003-no-agent-framework.md).

## Take part

[CONTRIBUTING.md](CONTRIBUTING.md) says how, and where to start. [docs/README.md](docs/README.md) is the way into the code.

## License

[Apache 2.0](LICENSE), which means it comes with no warranty. The models have licences of their own.
