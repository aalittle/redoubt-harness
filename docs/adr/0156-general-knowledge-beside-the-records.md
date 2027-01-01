# ADR 0156: An answer can hold the model's general knowledge, kept apart from the records

Status: accepted, Dec 31, 2026 (#54). Changes point 3 of [ADR 0148](0148-an-agent-for-open-questions.md), and changes what point 4 of [ADR 0152](https://github.com/aalittle/redoubt-harness/blob/main/docs/adr/0152-a-model-weighs-what-code-looked-up.md) says of an agent that did not finish. [ADR 0158](0158-a-model-sorts-what-no-rule-can-read.md) moves the sorter of point 6 into the harness.

## Context

"What regular work is missing from my list?" can't be answered by pointing at the list. The answer is what a model knows about houses, beside what the log says about this one. ADR 0148 let the model write one sentence, with no figure in it. "Clean the gutters twice a year" was refused, the second refusal ended the run, and the page then listed every fact in the log.

A small model knows a lot in general. Refusing all of it made the agent safe, and no use for such a question.

## Decision

1. **An answer has two parts, and each has its own label.** What the records say is written by code, as before. What the model knows in general is in its own words, under "What the model knows in general", with a line that says nothing checked it. The first line of such an answer is the model's too, and is marked so. An app whose own code wrote that line sets `Found.records_first`, and what the records say then comes first (#100).
2. **The harness has the check and the label.** An app gives the model's points to `general_knowledge`, and puts what comes back in `Found.general`. The page draws it the same way for every app.
3. **In that part the model may name an interval or a count,** such as "every fall" or "about 10 years". What looks like a claim about the person's own records is left out: an amount of money, a date, a year since 2000 that the person didn't type, or a figure in a sentence about "your log" or "your roof was". So is a link, an address or a phone number, which a note in the records could have planted.
4. **A point that breaks the rule is left out and counted, and the rest is shown.** A refusal uses up one of a run's two chances, and a small model often repeats what was refused. The answer says how many were left out, and why. If none is left, the model gets one more try.
5. **The model names jobs and facts by id, as before.** An id that isn't in the log is passed over here, because this answer doesn't rest on it.
6. **Three small agents, each with one task.** The sorter reads only the question and the names of the things in the house. It says who gets it: the adviser, who reads the log as before, or the explainer, who answers from general knowledge. If the adviser finds that the log can't answer, it passes the question on. If the sorter fails, the adviser gets it. Every run is in the trace, and an answer links to the one before it.
7. **The agent that reads the log keeps its instructions, word for word.** One agent for both was built first. It then got worse at questions about the log, and it wrote about the question instead of answering it. Asking the adviser also to say what a question is about made it put a late furnace before a leaking water heater. [What was measured](../evals.md#open-questions-about-a-house) has the numbers.
8. **What the log has already is no answer to "what is missing".** For each point the model says whether the log has it, and code drops those that it has. When it was only told so in words, Gemma 4 E4B listed the jobs that were there already.
9. **What code can answer, code answers.** A question that a rule can read never gets here. A total of costs that the adviser fails to give is added up by a rule, and the explainer is not asked for it.
10. **One bad sentence no longer ends a run.** ADR 0148 refuses a figure in the adviser's sentence. The second time, code leaves the sentence out and says so, and what it looked up still answers the question. To ask what a thing costs that isn't in the log is no mistake either: the tool says that the log has none.
11. **A model that fails says so in one sentence.** What the log has is folded away under it.

## What it can't do

The check reads words, and words can get past it. "Your boiler is old" has no figure and may be wrong. A wrong fact about houses in general isn't caught at all. So the label says that nothing checked this part, and nothing in it is added to the records. The trace of the run holds all that the model wrote, also what was left out.

## How it fits with a Chat page

[Issue 8](https://github.com/aalittle/redoubt-harness/issues/8) plans a page for conversation: follow-ups, a person's own instructions and files, and no app needed. Ask answers one question about an app's records. The Chat page can use the same label and check for what its model says.

## Rejected

- **Let the model write everything, the records included.** Then an amount that it made up looks like one that code added up.
- **One agent, or an adviser that also sorts.** Both were tried. See point 7.
- **Refuse any figure, as before.** How often to do something is most of what a person asks about.
- **Mark each sentence as checked or not.** Two parts are easier to read than a label on every line.
- **Look it up on the web.** Redoubt works with no network, and a search would send out what is in the records.

## Consequences

- Every open question waits for the sorter first, which took 3 to 6 seconds on 4 processor cores. A question about costs that a rule can read skips it. An answer from general knowledge took a minute or more there, because the model writes more.
- `Found` has two new fields with defaults, so apps made for this version still work.
- [What was measured](../evals.md#open-questions-about-a-house) has the first scores.
