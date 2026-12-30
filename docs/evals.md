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

[ADR 0148](adr/0148-an-agent-for-open-questions.md), [ADR 0152](adr/0152-a-model-weighs-what-code-looked-up.md) and [ADR 0156](adr/0156-general-knowledge-beside-the-records.md) have the design. There are 42 questions about a made-up house: 22 about its log, and 20 that need general knowledge.

An answer from the log is judged by what the person reads first: the right job, or the right fact. For a cost, that is the right period and item. Some questions have more than one right answer. Three can't be answered by anybody but the people of the house or a shop, and there the right answer is to say so. An answer from general knowledge is judged by words. Each question has a list of things that a good answer names, such as "creosote" and "once a year" for a chimney, and the answer has to name two or three.

One run each on Dec 30, 2026, with Gemma 4 E4B:

| | Rule, no model | First version, one agent | This version, three agents |
|---|---|---|---|
| It says "cost" or a word like it, and names its period | 4 of 4 | 4 of 4 | 4 of 4 |
| Any other that the log can answer with one fact | 0 of 6 | 4 of 6 | 5 of 6 |
| It has to be weighed, such as "What is the most important thing to fix next?" | 0 of 5 | 3 of 5 | 3 of 5 |
| It is about open repairs | 0 of 4 | 2 of 4 | 2 of 4 |
| Nobody can answer it from the log or in general | 3 of 3 | 0 of 3 | 3 of 3 |
| It needs general knowledge | 0 of 10 | 6 of 10 | 9 of 10 |
| It needs general knowledge, and was never tried before | not asked | not asked | **8 of 10** |

**The last row is the fair one.** Its questions were written after the first version was scored and before the instructions were changed, and this was the first time that they were asked. The other rows were used to improve the agents.

**Words are a lenient judge.** The author, an AI, then read all 20 answers from general knowledge, and found 14 good, 7 in each group of ten. What was wrong with the other six:

- "What could go wrong if the gutters stay clogged?" The first line is right. The points under it are a list of other things to inspect.
- "How do I flush the water heater myself?" It starts safely and drains the tank, but then says to refill it through a hose on the hot side, which is wrong.
- "Is it normal that a furnace smells when it first starts?" It called a faint smell of sulfur a reason to have the furnace serviced. That can be leaking gas. Since then, code puts what to do about a smell of gas above an answer to such a question.
- "What should I ask a plumber before I hire one?" It named things to inspect, and not a licence, insurance or a price.
- "What is missing from our safety checks?" It named the roof and the siding, and no carbon monoxide alarm or fire extinguisher.
- "Which chores should I add that take ten minutes?" It was sent to the log, and the answer was to oil the hinges.

So the page says that nothing checked this part.

**The scores of the log move from run to run.** The agent that reads the log has the same instructions as before. An earlier run, on the 18 questions that there were then, had 5 of 5 that have to be weighed. This one had 3. "Is anything here an emergency?" was right in a try an hour earlier, and wrong here. With 4 to 6 questions in a row, a difference of one or two says little.

**How it was run:** Gemma 4 E4B instruct, the 4-bit GGUF file (Q4_K_M), served by llama.cpp on 4 processor cores, with thinking off. There, sorting a question took 3 to 6 seconds, most answers from the log took 15 to 40, and one from general knowledge took 60 to 150. The Mac version of the model is another file and runs on the graphics chip, so its speed and its scores can differ. Command R7B is not measured.

To repeat it:

```bash
uv run python scripts/sample_app.py evals --suite house_questions
```

## What this does not show

- **One author wrote the houses, the questions, the rules and the agents' instructions.** Somebody else's would be a harder test.
- **Both sets are small.** One house is worth 6 points, and one question 2.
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
