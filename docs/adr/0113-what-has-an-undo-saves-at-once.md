# ADR 0113: A press that has an Undo saves at once

Status: accepted, Dec 31, 2026 (#405). It changes ADR 0059, where every button on a row or a sentence only asked, and one line of ADR 0033 and ADR 0034.

## Context

A person who pressed **Leave out** or **This is expected** got the same thing back in To do, to approve. The approval protects against what a model asks for, and against a slip. Here no model asked. For a slip, a way back is better than a second question.

## Decision

- **"Leave out", "Count it again", "This is expected", and removing what was expected save on the press.** The page then says what is so, by name, with **Undo**.
- **It is the same approval as before.** The pack's form proposes the change, and the page approves it as the owner who pressed. Both are in the trace and in the write log. Nothing else can write.
- **The pack says which presses these are.** A form that names the form that takes its change back (`Draft.undo`) and says what is so once it is saved (`Draft.said`) is saved at once. Every other one waits in To do, as before.
- **Undo is an approval of its own** (`undo_change`, ADR 0072). It refuses if somebody changed the purchase, or what is expected, since.
- **A model can't use this.** What a model asks for never comes through a form, and still waits for a person.

## Rejected

- **Asking "are you sure?" first.** People learn to press it without reading.
- **A list in the page of what saves at once.** The harness would then know what a pack's forms do.
- **Holding the change back until the time for Undo is over.** The figures would then be wrong for 20 seconds, or the change lost when the page is closed.

## Consequences

- The message stays until the next change, or 20 seconds if that is later. After that, a purchase that was left out can still be counted again from the list of those left out, and an expected charge can be removed on Rules.
- A change that is refused after it was proposed says why, and nothing is saved.
