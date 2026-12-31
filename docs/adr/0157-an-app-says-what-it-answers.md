# ADR 0157: An app says once what it answers, and what it won't

Status: accepted, Dec 31, 2026 (#59). Adds to [ADR 0005](0005-agents-over-domain-packs.md), [ADR 0152](0152-a-model-weighs-what-code-looked-up.md) and [ADR 0156](0156-general-knowledge-beside-the-records.md). The interface is at version 8 since the last part of [ADR 0151](0151-the-page-has-no-parts-for-one-subject.md), and not for this.

## Context

A person can't tell what they may ask. The Ask page had one flat list of examples. Some of them were answered by a rule, some took a model a minute, and nothing said which. "What can you do?" was read as a question about the records. A question that the records can never answer, such as what a house is worth, still started an agent.

What an app is for was written in its agents' instructions, its examples, its README and its tests. Nothing kept those the same.

## Decision

1. **An app declares a `Purpose`:** a description in one sentence, the kinds of question it answers with examples, and its limits.
2. **There are four kinds, by what an answer rests on.** `LookUp` is the records, read by rules. `Judge` is the records, weighed by a model. `Advise` is what the model knows in general. `Act` is a change that a person approves. The harness has the words for them, so they mean the same in every app.
3. **A limit has a question, why the app can't answer it, and a better question.** A typed question that meets it is refused before any rule or agent gets it, on the page and in the terminal, also with `--model-sql`. An old address or an earlier question still opens what it opened, and a follow-up about an answer is not compared.
4. **"What can you do?" is answered from the same declaration.** So are the groups on the Ask page.
5. **A limit is matched by its words:** the question that the app wrote, or another way to ask it that the app listed, without a few words such as "the" and "my". One more word makes it another question. A refusal by mistake is worse than an agent that has to decline, and a wider match could stand before a warning: "I smell gas. Which plumber should I call?" has to get through.
6. **The harness doesn't start with a promise that nothing keeps,** such as `LookUp` by an agent with no reader, `Act` with a kind of change that the app doesn't have, or an example that a limit refuses.
7. **`unkept(pack)` tries every example,** for an app's own tests. It says where each goes. Which agent a model picks, and how good its answer is, is for `redoubt evals`.
8. **An example can hold a name from the records,** as in "What work was last done on the {item}?". It is read when the page asks, and an example with no name to fill in is left out.
9. **It is optional.** An app without it works as before, so the interface stays at version 7.

## What it isn't

It is no security control. It gives no agent any access and takes none away. An agent's tools, the read role and approvals do that. A limit that a person asks in other words reaches the agents, which can still say that they have no answer.

## Rejected

- **Write it in each agent's instructions only.** Then no code can show it or test it.
- **Refuse on a phrase, such as "house worth".** "Is the crack in the house worth fixing?" has it too.
- **Refuse by meaning, with a model.** This needs a model for every question, and a small one is wrong some of the time. It can come with the step that sorts questions (#60), if the scores hold.
- **A required field.** An app with one screen and no questions has nothing to say.

## Consequences

- An app that states a `Purpose` no longer uses `Wording.example` and `Wording.examples`.
- A trace has one new field, `instead`, on a reading that was refused.
- The declaration can still be wrong about how good an answer is. Only a score says that.
