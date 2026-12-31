# ADR 0130: What was typed stays when someone else saves first

Status: replaced by [ADR 0151](0151-the-page-has-no-parts-for-one-subject.md) (#423): the plan it was for is no longer part of the page. It replaced the last consequence of [ADR 0107](0107-typed-work-outlives-a-look-elsewhere.md), and added to ADR 0081 and ADR 0106.

## Context

A plan names the one it takes the place of. If somebody else saved one since, it is refused, so nobody's plan is lost on the server. But the page then dropped what was typed, with no word, the next time it read that step. Two people who plan on two computers could each lose an evening's work.

## Decision

1. **What was typed stays.** The page says that a newer one was saved, by whom and when, and that nothing typed is gone.
2. **The person chooses.** Use the saved one and drop theirs, or save theirs in its place. Saving still shows the card first, so that takes a second press.
3. **See both** lists only what differs: the amounts, what comes in, what is saved for, and what is left.
4. **Every amount stays as it was,** also those that nobody set. They came from a start, such as the plan that was saved before, and the starts are others now. So the page keeps them along with what was typed.
5. **The same goes for what is owned and owed.** There the saved amounts are in the lists, and what was typed is in the fields.
6. **A save that is refused reads the page again.** Otherwise the newer one would not be seen.
7. **Who saved it comes from the record of decisions,** for those who may see that change: `GET /api/proposals/{id}`.

## Rejected

- **Joining two plans line by line.** Which line wins is for the two people, and not for a rule.
- **Locking the plan while someone types.** A page that was left open would lock out the other person.
- **Putting the name in the pack's view.** A pack would then have to know who the members are.

## Consequences

- The newer plan is noticed when the page reads again: on coming back to it, after another change, or when a save is refused. It isn't pushed.
- Everything typed is still only on the page, and a reload loses it.
