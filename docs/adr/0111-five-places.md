# ADR 0111: Five places, down the side and along the bottom of a phone

Status: accepted, Dec 31, 2026 (#403). It takes the place of [ADR 0065](0065-one-bar-on-every-view.md), except that the ways are links, that old addresses still work, and that the letter and an answer stay when another view is open. It changes one point of ADR 0059: Review is called To do. [ADR 0187](0187-review-and-one-place-to-add.md) calls it Review again, and moves it to the foot of the side.

## Context

The bar held 15 ways: a line that only fit a window of 1,280 pixels, a list under Settings, and a button. On a phone every name was behind Menu. ADR 0065 turned down a bar at the foot of a phone, because it holds five names and there were ten.

The approved design ([docs/design](../design/README.md)) sorts them by what a person comes for.

## Decision

- **Five places:** Overview, To do, the pack's list of items, Look back and Plan. Ask, the file and Settings stand below them, with who uses the page.
- **Down the side from 960 pixels.** On a narrower window the five are along the bottom, in reach of a thumb. Ask and Menu are at the top.
- **What a place holds is a row of tabs** until its own page is built. Nothing is gone, and every old address opens the same view as before.
- **The frame's words are Overview, To do, Look back, Plan, Ask and Settings.** The rest are the pack's ([ADR 0110](0110-a-screen-has-a-place.md)).
- **A person who can only look has no To do and no way to add a file.** They could never decide or import. An old address still opens, and shows what it did.
- **A screen that is in two places shows only its own steps in each.**
- **Who uses the page is at the foot of the side,** and under Menu on a phone. When nobody is chosen yet, the page asks, with a button for each person.

## Rejected

- **Six or more places.** Names along the bottom of a phone at 320 pixels leave room for five.
- **Icons for the five.** Look back and Plan have no picture that people already know, and the names fit.
- **Going back to the tab that was open last.** The same press would lead to different pages.
- **A pack's screens that name no place all under Look back.** The page would be guessing. Each is a place of its own.

## Consequences

- Between 700 and 960 pixels a window has the bottom row, which is unusual on a computer. Beside the side, the pages would be too narrow.
- Year in review is no longer one walk of eight steps on one page: the last three are in Plan. #419 brings the walk back.
- Anything that sticks to the bottom of the window has to leave room for the row there.
