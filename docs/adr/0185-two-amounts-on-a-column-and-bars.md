# ADR 0185: A column can show what stands against it, and wholes can stand beside each other

Status: accepted, Jan 1, 2027 (#185). Adds to [ADR 0172](0172-a-drawing-of-how-an-amount-divides.md), by the rule of [ADR 0151](0151-the-page-has-no-parts-for-one-subject.md).

## Context

An app about money wanted three drawings that no block could make: what came in across what was spent each month, what is owned against what is owed each year, and one year beside the next, both divided. Hours worked against hours planned, or stock in and out, ask for the same. `Past` had one amount for a step, and drew nothing below zero. `Flow` divides one whole.

## Decision

1. **A step of a `Past` can have an amount under zero, and a line across.** All of it is on one scale. The app names each, and `Past` refuses a second amount without names for both, or without its text. The names are in a key over the drawing, in **The numbers**, in what a screen reader says and in what the chat is told.
2. **They differ in shape, and not only in color.** What is under zero is striped and below the line of zero. The line across has an edge in the color of the page, so that it is seen on a column.
3. **The line never crosses an amount.** An amount moves out of its way. `web/src/columns.ts` works that out with no browser, so a test tries it with numbers.
4. **The line is level across each step and doesn't join them at a slant.** Each step has its own amount, and a slope would show amounts between them that nobody has.
5. **`Bars` is a new block: a few wholes on one scale, each divided into named parts.** A part has the same color in every bar. It takes at most eight, because more can't be told apart. What is left over has a color of its own.
6. **Redoubt Home's Costs page uses `Bars`** for these 12 months beside the 12 before. The two additions to `Past` are fields and not a kind, and the tests show them.
7. **The version of the interface stays 8.** All of it can be left out, and a `Past` without it is drawn as before.

## Rejected

- **Two or more `Past` charts under each other.** The person would have to hold two scales side by side.
- **Names on the parts of a bar.** A thin part has no room for its name. The key has all of them.
- **Colors for more and less.** No color says that an amount is good or bad.

## Consequences

- On a phone, the amount on a line goes where its column is under 64 pixels wide. **The numbers** has it.
- A part of a bar can't be pressed, as with a `Flow`.
