# ADR 0178: Safari's bar has the color of the open app

Status: accepted, Jan 1, 2027 (#166). Adds to [ADR 0175](0175-the-brand-and-the-color-in-the-bar.md).

## Context

On a Mac, Safari gives its own bar the color of what stands at the top of the page. The page changes its colors when the app changes, without being loaded again. Safari's bar kept the first color, so one app's green stood over another app's purple.

This was tried in Safari 27.2 on macOS 26, with a small page, real clicks and a picture after each change. Once a person has clicked, Safari keeps the color that it took from the bar that sticks to the top. These did not help: a new `theme-color`, a new address, a strip of its own, and hiding the bar for a moment. Three ways that put a new element there turned Safari's bar white. The color of `body` did follow, each time, as long as Safari took nothing from the bar.

## Decision

1. **The background color of `body` is the side's color,** and the ground is drawn over it as an image. So the page looks as it did.
2. **The bar along the top has a `backdrop-filter` that changes nothing.** Safari takes no color from an element that has one.

## Consequences

- What Safari shows when the page is pulled past its end has the side's color too.
- It depends on what Safari does today and not on a standard. If a later version does otherwise, its bar has another color, and the page is as before.
- Linux can't check it, so `tests/test_states.py` only checks that both rules are there.
