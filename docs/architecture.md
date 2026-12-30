# Redoubt: Architecture

Companion to [technical-design.md](technical-design.md).

## One-paragraph version

Redoubt is one Python process on your computer (the **harness**) plus one Postgres container. The harness loads the local model with MLX on one dedicated thread, runs the agent loop, checks every tool call against capability tokens, and writes a trace for every run. The CLI runs the harness in-process. `redoubt web` is a second, long-running harness process that serves the web UI on localhost (ADR 0015); the CLI still runs on its own. The harness is a foundation that knows no domain. **Apps**, called domain packs in the code, add data and tools, and **agents** are declared specialists built on one pack's tools, added over time (ADR 0005). Generated SQL runs through a separate, read-only Postgres role per pack. Python that a model writes runs in a kernel sandbox, on a Mac only, and sees one read-only file.

## The constraint that shapes everything: MLX cannot run in Docker

MLX uses Apple's Metal GPU. Docker on macOS runs containers inside a Linux VM with no Metal access. So the harness must run **natively on the host**, not in a container.

So `compose.yaml` runs Postgres and nothing else.

## Processes and trust boundaries

```mermaid
flowchart LR
  subgraph host["Your Mac (trusted: your user account)"]
    direction LR
    cli["CLI\nredoubt ask / approve / trace"]
    web["Web UI\nNext.js static build\nserved by the harness"]

    subgraph harness["Harness process (Python 3.12, FastAPI)"]
      loop["Agent loop"]
      router["Router\nrules → local model → Command A"]
      mlx["MLX provider\nGemma 4 E4B or Command R7B, 4-bit"]
      authz["Capability check\n+ approval queue"]
      tools["Tool registry\n(supplied by the app)"]
      trace["Trace writer"]
    end

    runner["Generated Python\nsandbox-exec profile"]
    snap[("Snapshot file\nread-only, per run")]
    traces[("traces/*.jsonl\nlocal, 30-day retention")]
  end

  subgraph docker["Docker (Postgres 16)"]
    db_app[("redoubt_app role\nfull schema")]
    db_ask[("redoubt_ask role\nSELECT on ask.* views only")]
  end

  cohere["Cohere API\nCommand A\n(opt-in, synthetic data only)"]

  cli --> harness
  web --> harness
  loop --> router --> mlx
  router -. opt-in .-> cohere
  loop --> authz --> tools
  tools -- writes, after approval --> db_app
  tools -- generated SQL --> db_ask
  tools -- generated code --> runner
  runner --> snap
  loop --> trace --> traces
```

Trust boundaries, from most to least trusted:

| Boundary | What is on the inside | What stops it crossing |
|---|---|---|
| B1: your user account | Everything on the Mac | Out of scope (threat model 3) |
| B2: harness code vs model output | Harness code is trusted; anything the model emits is not | Tool registry validates every call; capability check; human approval for writes |
| B3: generated SQL | Runs as `redoubt_ask` | Postgres grants: `SELECT` on `ask.*` views only, plus query isolation (one statement, read-only transaction, timeouts), because no grant can stop a role changing its own settings. See technical-design §2. |
| B4: generated code | Runs in a child of the harness, on a Mac only (ADR 0024) | Kernel sandbox (seatbelt) |
| B5: imported data | Names, notes and other text | Marked as data in the prompt, pre-check, and it can never trigger a write on its own (B2 still applies) |
| B6: viewer vs owner | Viewer's session | Capability tokens are minted per role; viewer gets no household-write capabilities; memory targets come from the proposal row, not the payload |
| B7: other websites in your browser | Any page you visit can send requests to localhost | Host allowlist (blocks DNS rebinding), Origin + CSRF checks, plain-text rendering, strict CSP (technical-design §7a) |
| B8: a program that serves a model on this computer | What a prompt holds: questions, notes, names and rows | Off until the person chooses it. Only 127.0.0.1, and a known cloud model gets nothing (ADR 0108). What the program does with a prompt is not controlled |

The point of drawing it this way: **the model is never the security boundary.** The controls on data (approval, grants, sandbox) hold even if the model is fully hijacked by an instruction hidden in the data. They do **not** stop a hijacked model from giving a wrong answer with matching SQL, or from writing a persuasive proposal reason. The evals measure those directly (technical-design §7).

## Package layout

