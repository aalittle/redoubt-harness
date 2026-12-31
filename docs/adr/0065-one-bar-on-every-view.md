# ADR 0065: One bar on every view

Status: replaced by [ADR 0111](0111-five-places.md) (#237), except that the ways are links, that old addresses still work, and that the letter and an answer stay when another view is open.

Replaces two points of ADR 0059: that the menu is gone, and that everything else is enclosed under the letter. The rest of it stands.

## Context

ADR 0059 took the menu away, so that there was one way to everything. That way was a row of buttons under a long page. The first person to use it found it hard to move between the main view, Trends and the rest. They asked for navigation at the top, as users expect it, and for plain names in place of the letter's own phrases.

## Decision

- **One bar at the top of every view**, which stays in reach while the page scrolls. The row of buttons under the letter is gone, so there is still one way to each view.
- **Each view fills the page.** It no longer opens below the letter.
- **Plain names.** The letter is Overview. "What you taught me" is Rules, "Your notes" is Notes, "What I may do" is People and permissions, and "Ask the model, and see every step" is Ask.
- **The order is the pack's own views first, then what any pack has.** Overview, the pack's screens, Ask, Review with how many changes wait, and Settings, which holds Rules, Notes, and People and permissions.
- **The import is a button, apart from the views**, because it is something to do.
- **They are links.** Back, a bookmark and a new tab work, and `aria-current` says which view is open. Old addresses still work.
- **On a narrow window the bar is one Menu button** that names the open view. It opens every view as one list, so each is two presses away.
- **The letter and an answer stay when another view is open.** They are hidden and not removed. The letter comes back where it was left.

The list is in `web/src/views.ts`. A view that is not in it can't be opened.

## Rejected

- **A bar beside the row of buttons.** Two ways to the same place, and one of them at the end of a long page.
- **Calling the first view Home.** If Redoubt later holds several agents, Home is the page above all of them. Overview is the first page of one agent, and doesn't have to change then.
- **All views in the bar.** Nine names and a button don't fit one line. The three under Settings are opened least.
- **A bar at the foot of a phone's screen.** It holds about five names, and there are ten.

## Consequences

- Trends no longer stands beside the letter on one page. To compare, a person moves between the two, or opens one in a new tab.
- A second agent needs a way to choose between agents, above this bar. That is not decided here.
