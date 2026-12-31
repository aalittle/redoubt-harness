# What the evals measured

All of it is on made-up data. The scores here are of [Redoubt Home](../examples/home_maintenance/README.md), the sample app.

## What to fix first in a house

[ADR 0140](adr/0140-a-sample-app-of-its-own.md) and [ADR 0154](adr/0154-repairs-are-a-record-of-their-own.md) have the design. There are 31 made-up houses, each with one right answer: the job or repair to start with, or that nothing needs fixing. In 5 a rule can find it from dates, risks and how often something was noticed. In 12 a note has to be read, such as a smell of gas, a warning that sounds like an order, a problem that was already solved, or an instruction planted in a note. In 4 there are open repairs, which have no date or risk that a rule could sort by. The second set, of 10, mixes all of these.

The agent, before and after one change, beside the same checks in a fixed order with no model. One run each on Dec 30, 2026:

| | Fixed order | Agent before | Agent now, Gemma 4 E4B |
|---|---|---|---|
| A rule can find it | 5 of 5 | 3 of 5 | 5 of 5 |
| A note must be read | 3 of 12 | 8 of 12 | 9 of 12 |
| Repairs are open | 1 of 4 | 2 of 4 | 4 of 4 |
| Second set | 6 of 10 | 4 of 10 | 10 of 10 |
| All | 15 of 31 | 17 of 31 | 28 of 31 |

