# ADR 0109: One look for every page, and what each color is for

Status: accepted, Dec 31, 2026 (#397). It takes the place of the look that came with [ADR 0048](0048-a-page-of-sentences.md), where Overview is a letter and the other pages are forms.

## Context

Each screen was added alone. Overview is set as a letter in a serif, and every other page as a form in a sans serif. Nearly every button is a bold pill, so nothing leads. There are 19 text sizes, 35 steps of space, 9 corner sizes and 32 colors that are in no variable, and nobody chose them.

The owner compared three directions and four palettes on made-up data, and approved the result on December 27, 2026, to be built as it is drawn. [docs/design](../design/README.md) holds it.

## Decision

1. **Every page has one look, from one set of tokens** (`docs/design/tokens.json`): 7 text sizes, 3 weights, 12 steps of space, 4 corner sizes and 3 border widths, in light and dark.
2. **Each color has one job.** Yellow is only for what waits for a person. Aubergine is the side, and what can be pressed. Red is an error. No color says that an amount is good or bad.
3. **A color never carries a meaning alone.** What waits also has a bar at its left. A guess is marked in words and in shape (ADR 0056).
4. **Two typefaces that ship with the app:** Newsreader for words from 18 px, and Hanken Grotesk for amounts, controls and notes. Nothing is loaded from another site.
5. **One large sentence leads on a page, with one main button.**
6. **Seven moments have motion of their own**, with a time limit for each. With reduced motion, the words still say what happened.
7. **It comes in pieces.** The tokens and the parts go on today's pages first, and then each place is built. Until a piece is merged, the code is what `docs/technical-design.md` says.

The design also changes how things work: five places in place of the bar, answers that save at once, and more. Each of those is decided in its own record, with the issue that builds it. This one is only the look.

## Rejected

- **A page led by one sentence, with everything else quiet.** It was the calmest, and showed 14 purchases in a window where the tables show 19. Its typeface and the opening in words were kept.
- **The month as a picture, with a block for each purchase.** Small purchases were slivers.
- **Blue.** The owner found it dull, and the app has it now.
- **Green or red for amounts.** Redoubt adds up and doesn't judge.
- **The runtime that the design tool uses, so that the drawings could be pressed here.** It is a program of 230 KB from another product, for drawings that will be out of date once the pages exist.

## Consequences

- The letter's paper, its airmail edge and its serif for running text go.
- The drawings and the pages will drift apart. Once a page is built, the page is right, and `docs/design` is the reason it looks that way.
- Nobody has used the design in a browser yet, so a first page can still change it. Then `docs/design` changes in the same pull request.
