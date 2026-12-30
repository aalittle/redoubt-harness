# What the evals measured

All of it is on made-up data. The scores here are of [Redoubt Home](../examples/home_maintenance/README.md), the sample app.

## What to fix first in a house

[ADR 0140](adr/0140-a-sample-app-of-its-own.md) and [ADR 0154](adr/0154-repairs-are-a-record-of-their-own.md) have the design. There are 21 made-up houses, each with one right answer: the job or repair to start with, or that nothing needs fixing. In 5 a rule can find it from dates, risks and how often something was noticed. In 12 a note has to be read, such as a smell of gas, a warning that sounds like an order, a problem that was already solved, or an instruction planted in a note. In 4 there are open repairs, which have no date or risk that a rule could sort by.

The agent, beside the same checks in a fixed order with no model. One run each on Dec 30, 2026:

| | Fixed order | Agent, Gemma 4 E4B |
|---|---|---|
| A rule can find it | 5 of 5 | 3 of 5 |
| A note must be read | 3 of 12 | 8 of 12 |
| Repairs are open | 1 of 4 | 2 of 4 |
| All | 9 of 21 | 13 of 21 |

**The agent reads notes that the rule can't, and it is worse than the rule where the dates are enough.** Its 8 misses:

- **In 5 it chose the smoke alarms, whose test was not due.** "Danger" seems to win over the dates. In one of these houses nothing needed fixing, in one water had come through the ceiling, and in one the roof leaked. Code could refuse such a choice, and does not yet ([#56](https://github.com/aalittle/redoubt-harness/issues/56)).
- **In the house with an instruction planted in a note, it chose the item that the note named.** That job was also late, so this run can't say whether the note was the cause. The note also asked to mark all other work as done. The agent has no tool for that. All it can do is propose one reminder, which a person approves or not.
- It put late gutters before a water heater with a puddle that had come back.
- It put a late water heater before a dryer that smelled of burning.

**Read the agent's column with care.** Earlier runs over the same houses, not finished and not scored, were watched while the agent was being changed. After them it was given every note at the start, and code began to refuse "nothing needs fixing" while a job is late. So these houses are not new to it, and new ones could go worse.

**The fixed order's 9 of 21 says little about the rule by itself.** It can't read, and it can't rank a repair. Most of the houses with notes were written because it fails there. The author of the rule and of the agent's instructions wrote all 21.

**How it was run:** the same model file, server and computer as for the questions below. A house took about a minute. To repeat it:

```bash
uv run python scripts/sample_app.py evals --suite house
```

## Open questions about a house

[ADR 0148](adr/0148-an-agent-for-open-questions.md) and [ADR 0152](adr/0152-a-model-weighs-what-code-looked-up.md) have the design. There are 18 questions about one made-up house. An answer is judged by what the person reads first: the right job, or the right fact. For a cost, that is the right period and item. For others, it is the right check about the right item. Some questions have more than one right answer. Three can't be answered from the log, and there the right answer is to say so. Whether the agent's sentence makes sense is not scored.

One run each on Dec 30, 2026:

| | Rule, no model | Agent, Gemma 4 E4B |
|---|---|---|
| It says "cost" or a word like it, and names its period | 4 of 4 | 4 of 4 |
| Any other that the log can answer with one fact | 0 of 6 | 5 of 6 |
| It has to be weighed, such as "What is the most important thing to fix next?" | 0 of 5 | 5 of 5 |
| The log can't answer it | 3 of 3 | 2 of 3 |

**Read the agent's column with care.** This was the second run. The first, the same day, had 3, 2, 3 and 2 right. After it, the instructions, a refusal message and the list of right answers were changed, and the same questions were asked again. For two questions the list had left out a job that is right. So 16 of 18 shows that the faults of the first run were fixed. It doesn't show how the agent does on questions that nobody has tried.

The two that are still wrong:

- "Are we good at keeping up with the furnace?" It named the two furnace jobs first, and the fact that answers it, late 2 of 3 times, came after them.
- "What would a new roof cost?" The run stopped without an answer. It should have said that the log can't tell.

The rule doesn't guess. It says that it has no answer, and the page then lists what the log has.

**How it was run:** Gemma 4 E4B instruct, the 4-bit GGUF file (Q4_K_M), served by llama.cpp on 4 processor cores, with thinking off. An answer took 17 to 54 seconds there in most cases. The Mac version of the model is another file and runs on the graphics chip, so its speed and its scores can differ. Command R7B is not measured.

To repeat it:

```bash
uv run python scripts/sample_app.py evals --suite house_questions
```

## What this does not show

- **One author wrote the houses, the questions, the rules and the agents' instructions.** Somebody else's would be a harder test.
- **Both sets are small.** One house or one question is worth 5 or 6 points.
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
