# ADR 0168: An app gives the chat checks that its code works out

Status: accepted, Dec 31, 2026 (#122)

## Context

In the chat, the model writes a query for each question ([ADR 0161](0161-the-model-leads-the-chat.md)). The small local model gets some of those wrong where the app has code that gets them right: what is late, what next year will cost, all there is about one thing. It then says something false in a sure voice.

## Decision

1. **An app can give the chat checks**, `ChatPart.checks`. A `Check` is a name, what it is for, its arguments and a function. The model sees it as one more tool beside the query.
2. **A check only reads.** Its effect is `read`, and it runs as the app's read role like a query does.
3. **It is a step like a query**, in the trace and on the page, with its rows.
4. **What a check is for also says what it isn't for.** The first version didn't, and the model used the costs of a year for an average and for half a year.
5. **Only the open app's checks are there.** An app that is ticked beside it ([ADR 0167](0167-a-query-tool-for-each-app.md)) adds its query tool alone, because each tool costs a little.

## Rejected

- **Code that picks the check from the words of the question.** That is what Ask does, and it understands few questions.
- **More examples of queries in the instructions.** They grow with each kind of question, and the model still has to get the query right.

## Consequences

- On the 50 questions of [the open chat](../spikes/open-chat.md), Gemma 4 E4B got 38 right with three checks and 35 without. Runs of one version differ by a few questions, and the text of the checks was changed after a first run of the same questions, so this shows little more than that it isn't worse.
- The model can still use a check for the wrong question. It gave the cost of the whole year for the first half of it.
- An app has to keep its checks to a few.
