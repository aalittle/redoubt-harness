# ADR 0089: The page offers the agent beside the figure, and labels what it chose

Status: accepted, Dec 31, 2026 (#304). Builds on ADR 0085 and [ADR 0071](0071-show-the-model-loading-and-working.md). ADR 0117: Overview offers only the last full month. The labels in point 2 now read "Chosen by the model" and "Added up by code". [ADR 0161](0161-the-model-leads-the-chat.md) adds a chat, where the model leads.

## Context

The spending agent ran only in the terminal. On the page, some words come from a model and most come from code, and nothing said which. The agent also has no score on a real model yet, so the page must not make it look proven.

## Decision

1. **It is offered where the question comes up.** Overview names the latest full month that was at least 5% over a usual one, with a button. The other such months are in a list. There is no menu item, and no name or face but "Spending agent".
2. **Two labels, everywhere it works**: "Agent" on what the model chose, "Calculated" on what code found. Each has a word and a shape, so that nobody has to tell them by colour.
3. **Nothing starts by itself.** A person presses a button, or asks "Why was November higher?" in Ask. Opening an address, a reload and Back only show what there is.
4. **Fixed rules tell whether a typed question is the agent's.** The whole question must have one of a few shapes, with one month in it and no word left over. "Why were groceries higher in November?" is not: the agent looks at whole months, and would answer something else.
5. **Each check is shown when it is done**, under the progress of ADR 0071. **Stop** ends the run between two steps. The loop asks `stopped` where it checks the time, and the trace ends with "stopped".
6. **The answer is kept in the server's memory**, for the member who asked, until the server stops. The trace keeps the steps. Nothing is written to the database.
7. **Any member may ask.** The agent reads what they may read, and changes nothing. Only the one who asked can see the answer or stop it.
8. **With no model, or when the agent doesn't finish, the checks run in a fixed order**, and the answer says so and is labelled "Calculated".
9. **Settings shows its own scores**, from the newest `months` run that had a model, and "Not measured yet" until there is one.

## Rejected

- **Looking into each month by itself, after an import.** The answer would be ready, but nobody asked, and it would hold the model while a person wants it for something else.
- **A chat window with the agent.** It answers one kind of question, and a chat promises more.
- **Letting the agent write the summary.** ADR 0085 says why.
- **Storing the answers.** They would be out of date after the next import. It can come with a way to say if an answer was right.

## Consequences

- One question at a time on one computer. A second one is refused with a message.
- A stop waits for the model's current reply, which can take some seconds.
- An answer can be older than the data. The page shows its time and offers to look again.
- The months here count travel, and the rest of Overview doesn't. A trip is one of the reasons to look for, and the page says that travel counts.
- While a run is going, the line at the bottom of the page can't confirm its three promises for it yet.
