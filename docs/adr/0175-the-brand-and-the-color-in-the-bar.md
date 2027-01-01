# ADR 0175: The bar along the top has the brand, and the color of the app

Status: accepted, Jan 1, 2027 (#155). Changes the look of the bar of [ADR 0166](0166-a-bar-with-the-apps.md), and its point 1: the bar is there with one app too.

## Context

The bar was white, above a dark side with the places. So it looked like a strip that belongs to neither the side nor the page. The name Redoubt stood nowhere as a brand, because where there was a bar, the heading with the mark was hidden. On a phone two rows stood above the page: one with the apps, and one with Ask, the chat and Menu.

## Decision

1. **The bar has the dark color of the side,** in each theme. The two are one surface, and the page lies on it, with its upper corners rounded by 8 px.
2. **At its left are a mark, "Redoubt", and the name of what is open,** in that app's color on the dark one. `--name` is that color. It leads to the app's first page. So does the name of the open app, which did nothing before.
3. **An app is called by what follows the brand:** "Home" for "Redoubt Home", because "Redoubt" stands beside it. An app with another name keeps all of it. The browser's title and the chat say the full name.
4. **The bar is always there,** also with one app and before the server has said which apps there are. Nothing moves down when that comes. The names are there only where there are two things to choose from.
5. **On a phone there is one row.** The brand is a button that opens the names in a list. Ask, the chat and Menu stand at the right. Under 380 px the mark stands for the word "Redoubt".

## Rejected

- **A light tint of the app's color.** It was drawn beside the dark bar. It is still a strip of its own above the dark side.
- **The names as a list on a computer too.** It takes a second press, and hides that there is another app (ADR 0166).
- **A mark like a house.** It was in the heading until now, and looks like a button that leads home, beside an app named Home.

## Consequences

- The bar is 56 px high, and was 48.
- An app's name in the bar is not its full name, so a test that looks for a link by that name has to look for the short one.
- The brand has one width on a computer, 200 px, so that no name in the bar moves when another app or the chat opens. A name that is too long for it is cut off with three dots, and stands in full beside it, or in the list on a phone.
- With more names than there is room for, the bar scrolls sideways to the open one, and nothing else says that there are more. With six apps or more it needs something better.
