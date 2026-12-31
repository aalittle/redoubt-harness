# ADR 0167: The chat gets a query tool for each app that a person ticks

Status: accepted, Dec 31, 2026 (#127). An exception to rule 2 of [ADR 0005](0005-agents-over-domain-packs.md): an agent only uses tools of its own app.

## Context

Several apps can be in one Redoubt ([ADR 0171](0171-several-apps-in-one-window.md)). A question about two of them had to be asked twice, once in each app. The local model is small: each table and each tool that it is told of can make it worse at the questions that it gets right today. And each app has a read role of its own, so that no query can see what isn't the app's.

## Decision

1. **A person ticks the other apps, under the field.** None is ticked at first. A conversation that looked in an app has it ticked when it is opened again.
2. **Each ticked app adds one tool, `run_query_<app>`.** It takes one SELECT and runs it as that app's read role. No query sees two apps, and no role does. To compare, the model asks twice.
3. **Only the open app's changes can be proposed.** The other apps add no `propose_` tool and no skills.
4. **The page says which app each query was put to,** and the trace has the apps that were ticked (`also_looks_in`).
5. **An app takes part only if it adds to the chat** (`PackSpec.chat`). The server refuses a name that isn't here.

## Rejected

- **One role that can read every app.** The model could join their tables, and a mistake in one query would show all of it.
- **Every app, always.** The instructions grow with each app, also for the many questions about one.
- **A model that picks the app.** That is one more step that can be wrong, and a person knows which app they mean.

## Consequences

- What was found in another app stays in the conversation. The next questions are told of it, also after the tick is taken off. A new chat starts without it.
- A chat that looked in an app holds some of its records. So it is deleted with that app, like the app's own chats, and `redoubt app remove` counts it before it asks.
- **It costs a little.** The limit was a loss of 2 of the 50 questions of [the open chat](../spikes/open-chat.md), all of them about the open app. With a second app ticked, Gemma 4 E4B got 33 right, and 35 with one app. That is just within it. So the tick stays off until a person wants it, and what is ticked is for one conversation.
