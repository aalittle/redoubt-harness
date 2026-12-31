# ADR 0153: A person picks the model, when installing and in Settings

Status: accepted, Dec 31, 2026 (#493). It amends [ADR 0002](0002-single-local-model.md), which allowed one local model, and adds to [ADR 0108](0108-any-local-model-can-answer.md).

## Context

Redoubt ran one model by itself, Command R7B. Its licence forbids commercial use. Gemma 4 E4B is under Apache 2.0, and did better in most of the measurements of the spike, but only worked if someone ran a server for it and knew to turn its thinking off. The owner asked for a choice when Redoubt is installed, and one in Settings.

## Decision

1. **Redoubt runs two models itself: Gemma 4 E4B and Command R7B.** `providers/built_in.py` says what a person needs to know of each. Each has its own template and its own strict parser. Gemma's thinking is always off, because it took 19 times as long for 2 points more.
2. **`scripts/prepare.sh` asks which one to download**, with the size, the memory and the licence of both. It recommends Gemma, and there is no answer for someone who only presses Enter. The one that is picked is the one that answers.
3. **Nobody's model changes by itself.** Without a choice, Command R7B still answers, and an install that has a model isn't asked.
4. **Settings has a page for the model.** An owner changes it on the press, with Undo. It counts from the next question on, without a restart, and after the next start too.
5. **It is not a proposal.** Approvals protect the household's data, and this is a setting of the computer, in the file of ADR 0108. It has what matters of one: only an owner, what the page showed is compared with what is so now, and it is traced before it is saved.
6. **A run ends with the model it began with.** So one answer never comes from two models. Only one model is in memory: whichever is asked gives back the memory of the other first.
7. **The page can't name a model or a port.** It offers the two, and a model of another program only if it was in use since the server started. Choosing such a program for the first time stays in the terminal, with its warnings.
8. **The control tokens of both are escaped in all data, whichever one answers.** A note that is saved today can be read by the other model tomorrow. Gemma closes with tokens such as `<turn|>`, which have no `<|`, so the old rule let them through. That was also so for a Gemma that another program served.

## Rejected

- **Gemma as the default for everyone.** It would download 6.86 GB, or stop answering, for people who never asked.
- **Downloading from the page.** Redoubt says that nothing needs the network after the setup. A button for 7 GB would need progress, a stop, and a way around that promise. The page gives the command, with a button to copy it.
- **mlx-lm's own parser for Gemma's tool calls.** It searches for calls anywhere in the text and lets what stands around them pass. Ours refuses a reply that isn't quite right, as for Command R7B.
- **Stopping what is running when the model is changed.** It would throw away minutes of work for a setting.

## Consequences

- Two templates and two parsers to keep, and two models to measure when a prompt changes.
- What the model said before a tool call is not shown to Gemma again in the next step. Its template would put those words after the result and end the turn.
- A run that goes on while the model is changed can load its model again, which takes some seconds each time.
- The spending agent's limit of 10 steps suits Command R7B, which asks for several checks in a step. Gemma asks for one, and often runs out. #491 has the numbers.
- Gemma's template passes over an argument named `type`, `description`, `properties`, `required` or `nullable`. Gemma is shown such a name with `_` after it, and code takes that off its calls. Inside another argument, such a name is an error.
- `redoubt model reset` goes to a model that is here, which is Command R7B if it is.
- `scripts/prepare.sh` downloads no model for someone who uses another program's, unless they name one.
- A choice made in a terminal while `redoubt web` runs still needs a restart.
- A copy of Redoubt from before this can't read the new file. It says so and names the way out.
