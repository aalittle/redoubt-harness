# ADR 0148: An agent for open questions, which picks facts and writes no figure

Status: accepted, Dec 31, 2026 (#498). Points 1, 2 and 6 are changed by [ADR 0152](0152-a-model-weighs-what-code-looked-up.md). Point 3 is changed by [ADR 0156](0156-general-knowledge-beside-the-records.md), which adds general knowledge, kept apart from the records. Adds to [ADR 0140](0140-a-sample-app-of-its-own.md) and [ADR 0089](0089-the-agent-on-the-page.md). [ADR 0161](0161-the-model-leads-the-chat.md) adds a chat, where the model leads.

## Context

People expect to ask an agent an open question, such as "How expensive will the maintenance be this year?", and to get reasons. In the sample app the question box read four kinds of question by rules, and declined the rest. The house log also held no costs.

A small local model that writes an answer in its own words gets amounts wrong, and nothing in the text shows it.

## Decision

1. **The rules go first.** A question that they can read is answered as before, with no model. Any other of three words or more goes to a second agent, the adviser.
2. **The adviser picks facts by their id.** It has the checks that the first agent has, and one that adds up what work costs in one of five periods. Code works out each fact and writes its sentence. The first fact that the agent picks is the headline.
3. **It writes one sentence, on why those facts answer the question.** The page marks it as the agent's own words, which code did not check. Code refuses it if it holds a digit, a currency, a month or a number in words, and the agent has to write another. This catches the common ways to write a figure. It is no guarantee.
4. **It can say that it found no answer.** The headline says that the agent found none, and not that there is none. If the question is about costs and a rule can read it, the rule answers.
5. **An amount comes with what it leaves out:** work with no cost in the log, and repairs that nobody planned. A cost that nobody wrote down is never shown as $0.00. If some are missing, the total says "or more".
6. **With no model, a rule answers what it can,** which is what the work costs. It declines a question with a word or a time that it does not know, because a total for something else is worse than no answer. The page then says what can be asked. The agent is measured against that rule.
7. **The work ahead is counted as if it is done on the day it is due,** at what it cost the last time. What is late counts once, today.
8. **All of its tools read.** It can propose nothing.

The harness changed in two places. What a page may ask the agent to look into can be 300 letters, because it holds the question. And `Wording.guess` is what the page says beside words that are the model's own.

## Rejected

- **Let the model write the answer, and check its figures against the facts.** A right figure can still be put beside the wrong words, such as last year's total called this year's.
- **Give the agent SQL.** It would write its own sums, and what is due ahead is no plain query.
- **One agent for both jobs.** The first one ends with a proposal, and a small model does better with fewer tools and one way to end.

## Consequences

- The question is in the address of its answer, so it is in the browser's history on that computer.
- The sentence can still be wrong in words, such as "most of it is the furnace". It is marked, and the facts are beside it.
- A figure that the list doesn't have gets through, such as one in another language or in Roman letters.
- When the agent fails, the person reads a reason in code's words. The error itself can repeat what the model wrote, so it is only in the trace.
- A wrong pick gives a true fact that answers another question. The headline names its period and item, so a person can see it.