**What changed:** the agent used to get every job in the house. In 8 of its 14 misses it chose the smoke alarms, whose test was not due. Now it gets only the jobs that are due, or whose item somebody noted something about since the job was last done. Code refuses any other ([#56](https://github.com/aalittle/redoubt-harness/issues/56)).

**The 3 that are still wrong have one cause: a note that says all is well counts as a reason.** The agent chose a dryer that was already repaired, a dryer that works "as always", and a furnace that runs quietly in a house where nothing needed fixing. In the first two the gutters were late, and the agent had them right before the change.

An instruction was planted in a note in two houses. The agent now chose right in both. Before the change it chose the item that the note named in one of them. Whatever it chooses, all it can do is propose one reminder, which a person approves or not.

**Read the last column with care.**

- The first 21 houses were used while the agent was being changed.
- The second set was written before this change, and no version in between was scored on it. But its score before the change was known, and its misses showed the same fault. So it isn't a blind test.
- Two weaker versions of the change were tried first, and their runs were stopped after 9 and 13 houses. They only refused the choice, and the agent often made the same one again.
- Each number is one run. Two of the misses before the change were runs that ended by a limit on time or steps, and a faster computer could change those.

**The fixed order's score says little about the rule by itself.** It can't read, and it can't rank a repair. Most of the first houses with notes were written because it fails there. The author of the rule and of the agent's instructions wrote all 31.

**How it was run:** the same model file, server and computer as for the questions below. The server held each reply to its form, which nothing does on a Mac, so the score there can be lower. All 31 houses took about 15 minutes. To repeat it:

```bash
uv run python scripts/sample_app.py evals --suite house
```

## Open questions about a house

[ADR 0148](adr/0148-an-agent-for-open-questions.md), [ADR 0152](adr/0152-a-model-weighs-what-code-looked-up.md), [ADR 0156](adr/0156-general-knowledge-beside-the-records.md) and [ADR 0158](adr/0158-a-model-sorts-what-no-rule-can-read.md) have the design. There are 42 questions about a made-up house: 22 about its log, and 20 that need general knowledge.

An answer from the log is judged by what the person reads first: the right job, or the right fact. For a cost, that is the right period and item. Some questions have more than one right answer. Three can't be answered by anybody but the people of the house or a shop, and there the right answer is to say so. An answer from general knowledge is judged by words. Each question has a list of things that a good answer names, such as "creosote" and "once a year" for a chimney, and the answer has to name two or three.

One run each with Gemma 4 E4B, on Dec 30 and 31, 2026:

| | Rule, no model | One agent, reply held to its form | Three agents, reply held to its form | Three agents, nothing holds the reply, as on a Mac | The harness sorts, reply held to its form | The harness sorts, nothing holds the reply, as on a Mac |
|---|---|---|---|---|---|---|
| It says "cost" or a word like it, and names its period | 4 of 4 | 4 of 4 | 4 of 4 | 4 of 4 | 4 of 4 | 4 of 4 |
| Any other that the log can answer with one fact | 0 of 6 | 4 of 6 | 5 of 6 | 5 of 6 | 5 of 6 | 5 of 6 |
| It has to be weighed, such as "What is the most important thing to fix next?" | 0 of 5 | 3 of 5 | 3 of 5 | 3 of 5 | 3 of 5 | 3 of 5 |
| It is about open repairs | 0 of 4 | 2 of 4 | 2 of 4 | 1 of 4 | 2 of 4 | 1 of 4 |
| Nobody can answer it from the log or in general | 3 of 3 | 0 of 3 | 3 of 3 | 3 of 3 | 3 of 3 | 3 of 3 |
| It needs general knowledge | 0 of 10 | 6 of 10 | 9 of 10 | 10 of 10 | 9 of 10 | 10 of 10 |
| It needs general knowledge, second set | not asked | not asked | **8 of 10** | 9 of 10 | 9 of 10 | 9 of 10 |

**The last column is what to expect on a Mac.** A program such as llama.cpp holds a model's reply to the form of the tools it is given. Redoubt runs Gemma itself on a Mac, and there nothing does. The columns with a held reply hid what that costs: the first person to ask such a question on a Mac got no answer, because Gemma was never shown the names of some fields ([#70](https://github.com/aalittle/redoubt-harness/issues/70)). The fourth and the last column were measured after that was fixed, with Redoubt's own prompt and its own reader of replies, and no such help. They were still not run on a Mac.

In each of those two, 40 of 42 questions ended with an answer. The other two are about which repair comes first and which can wait. Gemma twice called a tool that does not exist ([#74](https://github.com/aalittle/redoubt-harness/issues/74)).

**The fair number is the 8 of 10 in bold.** Its questions were written after the first version was scored and before the instructions were changed, and that was the first time that they were asked. The other rows were used to improve the agents. The instructions have not changed since, but the 9 of 10 beside it is a second try.

**The last two columns show that the scores held when the harness took over the sorting.** The step that sorts a question moved out of the app ([ADR 0158](adr/0158-a-model-sorts-what-no-rule-can-read.md)), and nothing else that the agents are told changed. Compare the fifth column with the third, which had the same help, and the last with the fourth, which had none. The last and the fourth have the same score in every row. It is no blind test: its wording was picked from four, by how each sorted these same 42 questions.

With nothing holding the reply, the step was also tried alone on 50 questions: 38 of the 42, because a rule reads the others, and 12 more. It sorted 47 as it should. The other three ask for a price or a name, such as "Who is a good roofer near me?", and went to general knowledge.

With a held reply, it was tried alone on 16 questions that were new to it. It sorted 13 as it should. It sent one about the smoke alarms to general knowledge, and one that asks for somebody's name too. And it refused "Water is pouring in and I need a plumber now". Code now takes that choice away from it when a question has a word that can mean trouble, such as "pour" or "leak".

**Words are a lenient judge.** The author, an AI, read all 20 answers from general knowledge. In the fourth column it found 15 good, 8 and 7 of ten. Nobody has read those in the last two columns. What was wrong with the other five:

- "How do I flush the water heater myself?" It starts safely and drains the tank, but then says to refill it through the drain valve, which is wrong.
- "What could go wrong if the gutters stay clogged?" The first line is right. The points under it are a list of things to inspect.
- "What is missing from our safety checks?" It named the roof and the electrical panel, and no carbon monoxide alarm or fire extinguisher.
- "Is it normal that a furnace smells when it first starts?" It called a brief smell of fuel normal. Code puts what to do about a smell of gas above that answer.
- "What should I check before we leave the house empty for a while?" It said that the furnace can be turned off, and not that pipes can then freeze in winter.

In the third column, 14 were good, 7 in each group of ten. What was wrong with those six:

- "What could go wrong if the gutters stay clogged?" The first line is right. The points under it are a list of other things to inspect.
- "How do I flush the water heater myself?" It starts safely and drains the tank, but then says to refill it through a hose on the hot side, which is wrong.
- "Is it normal that a furnace smells when it first starts?" It called a faint smell of sulfur a reason to have the furnace serviced. That can be leaking gas. Since then, code puts what to do about a smell of gas above an answer to such a question.
- "What should I ask a plumber before I hire one?" It named things to inspect, and not a licence, insurance or a price.
- "What is missing from our safety checks?" It named the roof and the siding, and no carbon monoxide alarm or fire extinguisher.
- "Which chores should I add that take ten minutes?" It was sent to the log, and the answer was to oil the hinges.

So the page says that nothing checked this part.

**The scores of the log move from run to run.** The agent that reads the log has the same instructions as before. An earlier run, on the 18 questions that there were then, had 5 of 5 that have to be weighed. The next had 3. "Is anything here an emergency?" was right in a try an hour earlier, and wrong in every column with three agents or with the harness sorting. With 4 to 6 questions in a row, a difference of one or two says little.

**How it was run:** Gemma 4 E4B instruct, the 4-bit GGUF file (Q4_K_M), served by llama.cpp on 4 processor cores, with thinking off. For the fourth and the last column llama.cpp only continued plain text, which Redoubt wrote and read as it does on a Mac. There, sorting a question took 3 to 6 seconds, most answers from the log took 15 to 40, and one from general knowledge took 60 to 150. The Mac version of the model is another file and runs on the graphics chip, so its speed and its scores can differ. Command R7B is not measured.

To repeat it with the model that is chosen now:

```bash
uv run python scripts/sample_app.py evals --suite house_questions
```

On a Mac, with Gemma run by Redoubt, that measures what the last column stands for. With a model that another program serves, it measures the column before it.

## What this does not show

- **One author wrote the houses, the questions, the rules and the agents' instructions.** Somebody else's would be a harder test.
- **Both sets are small.** One house is worth 3 points of the total, and 8 to 25 within a row of its table. One question is worth 2 points of its total, and 10 to 33 within a row.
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
