# ADR 0184: The search goes to pages, and asks no model

Status: accepted, Jan 1, 2027 (#159)

## Context

Every page was found through the menu of its own app. A person who knew its name could not go there directly, and not from another app.

## Decision

- **A search in the bar finds every page in every app's menu,** and what the bar itself can do: show or hide the chat panel, and change to another person. On a narrow screen it is in the list under the logo.
- **Command K opens it on a Mac, and Control K elsewhere.** On a Mac, Control K cuts the rest of a line in a field. There is no shortcut of one letter (WCAG 2.1.4).
- **The pages come from each app's own menu** (`GET /api/apps/NAME/pack`, `spots` in `views.ts`), so an app does nothing for it. They are read each time it opens, and what was read the last time is there at once. An app that can't be read is named under the list.
- **What is typed stays in the browser.** Nothing is asked while typing, and no model sees it.
- **Every word must be in the page's name or its place.** Capitals and accents don't matter. Names that start with it come first, and the open app's pages come first among equals (`lookup.ts`).
- **It is a `<dialog>` with a list under a field,** the pattern that screen readers know as a combobox. The browser keeps the keyboard inside, and puts it back when it closes. After a page is chosen, the keyboard goes to that page.
- **A chat that lies over the page closes** when a page is chosen, or it would hide it.

## Rejected

- **Finding records.** Each app would have to say what can be found and who may see it. That is a decision of its own.
- **"Ask the chat" with what was typed.** A slip of the Return key would send it to a model.
- **Guessing at typing mistakes.** With some 30 pages, the whole list is there before anybody types.
