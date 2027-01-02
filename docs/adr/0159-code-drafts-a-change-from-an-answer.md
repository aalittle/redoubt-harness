# ADR 0159: Code drafts a change from an answer, and a person sends it

Status: accepted, Dec 31, 2026 (#61). Adds to [ADR 0156](0156-general-knowledge-beside-the-records.md) and [ADR 0157](0157-an-app-says-what-it-answers.md).

## Context

Redoubt Home can say what regular work is missing from the list. "Have the chimney swept every fall" was then the end of it. The person had to type it in somewhere, and the app had no way to add a job that repeats.

## Decision

1. **An answer can carry drafts.** `Found.drafts` holds forms that are filled in already. Each names the point of advice it came from. The page shows it as a button under that point, which opens the form.
2. **A draft is a form, and no proposal.** Nothing is stored for it. The person can change every field. What they send goes through the app's form like anything typed by hand, and waits in To do until an owner approves it.
3. **Code writes the draft from the words, and no model does.** The model that gives advice keeps its instructions word for word, because [each extra task made a small model worse](0156-general-knowledge-beside-the-records.md). `often.py` reads "twice a year", and `drafting.py` finds the part of the house and names the work.
4. **Only work that repeats gets a draft.** The words have to say how often, and hold a word for work, such as "clean". "Pipes freeze every winter" has none. If the person asked what is missing, every point is work, so each gets a draft. With no interval in the words, the field is empty and has to be filled in.
5. **The form says that it is a draft,** and what to check: how often, and what is at risk. Both are guesses. A gap that is read too long does harm, such as an alarm that nobody tests. So of "every 6 to 12 months" the shorter is taken. "Test it monthly and replace the batteries once a year" says two things, and a word such as "biannual" has two meanings: the field stays empty.
6. **Typing "Add a yearly chimney check" under Ask opens the same form.** A rule reads it, so it works with no model. Without a word about how often, or for work, it is no such ask, and goes on as any other question. Neither is a question, a note, a repair or a sum.
7. **A job can be added by hand too,** under Add to the log (in the Work list since [ADR 0187](0187-review-and-one-place-to-add.md)). The day it was last done can be left empty. The work is then due now.
8. **Two entries of one kind in `Purpose` are one group on the page.** Home now has two changes that it can prepare, and a person doesn't need to know that two parts of the code do it.

## Rejected

- **Have the model fill in the fields.** It is one more task for the agent that writes the advice, or one more run to wait for.
- **Store a proposal for each point.** To do would fill up with things that nobody asked for.
- **One button that adds them all.** A model's guess is confirmed one at a time.
- **Save on the press, with Undo.** Redoubt has that for a change that is all in view. Here the fields are guesses.

## Consequences

- The trace of the answer keeps, for each point with a draft, the interval and the risk that code chose.
- The same job can be sent twice, because an app does not see what waits in To do. The second approval is refused.
- The draft can be wrong, such as the wrong part of the house. The person sees every field before anything is sent, and again in To do.
- Words that `often.py` doesn't know, such as "every few months", give no draft unless the person asked what is missing.
- A job can't be changed or removed yet.
- `Found` has one new field with a default, so the interface stays at version 8.