```
redoubt/
├── CLAUDE.md                      # the rules, for people and for coding agents
├── pyproject.toml                 # the harness's package. Each app has its own (ADR 0145)
├── compose.yaml                   # Postgres only
├── docs/
│   ├── architecture.md  technical-design.md  build-an-app.md  page.md  runbook.md
│   └── adr/
├── src/redoubt/                   # THE HARNESS. No domain knowledge.
│   ├── agents.py                  # AgentSpec, PackSpec, registry checks
│   ├── loop.py                    # agent loop, stop conditions
│   ├── messages.py                # Cohere Chat v2 shapes (pydantic models)
│   ├── tools.py                   # Tool definition, registry, effect/scope
│   ├── providers/
│   │   ├── base.py                # ModelProvider protocol, request and response shapes
│   │   ├── r7b_template.py        # Chat v2 <-> R7B template and output (no MLX import)
│   │   ├── gemma_template.py      # the same for Gemma 4
│   │   ├── conversation.py        # what must be true of a conversation for either template
│   │   ├── built_in.py            # the models that Redoubt runs itself (ADR 0144)
│   │   ├── mlx_local.py           # those models via mlx-lm
│   │   ├── one_thread.py          # the model of the web server, and changing it while it runs
│   │   ├── cohere_api.py          # Command A via httpx
│   │   ├── local_server.py        # a model that another program on this computer runs
│   │   ├── choice.py              # which local model is used (ADR 0108, ADR 0144)
│   │   └── rules.py               # "no model" provider
│   ├── routing.py                 # policy table, budget-driven degradation
│   ├── budget.py
│   ├── members.py                 # who is acting, and their role
│   ├── sessions.py                # open, join and end a session
│   ├── capabilities.py            # token mint / check / renew / revoke
│   ├── access.py                  # one run's tokens, and storing what it proposes
│   ├── signing.py                 # per-machine key, derived subkeys
│   ├── approvals.py               # proposals, approve / reject
│   ├── memory.py
│   ├── injection.py               # sanitize(), strip_controls(), the scanner
│   ├── query_isolation.py         # runs SQL as the pack's read role
│   ├── trace.py                   # trace schema + writer
│   ├── db/                        # roles, migration runner, pack discovery
│   │   └── migrations/0001_init.sql ...
│   ├── cli.py                     # `redoubt` command
│   ├── app/                       # the public interface: all that a pack may import
│   ├── surface/                   # what an app can put on the page: forms, a queue, screens and blocks
│   ├── apps.py                    # finds apps, checks their interface version, loads them
│   ├── app_file.py                # looks inside an app's file, and unpacks it
│   ├── app_command.py             # `redoubt app add|list|remove` (ADR 0146)
│   └── api/                       # FastAPI app for the web UI; page/ holds the built page (gitignored)
│       ├── app.py                 # puts the parts together, and answers errors
│       ├── guard.py               # checks every request before anything else runs
│       ├── server.py              # what endpoints share: the database, who is asking, the model
│       └── routes/                # the endpoints, one module for each subject
├── examples/home_maintenance/     # THE SAMPLE APP: small, made-up data, a package of its own
├── web/                           # Next.js, static export into src/redoubt/api/page/
└── tests/                         # the harness's own tests; they run with no app installed
    ├── test_harness_boundary.py   # enforces the import rule
    ├── garden/                    # a made-up app for them
    └── home_maintenance/          # the sample app's tests
```

### The import rule and the test that enforces it

Rule: **nothing under `src/redoubt/` may import from `examples/`, and no pack imports another pack**. Packs import the harness, never the reverse. The harness learns about packs, tools, and agents only through registration at startup.

The test (`tests/test_harness_boundary.py`) walks every `.py` file under `src/redoubt/`, parses it with Python's built-in `ast` module, and fails if any `import` or `from ... import` names `examples` or an app. No third-party linter needed.

The same test keeps a pack to the harness's public interface, `redoubt.app`, `redoubt.app.screens` and `redoubt.app.evals` ([ADR 0100](adr/0100-one-public-interface-for-apps.md)). Every other harness module can change without notice. A pack has no SQL on the harness's tables: it calls functions of that interface, and only its migrations point at them ([ADR 0103](adr/0103-no-app-sql.md)).

To build an app, follow [Build an app](build-an-app.md). To see what a whole one needs, read the sample app, [Redoubt Home](../examples/home_maintenance/README.md). `scripts/sample_app.py` runs `redoubt` with it and no other app ([ADR 0140](adr/0140-a-sample-app-of-its-own.md)). With `--app FOLDER` it runs one of yours, and `scripts/demo.py` sets up and opens the sample in one command ([ADR 0142](adr/0142-one-command-shows-it-working.md)).

A second, softer check scans harness source and SQL migrations for a short list of finance words (`transaction`, `merchant`, `category`, `amount`, `account_number`). It reports matches with file and line. It can be allowlisted per line, because the word "transaction" also means a database transaction. The import test is the real guarantee; the word scan catches drift.

The harness migrations hold only harness tables (identity, control, observability). An app's tables and its `ask.*` views are in its own migrations, which the harness runs. They run as a role that owns that app's tables and nothing else, so an app's SQL files can't read members' notes or another app's data ([ADR 0144](adr/0144-an-app-owns-only-its-own-tables.md)). **An app's Python has no such limit.** It runs inside Redoubt, with all of its rights, so install only an app whose author you trust.

`redoubt app add FILE` puts an app in `~/.redoubt/apps/` and gives it its place in the database. `redoubt app remove NAME` saves a backup and takes both away ([ADR 0146](adr/0146-add-and-remove-an-app.md)).

## How a request flows

`redoubt ask "..." --as alex`

1. The CLI resolves `alex` to a membership and opens a session. The harness makes short-lived capability tokens for that role: an owner gets tools that read and tools that propose, and a viewer only those that read.
2. If the app has a reader, code reads the question and builds the SQL. No model runs, and steps 3 to 5 are skipped.
3. Otherwise the router picks a route and records why. The loop sends the question, the tools and the member's notes to the model.
4. The model answers with a tool call. The registry checks its arguments, then the token for that tool and effect.
5. The tool runs. What it returns is cleaned by `injection.py` before the model sees it.
6. `query_isolation` runs any SQL as the app's read role, in a read-only transaction, with a 5-second timeout and a cap of 501 rows and 1 MB.
7. The answer is printed from the rows, with the SQL. The trace has every step.

A change follows the same path until step 5, where the tool's effect is `propose_write`. The tool does not write. It returns a **proposal**, and the run ends. `redoubt approve <id>`, or the page, applies it, and logs who, what and why.
