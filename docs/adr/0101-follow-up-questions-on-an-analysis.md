# ADR 0101: Follow-up questions on an analysis

Status: accepted, Dec 31, 2026 (#351). Builds on ADR 0085 and [ADR 0089](0089-the-agent-on-the-page.md), which rejected a chat window. The page and the server have the place to ask. The rules and the agent that answered, with `look_up`, were the finance app's, and the sample app has none.

## Context

An analysis ended with its answer. The next question ("and in October?", "why was insurance so high?") had to be asked in Ask, which knows nothing of the analysis, so the person had to say the month and the category again.

## Decision

1. **There is a place to ask under every analysis**, of a month and of a category. The questions and their answers stay under it, in order. Three questions are offered as buttons.
2. **What a question leaves out comes from the question before it, or else from the analysis.** "And in October?" repeats the last question for October. "What about Dining?" repeats it for Dining. "Everything" goes back to what the analysis is about. A month without its year is the one nearest to the months being talked about.
3. **Rules read the plain questions, at once.** The whole question must have one of a few shapes, once its names, its months and the words that join them are gone. A word that is left over sends it to the model, and is never dropped.
4. **The local model reads the rest.** It gets one tool, `look_up`: what to show (a total, a count, purchases, stores, categories or months), and a category, a store and a month if the question names them. What it leaves empty stays as in the question before. The tool ends the run, so a question takes one good call. The model gets the analysis, the questions before and the category names as data.
5. **Code works out every amount and writes every sentence**, as in ADR 0085. The model can also say that no figure answers the question, such as one that asks for advice.
6. **Each answer says how the question was read**, and whether rules or the agent read it. A model can read one wrongly, and that is the one thing a person can check.
7. **The conversation is kept with the analysis**: in the server's memory, for the member who asked, 20 questions at most. A new look starts over. The trace has each question as a run of its own.

## Rejected

- **Letting the model write the answer.** Its figures in prose are not reliable (ADR 0085).
- **Sending every question to the model.** It takes seconds for what rules answer at once, and it can be wrong.
- **Using the reader of Ask as it is.** It answers "why was dining so high?" with a total, because it passes over words that it doesn't know. Here such a question goes to the model. So does one where "it" or "they" can mean the lines of the answer before.
- **More tools and steps.** This model does best with one short call.

## Consequences

- A "why" question gets the purchases behind the amount, and not a reason.
- What the model can ask for is what the tool can show. Two periods side by side take two questions.
- Nothing measures yet how well the model reads these questions.
