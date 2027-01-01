# ADR 0177: What a control looks like in each state

Status: accepted, Jan 1, 2027 (#157). Adds to [ADR 0109](0109-one-look-marigold.md) and [ADR 0175](0175-the-brand-and-the-color-in-the-bar.md).

## Context

In the side menu, the color under the pointer was the color of the open place, so two places looked open. A pressed place looked like nothing at all. A main button under the pointer was 6% darker, which is hard to see on a dark color. While a change was being saved, every button of the view looked as it did at rest, and two buttons changed their words and so their width.

## Decision

1. **On the dark surfaces, each state is one step lighter.** Under the pointer is half way to the open color. Pressed is the open color, because that is what it is about to be. The open one is a step lighter under the pointer, and one more when it is pressed.
2. **The open place is also bold, with a 3 px bar at its left.** The bar is a border, so it is there in high contrast too. Bold is drawn with an outline and not with a heavier font, so a long name doesn't take a second line and move what is under it.
3. **On the page, a plain button goes from `field` to `tick` to `line`,** and a main one goes toward the color of its words. All of them keep 4.5:1 for the words.
4. **Colors change at once.** Only a press moves, and only where the person didn't ask for less motion.
5. **The button that was pressed shows the wait,** with a line under its words after 0.2 seconds. The words stay, so its size does too. The others in the view wait with it and look as at rest. With less motion the line stands still.

## Rejected

- **A ring that turns, in place of the words.** It hides what was asked for.
- **Words for each wait, such as "Saving".** Each of about 90 buttons would need its own, and room for the longer one.
- **A paler look for all that wait.** A view would blink with each quick save.

## Consequences

- `Button` tells which one was pressed by the time between the press and `busy`, at most 0.2 seconds. A view that sets `busy` later shows no line.
- `tests/test_states.py` works out the colors of each step for all three themes, light and dark.
