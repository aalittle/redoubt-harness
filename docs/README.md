# Redoubt docs

To build something, start with [Build an app](build-an-app.md). To understand the harness, read the architecture, then the technical design.

| Doc | What it is |
|---|---|
| [build-an-app.md](build-an-app.md) | For app authors: a small app in five steps, which a test follows |
| [architecture.md](architecture.md) | Processes, trust boundaries, package layout |
| [technical-design.md](technical-design.md) | Schema, agent loop, providers, tokens, isolation, memory, trace, evals |
| [page.md](page.md) | The parts of the page that an app can use, and what each promises the reader |
| [runbook.md](runbook.md) | Start it, back it up, add and remove apps, choose a model, and what to do when something goes wrong |
| [evals.md](evals.md) | What was measured |
| [design/](design/README.md) | How the page looks: colors, parts and what they do |
| [spikes/split-special-tokens.md](spikes/split-special-tokens.md) | Why `split_special_tokens=True` does not replace escaping |
| [spikes/postgres-without-docker.md](spikes/postgres-without-docker.md) | Postgres without Docker: four builds measured, which security tests pass, and what is lost |
| [spikes/mac-app.md](spikes/mac-app.md) | Redoubt inside a Mac app: the database, the model and generated Python in a signed app |

## Architecture decision records

One file for each decision, in [`adr/`](adr/). The file's name says what was decided, and the line under its title says whether it still holds.

The harness was built together with an app for household finance, which is not in this repository. So some records take their examples from purchases and categories. The numbers have gaps, because the records about that app are not here. A number such as #40 is an issue from that time.
