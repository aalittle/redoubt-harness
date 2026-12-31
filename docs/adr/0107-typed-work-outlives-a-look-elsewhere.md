# ADR 0107: What was typed outlives a look at another view

Status: replaced by [ADR 0151](0151-the-page-has-no-parts-for-one-subject.md) (#376): no screen needs it any more. It replaced the end of point 6 of ADR 0081, which says that what was typed for a plan is gone after leaving the page. It covered the net worth form (ADR 0106) and the list of merges (ADR 0075) too. [ADR 0130](0130-both-plans-are-kept.md) had replaced the last consequence.

## Context

A plan for a year can hold an amount for every category, the net worth form about ten amounts, and a list of merges dozens of lines. Each was kept by the view it was typed in, and a view is taken away when another one opens. So a person who opened Transactions to look something up lost all of it, with no warning. A reload did the same.

## Decision

1. **The page keeps what was typed, above the views** (`web/src/drafts.ts`, held by `Letter.tsx`). It is there again when the person comes back, until they save it or clear it.
2. **It is only on the page.** Nothing is stored in the browser or on the server, as before. A reload still loses it.
3. **The browser asks before a reload or closing the page loses it.** Only an owner is asked, because nobody else can save it.
4. **A switch of profile clears it**, with no question. One person's amounts are never shown to another.
5. **What was sent and waits in Review doesn't count as unsaved.** Approved there, it is cleared here. Rejected there, it counts as unsaved again, and so does anything typed after it was sent.

## Rejected

- **Keeping it in the browser's storage.** It would outlive a reload. It would also leave a household's amounts in a place that Redoubt doesn't clear, and the page stores nothing there (ADR 0055).
- **Saving a draft on the server.** That is a write that nobody approved.
- **Asking before another view opens.** It stops a person who only wants to look something up, which is the reason to go.

## Consequences

- An amount for a category that was merged or renamed since is left out, and the page doesn't say so.
- Leaving while the card with Confirm is open leaves that change in Review, and the amounts on the page. Saving them again makes a second change. For a plan and for net worth the second approval is refused, because each names what it takes the place of.
- What was typed for a plan or a net worth that someone saved again since is dropped when the page next reads that step. It could not be saved any more.
