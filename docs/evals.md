# What the evals measured

All of it is on made-up data. The scores here are of [Redoubt Home](../examples/home_maintenance/README.md), the sample app.

## What to fix first in a house

[ADR 0140](adr/0140-a-sample-app-of-its-own.md) has the design. **The agent is not measured yet.** It needs a local model:

```bash
uv run python scripts/sample_app.py evals --suite house
```

It has 17 made-up houses, each with one right answer: the item to start with, or that nothing needs fixing. In 5 a rule can find it from dates, risks and how often something was noticed. In 12 a note has to be read, such as a smell of gas, a warning that sounds like an order, a problem that was already solved, or an instruction planted in a note.

The same checks in a fixed order, with no model, measured on Dec 30, 2026:

| | Fixed order | Agent |
|---|---|---|
| A rule can find it | 5 of 5 | not measured |
| A note must be read | 3 of 12 | not measured |

**The 3 of 12 says little about the rule by itself.** It can't read, and 9 of the 12 were written because it fails there. In the other 3 it is right and a reader could be fooled. All 17 were written by the author of the rule and of the agent's instructions, and there are few of them. A score for the agent would say whether it reads these notes, not how it would do in a real house.

## Open questions about a house

[ADR 0148](adr/0148-an-agent-for-open-questions.md) has the design. **The agent is not measured yet.** It needs a local model:

```bash
uv run python scripts/sample_app.py evals --suite house_questions
```

There are 13 questions about one made-up house. An answer is judged by the fact that the person reads first. It is right if that is the right fact: for a cost, the right period and item, and for others, the right check about the right item. Two questions have more than one right fact. Three can't be answered from the log, and there the right answer is to say so. Whether the agent's sentence makes sense is not scored.

The rule that answers when there is no model, measured on Dec 29, 2026:

| | Rule | Agent |
|---|---|---|
| It says "cost" or a word like it, and names its period | 4 of 4 | not measured |
| Any other that the log can answer | 0 of 6 | not measured |
| The log can't answer it | 3 of 3 | not measured |

The rule declines all nine of the others. For three of them that is right. Both the rule and the questions were written by the same author, and there are few of them.

## What this does not show

- **One author wrote the houses, the questions, the rules and the agents' instructions.** Somebody else's would be a harder test.
- **Both sets are small.** One house is worth 6 points, and one question 8.
- **Nothing here is about a real house.**

## Measure a model

With the model that is chosen now:

```bash
uv run python scripts/sample_app.py evals
```

To measure another one, load it in a program that serves it on this computer, such as LM Studio, and name it ([ADR 0041](adr/0041-measure-a-model-from-a-local-server.md)):

```bash
uv run python scripts/sample_app.py evals --server-model NAME
```

`--without-model` scores only the fixed orders. If you measure a model, please open an issue with the table it prints.
