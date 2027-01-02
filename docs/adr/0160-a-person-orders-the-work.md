# ADR 0160: A person says how much work matters, and edits it in the list

Status: accepted, Dec 31, 2026 (#76). It replaces point 2 of [ADR 0154](0154-repairs-are-a-record-of-their-own.md), and point 8 of [ADR 0151](0151-the-page-has-no-parts-for-one-subject.md) for one kind of block. It adds to [ADR 0113](0113-what-has-an-undo-saves-at-once.md).

## Context

A repair had no field for how much it matters, because nobody had written that down. So a long list of repairs had no order, and only a model could say what comes first. A repair could be added and marked as fixed, and nothing about it could be changed in between. ADR 0151 removed the table for editing many rows, because Redoubt Home had no work for it. Now it has.

## Decision

1. **Work has a priority that a person sets: Immediate, Soon or Minor.** It is empty until then, and the page says so. No tool, agent or rule can set it. It goes for repairs and for work that comes back.
2. **What each priority means stands beside it.** "It is unsafe, or it gets worse while it waits" can be answered. A number from 1 to 5 can't.
3. **Work has a place in the list, which is a number between two others.** Moving a row writes that row only, so its Undo is about one row and the write log has one line. The database works out the middle, because Python rounds after 28 digits. When there is no room, all are numbered again, in one change: after about 200 moves into the same spot, or when Undo gave two rows the same place.
4. **A repair also has a day to have it done by, and who does it.** The day is the end of a month, a season or a year, because few people plan a repair to the day. Work that comes back has no such field: when it is due is worked out.
5. **Every change in the list is saved at once, with Undo.** It is a proposal that the page approves on the press, as in ADR 0113. The page has a form for each, and a model can't use a form. What a model proposes still waits in To do.
6. **Undo puts back what the write log says was there.** It refuses if the row is no longer as the change left it. A thing that was added along with a repair goes too, unless something else is about it by now.
7. **`Grid` is a new kind of block**: rows in groups, in an order a person sets, whose cells can be changed in place. It knows nothing about houses. Any app with things to put in order can use it.
8. **The agents don't get the priority yet.** It would change what they were scored on ([evals](../evals.md)), so it needs a change and a score of its own.
9. **A repair can be removed without being done** (added Dec 31, 2026, #89), if it is a mistake, there twice, or not worth doing. Its row and its reminders are deleted, and the write log keeps all of them, so Undo brings them back. What is done stays, because costs rest on it. A mark on the row in place of deleting it was rejected: every view, form and agent would have to leave it out.

## Rejected

- **Letting the model suggest a priority for each row.** A model doesn't know the house. A person does, and one press for each row is enough.
- **Each edit waits in To do.** Ten edits would then be ten approvals of what the same person typed a minute before.
- **A Save button for the whole list.** What was typed would be lost with the window, and one refused value would hold back the rest.
- **Whole numbers for the order.** One move would then write every row under it.
- **A number of days for "do by".** It looks more exact than anybody is.

## Consequences

- "Add to the log" has a form for a repair too, and that one still waits in To do. Two ways to add the same thing work differently, until that page is changed. [ADR 0187](0187-review-and-one-place-to-add.md) removes it.
- An arrow move that is less than a second old is lost if the window is closed right then.
- Migration 0004 adds columns that are empty or have a default. What is in a log stays as it is.
