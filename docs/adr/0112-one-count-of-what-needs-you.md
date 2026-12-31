# ADR 0112: One number says what needs a person

Status: accepted, Dec 31, 2026 (#404). It changes one point of ADR 0090: purchases with no category are no longer one of the things on the list on Overview.

## Context

The app counted what needs a person in seven places: by store, by purchase, by row or by change, and over different dates. On one household Overview said 12 and 9, Transactions 9 and Review 47. All were correct, and none was the same.

## Decision

- **One number: open purchases, charges that look odd, and changes that wait for approval.**
- **An open purchase counts whatever its date.** An old one still hides from every category's total.
- **A deposit or a refund with no category, an old bank file and a missing plan are reminders.** They are shown and not counted. A person can leave them.
- **A purchase that was left out of spending is settled.** It leaves the queue, and has its category later if somebody wants one.
- **The server works it out in one place** (`GET /api/needs`). The harness adds the changes that wait to what the pack says (`PackSurface.needs`). The page asks once, and the places, Overview and To do show that answer.
- **A part that can't be read makes the whole number unknown.** The page then says so. It shows no number, because a part would look like all of it, and never 0.

## Rejected

- **The sum of what each page shows.** Pages show different things for good reasons, and would drift apart again.
- **Counting stores.** One store can hold 12 purchases, so the number would fall by one after a lot of work, or not match any list.
- **Only this month.** The number would drop to 0 on the 1st with the work still there.

## Consequences

- A change that a person asked for and has to approve counts as one more thing, also when it settles a charge that is counted already. #405 saves those at once.
- The list on To do is still longer than the number, because it holds deposits too. #406 and #407 set them apart.
