# ADR 0156: An answer can hold the model's general knowledge, kept apart from the records

Status: proposed (#54). Changes point 3 of [ADR 0148](0148-an-agent-for-open-questions.md), and changes what point 4 of [ADR 0152](0152-a-model-weighs-what-code-looked-up.md) says of an agent that did not finish.

## Context

"What regular work is missing from my list?" can't be answered by pointing at the list. The answer is what a model knows about houses, beside what the log says about this one. ADR 0148 let the model write one sentence, with no figure in it. "Clean the gutters twice a year" was refused, the second refusal ended the run, and the page then listed every fact in the log.

A small model knows a lot in general. Refusing all of it made the agent safe, and no use for such a question.

## Decision

1. **An answer has two parts, and each has its own label.** What the records say is written by code, as before. What the model knows in general is in its own words, under "What the model knows in general", with a line that says nothing checked it. The first line of such an answer is the model's too, and is marked so.
2. **The harness has the check and the label.** An app gives the model's points to `general_knowledge`, and puts what comes back in `Found.general`. The page draws it the same way for every app.
3. **In that part the model may name an interval or a count,** such as "every fall" or "about 10 years". What looks like a claim about the person's own records is left out: an amount of money, a date, a year since 2000 that the person didn't type, or a figure in a sentence about "your log" or "your roof was". So is a link, an address or a phone number, which a note in the records could have planted.
4. **A point that breaks the rule is left out and counted, and the rest is shown.** A refusal uses up one of a run's two chances, and a small model often repeats what was refused. The answer says how many were left out, and why. If none is left, the model gets one more try.
5. **The model names jobs and facts by id, as before.** An id that isn't in the log is passed over here, because this answer doesn't rest on it.
6. **A second agent writes it, with that one task.** The first agent, the adviser, still looks in the log. If it finds that the log can't answer, the explainer gets the question and the same facts. It has two tools: one to explain, and one to say that it can't. One agent for both was built first and measured. It got worse at questions about the log, and it wrote about the question instead of answering it. Both runs are in the trace, and the answer links to both.
7. **An answer from the log says what it is about.** The adviser has to name it: this house, or houses in general. In the second case, code passes the question on. Before that, it answered "What do people forget to maintain?" with what is late here.
8. **What the log has already is no answer to "what is missing".** For each point the model says whether the log has it, and code drops those that it has. When it was only told so in words, Gemma 4 E4B listed the jobs that were there already.
9. **What code can answer, code answers.** A question that a rule can read never gets here. A total of costs is added up by code, also when the model tried to explain it.
10. **One bad sentence no longer ends a run.** ADR 0148 refuses a figure in the adviser's sentence. The second time, code leaves the sentence out and says so, and what it looked up still answers the question. To ask what a thing costs that isn't in the log is no mistake either: the tool says that the log has none.
11. **A model that fails says so in one sentence.** What the log has is folded away under it.

## What it can't do

The check reads words, and words can get past it. "Your boiler is old" has no figure and may be wrong. A wrong fact about houses in general isn't caught at all. So the label says that nothing checked this part, and nothing in it is saved.

## How it fits with a Chat page

[Issue 8](https://github.com/aalittle/redoubt-harness/issues/8) plans a page for conversation: follow-ups, a person's own instructions and files, and no app needed. Ask answers one question about an app's records. The Chat page can use the same label and check for what its model says.

## Rejected

- **Let the model write everything, the records included.** Then an amount that it made up looks like one that code added up.
- **Sort the questions with a run of its own, before anything else.** Every question would wait for it, and most need the log.
- **Refuse any figure, as before.** How often to do something is most of what a person asks about.
- **Mark each sentence as checked or not.** Two parts are easier to read than a label on every line.
- **Look it up on the web.** Redoubt works with no network, and a search would send out what is in the records.

## Consequences

- Such an answer takes two runs, and the second writes more. On a slow computer that is a minute or two.
- `Found` has two new fields with defaults, so apps made for this version still work.
- [What was measured](../evals.md#open-questions-about-a-house) has the first scores.
