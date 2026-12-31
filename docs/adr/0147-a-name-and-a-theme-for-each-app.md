# ADR 0147: An app has a name, and picks a theme that the page has

Status: accepted, Dec 31, 2026 (#499). Adds to [ADR 0028](0028-packs-describe-screens.md) and [ADR 0109](0109-one-look-marigold.md).

## Context

The two apps looked the same, and the page and the browser's tab called both of them Redoubt. With two tabs open, nothing said which was which. The owner named them Redoubt Home and Redoubt Finance, and wants other colors for Home.

## Decision

1. **An app says what it is called** (`PackSurface.called`, 24 letters at most). It stands at the top of the side and at the end of each tab's title. An app that says nothing is called Redoubt. Sentences about the harness, such as "Redoubt can't tell yet", keep the harness's name.
2. **An app picks a theme by name** (`PackSurface.theme`) from those in `globals.css`. There are two: `aubergine`, which is what every app has if it says nothing, and `pine`.
3. **A theme changes the colors and not their jobs.** Yellow still means that something waits for a person, and red an error, so those five are the same in every theme. `tests/test_design.py` refuses a theme that changes them, or that has too little contrast, light or dark.
4. **The server writes the theme into the page as it sends it.** The page would otherwise show the first theme until the app's answer comes.

The names of packages, commands, folders and the database stay. Both fields can be left out, so the app interface keeps its number ([ADR 0100](0100-one-public-interface-for-apps.md)).

## Rejected

- **CSS from the app, or colors as values.** CSS can hide what a person approves or draw over it, and nobody would have checked the contrast.
- **A color that is worked out from one the app gives.** It would need the same checks each time an app starts, and a person can't look at the result before it ships.
- **Colors that a person picks in Settings.** Nobody asked for it, and the point is to tell the apps apart.

## Consequences

- A third theme is a change to the harness: a block in `globals.css`, its values in `docs/design/tokens.json`, and its name in `surface.py`. The tests fail until all three agree.
- A name longer than about 16 letters takes two lines at the side.
