# ADR 0152: A question that needs judgment goes to a model, which weighs what code looked up

Status: accepted, Dec 31, 2026 (#31). Changes points 1, 2 and 6 of [ADR 0148](0148-an-agent-for-open-questions.md). Added to by [ADR 0156](0156-general-knowledge-beside-the-records.md), which also changes what point 4 says of an agent that did not finish.

## Context

"What is the most important thing to fix next?" was read by a rule. The rule saw "next", passed over "most important", and listed every job by how late it was. Hinges that were 105 days late came first. A water heater with a puddle that had come back was fourth. The list looked like an answer, and it was the answer to another question.

The agent for open questions never got it, and it could not have named a job: it could only pick facts.

## Decision

1. **A rule answers only when it knows every word.** Each list has the words that ask for it, and there is a short list of words that change nothing, such as "the" and "which". Verbs from an item's own work count too, so "When was the furnace filter last changed?" is still a rule's. Anything left over, such as "important", "should", "not" or "March", sends the question on. A person who corrects the reading has seen it, and then the rule answers.
2. **The agent can answer with jobs, in order.** It names them by id, such as `J4`. Code writes the name, how late it is, what is at risk, and the notes behind it. The model's one sentence is marked as its own, as before.
3. **Code looks up the notes before the model starts.** With a tool for each item's notes, Gemma 4 E4B asked for one at a time and ran out of its 8 steps. A house log is small enough to give at once. The page marks as the agent's choice only what it asked for itself.
4. **With no model, the page says that nothing weighed the question.** It lists the facts, the most late first, and says that this is not what matters most. The same goes for an agent that did not finish. A rule still answers what the work costs.
5. **Dates are in words.** "Due in 15 days" replaces "-15" under "days late".

## Rejected

- **A list of judgment words, such as "important" and "worry".** It misses every word that nobody thought of, and a typing mistake. What a rule does know is a list that can be finished.
- **Send every question to the model.** "What is late?" has one right answer. Code gives it at once, and a model can only get it wrong.
- **Let the fixed order of ADR 0140 answer when there is no model.** It would name a job for a question that nobody read.
- **Have the model write the answer.** ADR 0148 says why not.

## Consequences

- A plain question in unusual words now waits for the model, or gets the facts and no answer. That is slower, and not wrong.
- What the agent gets grows with the log. An app with a large one needs a tool that searches.
- [What was measured](../evals.md#open-questions-about-a-house) has the scores.
