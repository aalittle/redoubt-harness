# ADR 0179: A message about a change hides by itself only if nothing is lost

Status: accepted, Jan 1, 2027 (#168). It changes how long the message of ADR 0113 stays.

## Context

The newest message with Undo stood over the bottom of the page until the next change, with no way to close it. Most changes can also be changed back where they were made. Some can't: an item that is removed from the work list is gone, and the Undo in its message is the only way back.

## Decision

- **Every message has Close.**
- **A message hides after 10 seconds.** If the pointer or the keyboard is on it then, it gets 3 seconds more, as often as needed. A press with a pointer also moves the focus there. That doesn't count.
- **If the Undo is the only way back, it does not.** It stays until it is closed, or until the next change or 20 seconds, whichever is later. Opening another page after 20 seconds takes it away too, as before.
- **The app says which changes these are.** `Draft.mendable` and `QueueView.mendable` say that a change can also be changed back on a page of the app. Without them the message stays, so an app that says nothing loses nothing.
- In the sample app, removing an item, writing over what is known about it, changing a "Do by" that can no longer be chosen, and "not done after all" are not mendable. Each loses something that can't be chosen again.

## Rejected

- **Hiding all of them.** A removal would be final after 10 seconds.
- **Only Close.** Each change would then ask for a second press.
- **A page of recent changes, each with its Undo.** It would make every message safe to hide, but it is a page more, and nobody has asked for it yet.
