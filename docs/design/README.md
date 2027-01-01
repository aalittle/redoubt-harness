# The design of the page

How the page looks, and why. [ADR 0109](../adr/0109-one-look-marigold.md) records the decision.

[tokens.json](tokens.json) has every color with its job, for light and dark, and the scales for text, space, corners, borders and time. `tests/test_design.py` holds `globals.css` to it. The parts are in `web/src/parts.tsx` and `web/src/messages.tsx`. The examples below come from an app about purchases, which the page was first drawn for.

## The look

- **One thing leads on a page.** One large sentence, one main button. The rest is quiet.
- **Newsreader** for words from 18 px. **Hanken Grotesk** for amounts, controls and notes, with digits that line up.
- **Yellow only where something waits for a person,** always with a bar at its left, because some people can't tell the color. Aubergine is the side and what can be pressed. Red is an error, and always has words.
- **No color says that an amount is good or bad.**
- **Space separates, before a line or a box does.** 4 to 16 px inside a group, 32 or 48 px between groups.
- **Dark** is the same page with the dark tokens.

## Other themes

An app picks one of the themes that the page has ([ADR 0147](../adr/0147-a-name-and-a-theme-for-each-app.md)). The first is `aubergine`. Redoubt Home has `pine`, where the side and what can be pressed are green. The page with the chat alone has `harbor`, which is blue, so that it looks like no app ([ADR 0174](../adr/0174-the-chat-on-a-page-of-its-own.md)). Each color keeps its job, and yellow and red are the same in every theme. `tokens.json` has the values, and `tests/test_design.py` checks the contrast of each.

## The parts

| Part | What it does |
|---|---|
| Button | One main button on a page, and the others plain. One that can't be used yet keeps its words and says why beside it |
| Amount | Underlined, and always opens its purchases where it stands |
| Text field | Its name is above it. A problem is said under it |
| List to choose from | Opens on the current choice, and finds as a person types |
| Tick box, radio | 18 px on a computer and 24 px on a phone, in a larger place to press |
| Row | A ticked row has a tint, a tick and a count beside the list. A category is changed in the row, and saved |
| Bar for ticked rows | Beside the list, or under it on a phone |
| Message about a change | Has Close. Hides after 10 seconds, and not while the pointer or the keyboard is on it |
| Its Undo is the only way back | Stays until it is closed, or until the next change or 20 seconds, whichever is later |
| Message with nothing to undo | Goes after 10 seconds, or with the next one. A failure stays until it is closed or the next one comes |
| Where a message stands | At the bottom of the window, and at the top where a bar with buttons has the bottom |
| Question | Only before something that has no Undo |
| Guess, as before, chosen | Three marks, in words and in shape. No button confirms every guess |
| Code or model | Each answer says which one made it, or that Redoubt can't tell and why |
| Progress | Names each real step as it happens, with Stop. A sum has no steps to name, so columns rise in turn above "Adding it up…" |
| Empty | What goes here, and the one way to start |
| Error | What happened, what is safe, and what to do |
| Chart | Its name on the line itself, and its numbers as a table |
| Bar along the top | In the color of the side, as one surface. The logo at 24 px in its own colors, the same in every app and in the browser's tab, then "Redoubt", the name of what is open in `--name`, and the apps, each with how many things wait there. The search is in the middle, at most 400 px wide, and gives way first ([ADR 0184](../adr/0184-search-goes-to-pages.md)). The chat panel's button and the person are at the right ([ADR 0183](../adr/0183-chat-person-and-what-waits-in-the-bar.md)). One row on a phone ([ADR 0175](../adr/0175-the-brand-and-the-color-in-the-bar.md)). Safari's own bar has the same color ([ADR 0178](../adr/0178-safaris-bar-has-the-color-of-the-open-app.md)) |
| Places | Down the side on a computer, and five along the bottom of a phone. The open one has its own color, bold words and a bar at its left |
| Under the pointer, pressed, busy | One step of color each, at once. The button that was pressed gets a line under its words after 0.2 seconds, and keeps its size ([ADR 0177](../adr/0177-what-a-control-looks-like-in-each-state.md)) |

## The seven moments

Each marks something that a person finished, or that the app did for them. None marks an amount.

| Moment | When | What the page says, with or without motion | At most |
|---|---|---|---|
| The next one is ready | A guess is confirmed | "2 purchases at Corner Bakery are in Dining." The count goes down, and the next answer has the keyboard | 150 ms by mouse, none by keyboard |
| Answer once | A category is chosen for a store | How many purchases moved, with "Always file it there" beside it | 150 ms |
| The month closes | The last thing is settled | "December is done. Nothing in December needs you", with the name and the date | 800 ms, once. Not again after a reload |
| An amount opens where it stands | An amount is pressed | Its purchases, with a total that is the same number. Close goes back to the amount | 200 ms |
| The chart keeps its shape | Another month is chosen | What it came to, and the difference | 500 ms |
| The model shows its real work | It looks into a month | "Step 3 of 5. Compared 41 purchases with 36." Each step stays in the list | No wait is added |
| The file that is mostly done | A bank file went in | "214 purchases are in. 205 match what you chose before. 9 need you." | 150 ms |

- With "reduce motion" on, all of it happens at once, and the month closes with a short fade.
- Only position, scale and opacity move. Nothing waits for a movement, and the next press can interrupt it.
- Never: confetti, streaks, scores, sounds, or a joke in an error.


