# ADR 0158: The harness lets a model say who gets a question that no rule can read

Status: accepted, Dec 31, 2026 (#60). Adds to [ADR 0157](0157-an-app-says-what-it-answers.md), and changes point 6 of [ADR 0156](0156-general-knowledge-beside-the-records.md): the sorter was Redoubt Home's, and is now the harness's.

## Context

Redoubt Home has two agents for open questions. One reads the house log, and one knows houses in general. A small agent of its own said which gets a question. Any app with two kinds of answer needs that step, and would have to write it, word it and measure it again.

ADR 0157 also left a gap. A limit is matched by its words. "What could I sell the house for?" is the same question as "What is my house worth?", and it still started two agents that had no answer.

## Decision

1. **The harness has the step.** An app calls `sort_question(question, pack, ...)`, and gets back whose question it is, or the limit that it meets.
2. **The order is fixed.** First come the limits, compared by their words. Then come the app's rules. A model is asked last, and only about what is left. The harness does the first before an app sees the question. The app calls the step where its rules end, because only the app knows whether a rule can read a question. Home's rule about costs is one that the page doesn't know.
3. **The choices come from the app's `Purpose`.** They are the agents under `Judge` and `Advise`, and the limits. `gets` says in a few words which questions an agent is for. Without it, the agent's own description is used. `LookUp` is no choice, because the rules had their go. `Act` is none, because a change should start with what a person asks for, and not with a guess.
4. **The model gets the question and names from the records,** such as the things in a house. It has one tool, which only notes the choice. It gets the names as data, like every tool result.
5. **If the model makes no choice, the first agent under `Judge` gets the question.** With no model at all nothing is sorted, and the app's page says that the question needs one.
6. **The model may refuse only a question of one part.** "I smell gas. Which plumber should I call?" met the limit about plumbers, whatever the instructions said. So code looks for a second part: anything after a mark such as a full stop, a comma or a dash, or after a line break. It also looks for the app's `urgent` words, such as "leak", because "The ceiling is dripping which plumber should I call" has no mark. If it finds either, the limits are no choice.
7. **A refusal by the model says what it took the question for.** The page has the limit's reason, the question that the model thought it was, and the better question as a button. What an app says first whoever answers, such as Home's warning about gas, stands above it.
8. **The choice is in the trace.** The step is a run of its own, by `question_sorter`, and its tool call says who got the question or which limit it met. If the model made no choice, the run ends in an error, and the next run in the trace is by the agent that got the question. An answer links to the run before it.

## What was measured

With the same model and the same 42 questions, the scores held: 17 of 22 about the log, as before, and 18 of 20 that need general knowledge, after 17. Of the 3 that nobody can answer, a model now refuses 2 in a few seconds, with a better question. [What the evals measured](../evals.md#open-questions-about-a-house) has the rest.

## Rejected

- **Sort in the harness before the app is asked.** Then a model runs for questions that a rule of the app can read, and a wrong choice takes the place of a right rule.
- **The model picks a rule or a change too.** More choices make a small model worse, and a wrong one here starts something nobody asked for.
- **Only instructions against refusing an emergency.** Three wordings were tried, and Gemma 4 E4B refused the question about gas with each.
- **No limits among the choices.** It is safer still. But then a question that nobody can answer takes a minute or more, and gets no better question.

## Consequences

- It is no security control. Whoever gets the question has its own tools, and no more.
- `urgent` is a list of words, and a list has gaps. The page also says which question the model took it for, so that a person can see that it is wrong.
- `Found` has one new field, `instead`, `Judge` and `Advise` have `gets`, and `Purpose` has `urgent`. All have defaults, so the interface stays at version 8.
- An app that has its own sorter keeps working.
