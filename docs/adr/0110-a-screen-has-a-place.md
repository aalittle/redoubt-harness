# ADR 0110: A screen says which place it belongs in

Status: accepted, Dec 31, 2026 (#402). It changes one point of [ADR 0065](0065-one-bar-on-every-view.md): that a pack's screens stand in the bar in the order they come.

## Context

The design has five places: Overview, To do, the list of items, Look back and Plan ([docs/design](../design/README.md)). A pack only gives a list of screens. The page can't sort them, because it holds no word about money and must not guess from a title.

## Decision

- **A pack can say where its screens belong**, in `PackSurface.tabs`. Each `Tab` names a place from a fixed list (`items`, `back`, `plan`), a screen, and a short title.
- **A place with several tabs shows them in a row,** in the pack's order.
- **One screen can be in two places.** `parts` lists which of its steps a tab has. They are words of the `pick` that is already in the address. Year in review has five steps in Look back and three in Plan, and stays one screen.
- **It is optional.** A pack that names no places works as before, so the number of the pack interface stays the same.
- **A mistake is refused when the pack is built:** a screen with no place, a place with no such screen, or two tabs that open the same thing.
- **The other two places need no tab.** Overview is the pack's letter, and To do is the harness's queue.

## Rejected

- **A place on each `Screen`.** A screen that belongs in two places would need two answers, and every pack's class would change.
- **Year in review as two screens.** Its steps share questions, figures and a year, and old addresses would break.
- **Places with free names.** Then the frame could no longer promise the same five on every page.

## Consequences

- The page sends the first of `parts` alone, so a screen with steps has to open one by its name with no year.
- A pack with a new kind of screen has to fit one of three places, or be under Settings.
