# ADR 0108: Any model served on this computer can answer

Status: accepted, Dec 31, 2026. Amends [ADR 0041](0041-measure-a-model-from-a-local-server.md), which allowed such a model only for measuring, and [ADR 0002](0002-single-local-model.md).

## Context

Only Command R7B could run an app, through mlx-lm, so only on a Mac with Apple's chip. Someone who already has a model in LM Studio, llama.cpp or Ollama could measure it and not use it.

A program on this computer is not proof that the model is on this computer. Two were checked on December 28, 2026:

- **Ollama** serves cloud models at the same local address. Its source names them with `:cloud` or `-cloud` at the end, lets a copy of one have any name, and says in `/api/show` where a model runs (`remote_host`).
- **LM Studio** has LM Link, which runs a model on a linked computer and answers as if it were local. Its documentation names nothing in the API that tells the two apart.

## Decision

1. **`redoubt model use NAME --port PORT` chooses the local model for everything**: questions, suggestions, agents and evals. `status`, `list` and `reset` go with it. It takes effect only if the program offers that model.
2. **The choice is a name and a port, never an address.** It is kept in `~/.redoubt/model.json`, and not in `.env`, so that a screen can set it later without touching a file of passwords. Making it is traced.
3. **A choice that can't be read is an error.** Going back to Command R7B by itself would let a model answer that the person didn't choose.
4. **A model known to be a cloud model gets nothing.** Its name is checked, and before every question the provider asks Ollama's `/api/show` what the name stands for. Only the name is sent. It is asked each time, because a name can come to mean another model.
5. **An answer must come from the chosen model.** Before every question the program must still list it, and the answer must carry its name.
6. **Redoubt says what it can't see.** The command says that the program gets your data and could pass it on. The trace and the Agent screen name the model. The promise that no question went to a cloud model shows "Can't confirm" for a day with questions meant for it, because a tick may only stand for what was checked (ADR 0017).
7. **Command R7B stays the default.** Changing it needs its own decision, with numbers.

## Rejected

- **Any address, with a warning.** As in ADR 0041.
- **Only programs that can prove the model is here.** None of the three can, so it would mean no choice at all.
- **A tick in the promise, because Redoubt itself sent nothing out.** The promise is about cloud models, and Redoubt would not know.
- **Starting or stopping the other program.** Each has its own way, and it belongs to the person.

## Consequences

- An app can run without a Mac. Installing and starting the other program is the person's work for now.
- A program could lie, and a proxy that Redoubt doesn't know could pass a request on. Whoever installs such a program decides that.
- On a computer that several people use, another account could listen on the port while the program is off. Redoubt would send it questions. The name of the model is checked, and that is easy to fake.
- A program that lists and repeats a name while another model answers can't be caught.
- Prompts were written and measured for Command R7B. Another model may do better or worse, and the command says that it was not measured.
- Each question costs two more requests to this computer, a few milliseconds.
- The page can't tell loading from working for these models, so it shows "working" for both.
