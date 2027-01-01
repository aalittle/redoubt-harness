# ADR 0166: A bar along the top goes from one app to another

Status: accepted, Dec 31, 2026 (#124). [ADR 0174](0174-the-chat-on-a-page-of-its-own.md) adds the chat to the bar, also where there is one app. [ADR 0175](0175-the-brand-and-the-color-in-the-bar.md) gives it the brand and the color of the app. Adds to [ADR 0171](0171-several-apps-in-one-window.md), which left the page with no way between apps.

## Context

One server holds several apps, each at `/apps/NAME/`. The chat stands beside whatever is open. Going to another app by its address loads the page again, and what was typed in the chat is lost.

## Decision

1. **With two apps or more, a bar along the top has the name of each.** The open one is marked, and the page has its colors. With one app there is no bar.
2. **They are links.** So a new tab, a bookmark, Back and reload work as anywhere else.
3. **A plain press doesn't load the page again.** The app's own page is taken away and the next one's is put there. Only the bar and what is typed in the chat stay, and that only for the same person.
4. **The last app's page goes first, and has up to 2 seconds to save.** A change can be two requests, and can wait for the one before it. They go to the app that they were made in, and only then the page asks about the next one.
5. **What still comes for the last app after that is dropped.** Otherwise what waited for it would go on, and ask the next app.

## Rejected

- **Loading the page again.** Simple, and it would end everything of the last app. It also cuts off a change that is being saved. The draft would have to be kept in the browser's storage, where this page keeps nothing that a person typed.
- **All apps in one menu down the side.** Two apps have ten places and more. Which app a place belongs to would need a heading each, and the colors could not follow.
- **A list behind a button.** It takes a second press, and hides that there is another app.

## Consequences

- Each app has a chat of its own for now, so the conversation changes with the app and the draft doesn't. ([ADR 0173](0173-one-chat-for-all-apps.md) makes it one chat.)
- A form that is half filled in is lost, as when a person goes to another page of the same app.
- A change that takes longer than 2 seconds in all can stop halfway. It then waits in To do.
