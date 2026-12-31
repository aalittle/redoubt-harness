# ADR 0163: The chat stands beside every page

Status: accepted, Dec 31, 2026 (#106). Adds to [ADR 0161](0161-the-model-leads-the-chat.md).

## Context

The chat could be a page of its own, the main page, or a panel beside the others. A question often comes up while a person looks at a list. On a page of its own they would have to leave the list to ask.

## Decision

1. **The chat is a panel at the right of every page.** It isn't part of any page, so the conversation, what is typed and the place in it stay when the page changes.
2. **It can be hidden,** and that choice is kept in the browser. This is the one thing that the page keeps there: one of two words, and no record. A test holds it to that.
3. **In a window under 1,280 px it lies over the page,** and the page can't be reached until it is closed. It starts closed there.
4. **A saved change has Undo where it was saved.** The app names the form that takes a change back, and the kinds it can take back (`ChatPart.undo`). The form still refuses if something changed since. The model is told that the change was undone.
5. **The page's own main button stays the strongest one.** Beside a page, no button of the chat is a main button. Over the page, Save it or Send is.

## Rejected

- **A cookie for the choice.** It would go to the server with every request, and the server has no use for it.
- **The narrow panel at every width.** Under 1,280 px the page beside it would have less than 660 px.

## Consequences

- Pages with two columns have one while the chat is open in a window under 1,500 px.
- An app that adds nothing to the chat has no panel, and no button for it.
