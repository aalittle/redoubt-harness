# ADR 0137: Explanations wait behind one line

Status: accepted, Dec 31, 2026 (#430). It changes where the promises of [ADR 0017](0017-promises-report-what-they-cannot-check.md) stand, and nothing about how they are checked.

## Context

Most screens ended in an open list of what they leave out. Most headings had an "i". Three promises stood under every page, with a number each. All of it is true, and together it was most of what a page said.

## Decision

1. **A page ends in one closed line**, "What this leaves out, and how it works". It holds the limits of its figures, and what the "i" beside its headings said, each with its document. A page with no limits says "How this works".
2. **An "i" stands only beside a figure or a step** that a person can get wrong without it: a chart that isn't plain, a field that reads what is typed, a signature. `BESIDE` in `tests/test_web_source.py` is the list, and the same test finds an explanation that nothing opens.
3. **The three promises and their proof are on People and permissions.** Each is a line that opens. It says what it always did: what was counted, what could not be checked, and what it doesn't cover.
4. **Every page ends with one quiet line about them**, and a way there. It says that they hold only after a check in which everything could be looked at.
5. **A promise that fails stands above every page**, in words, with a way to the proof: a question that a cloud model answered, a record that could not be read, a refusal that was not recorded, or no answer from the server. It stays while the page checks again.
6. **What only needs time doesn't go above the page.** A question that is still running can't be confirmed until it ends. `/api/promises` counts those apart, as `running`: they wrote something in the last ten minutes. After that they count as a record that lost its end. The quiet line says that it waits.
7. **A model that another program runs is said in the quiet line.** Redoubt can't see what that program does, and that is so all day, on every page.

## Rejected

- **Taking away what few people open.** Each of these was written because someone could be wrong without it.
- **One page of help for everything.** A limit is worth reading beside the figure that it limits.
- **Only a mark in the side when a promise fails.** It would depend on noticing a shape.

## Consequences

- The numbers of the promises are one press further away than before.
- Reading what a page leaves out takes a press. The sentence above a total still says when it leaves travel out.
