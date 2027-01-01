# ADR 0183: The chat, the person and what waits elsewhere are in the bar

Status: accepted, Jan 1, 2027 (#158). It changes where ADR 0165 and ADR 0166 put the way to the chat and to another person.

## Context

The way to open the chat and the list of people stood at the foot of the side, and the first went away once the chat was open. From one app nobody could see that another one had something waiting. All three are about the whole window and not about one app.

## Decision

- **On a wide screen the bar has them at its right:** a button that says whether the chat panel is open and opens or closes it, and the person. On the Chat page there is no such button. On a narrow screen they stay beside Menu and in it, because the bar has no room.
- **Every app in the bar has the number that its own To do shows.** The open one's is the one that its page asked for. The others come from `GET /api/apps/NAME/needs`, when the person, the app or something on the page changes, and when the person comes back to the window.
- **A number that can't be told is a question mark.** It has a border and no yellow, and is read out as "could not be counted". It is never 0 and never missing.
- **The number is only for an owner,** as in To do, because only an owner can settle it.
- **Room for the number is always there,** at both sides of a name so that the name stays in the middle. Nothing moves when a number comes or goes.
- **On a narrow screen the logo gets a yellow dot** if something waits in another app. The list under it has the numbers.
- **What the page told the bar stays until the next page has read its own** (`bar.ts`). So nothing in the bar goes away between two apps. What is pressed in that moment does nothing.

## Rejected

- **One number for everything.** It would not say where to go.
- **Asking every minute.** It costs the database and the battery, and the page already asks when somebody comes back to it.
- **A single request for all apps.** One app that is slow or fails would hold up or spoil the numbers of the others.
