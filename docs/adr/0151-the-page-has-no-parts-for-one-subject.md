# ADR 0151: The page has no parts made for one subject

Status: accepted, Dec 31, 2026 (#34). It replaces [ADR 0130](0130-both-plans-are-kept.md), and [ADR 0107](0107-typed-work-outlives-a-look-elsewhere.md). It follows the rule for versions in [ADR 0145](0145-the-harness-and-each-app-are-packages.md).

## Context

An app describes its screens with blocks, and the page draws them ([ADR 0028](0028-packs-describe-screens.md)). There were 34 kinds. The sample app and the guide used 4. Many of the others were made for one app about money, which is not in this repository. A reader has to go through all of them to learn what the harness is, and nothing here showed most of them working.

## Decision

1. **A kind of block stays if apps on different subjects could want it, and something in this repository shows it.** A kind made for one subject goes, with its class, its part of the page, its styles, its tests and its text in [page.md](../page.md).
2. **`Planning` and `Balance` go first.** One was a yearly plan with goals. The other was two lists of what someone owns and owes, typed once a year. Each had its own sums and its own words about money in the page's code.
3. **What only they used goes too:** keeping what was typed when someone else saves first, and `GET /api/proposals/{id}`, which said who that was.
4. **`Flow`, `Swings`, `Findings`, `Invite` and `Prompts` go second.** They were the parts of a yearly review of money: an amount dividing into parts, what went up and down, what stood out, the way into the review, and questions to talk about at its end. `Steps` and `Columns` stayed then, because a screen gone through in order and columns on one scale say nothing about a subject. They found no use here (point 8).
5. **`Buildup`, `Beside`, `StandsOut`, `NamedThings` and `Merging` go third, and `Suggestions` stays.** The first compared a month's spending so far with earlier months. The second set each part of one total beside another. The third listed amounts that stood out. The fourth held what someone gave a name to, such as a trip, with what it cost. The fifth put many categories into fewer. `Suggestions` lists what is worth doing next, which any app could want, and To do shows new files in a watched folder in the same list.
6. **What only that group used goes too:** keeping what was typed while a person looks elsewhere (ADR 0107), because a list of merges was the last thing that needed it. So do `TakesBack` and `GET /api/forms/{name}/last`, which found the newest merge to undo. An Undo after a change that was just saved works as before.
7. **Five of the 18 that nothing used get a use in Redoubt Home, and stay.** `Figure`, `Past` and `Filters` make its Costs page: what was paid, by month, for the house or for one thing in it. `Notices` and `Suggestions` are its part of To do: late work to settle, and work that comes up. An app about almost any subject has numbers, a course over time, a way to narrow them, and things to do.
8. **The other 13 go last.** Some are a second way to do what a kept one does: `Series`, `Lines` and `Columns` beside `Past`, `Differences` beside `Listing`, `Choice` beside `Filters`, `Asking` beside `Notices`. The rest are a table to edit many rows in, and typing that fills in lists (`Sheet`, `Opened`, `Check`, `Typing`, `Sentence`), a screen in steps (`Steps`), and a link to a queue (`QueueLink`). They are large, and Redoubt Home has no work for them. An invented use would teach a reader nothing. Any of them can come back from the history, once an app here needs it.
9. **What only those 13 used goes too:** `PackSurface.asking` and `elsewhere`, the endpoints that read typed words and the rows of a sheet, the reading that ran while someone typed, and the part of `Word` that stepped through time. In a trace, `opens` no longer holds the words of a sentence or what an agent looked into. The field stays in `ReadingEvent`, because a trace from before has them, and because [ADR 0157](0157-an-app-says-what-it-answers.md) uses it for "What can you do?".
10. **Each group that goes raises the version of the interface for apps.** The first made it 5 and the harness 0.5. The second made them 6 and 0.6, the third 7 and 0.7, and the last 8 and 0.8. An app made for an earlier version is refused when Redoubt starts, with a message that names both versions.
11. **An app that uses a removed kind stays on the last version that had it.** For `Planning` and `Balance` that is 0.4, for the second group 0.5, for the third 0.6, and for the last 0.7. It can't bring its own part of the page.

## The kinds

"Tests" means that a test here builds a screen with it. "Nothing" means that only the harness's own code names it.

| Kind | What uses it here | What happens to it |
|---|---|---|
| `Listing` | Sample app, guide, tests | Stays: any app has rows to show |
| `Paragraph` | Sample app, tests | Stays: a sentence whose numbers name their question |
| `Adding` | Sample app, guide | Stays: a form to add one thing |
| `Inquiry` | Sample app | Stays: it offers what the app's agent can look into |
| `Figure` | Sample app, tests | Stays: one number and the rows behind it |
| `Series` | Tests | Removed in 0.8 |
| `Lines` | Tests | Removed in 0.8 |
| `Past` | Sample app | Stays: one thing over time, a column for each step |
| `Columns` | Nothing | Removed in 0.8 |
| `Differences` | Tests | Removed in 0.8 |
| `Sheet` | Tests | Removed in 0.8 |
| `Opened` | Tests | Removed in 0.8 |
| `Filters` | Sample app, tests | Stays: it narrows what a screen shows |
| `Choice` | Tests | Removed in 0.8 |
| `Sentence` | Nothing | Removed in 0.8 |
| `Typing` | Nothing | Removed in 0.8 |
| `Check` | Nothing | Removed in 0.8 |
| `Notices` | Sample app, tests | Stays: questions from fixed checks |
| `Asking` | Nothing | Removed in 0.8 |
| `QueueLink` | Tests | Removed in 0.8 |
| `Steps` | Nothing | Removed in 0.8 |
| `Invite` | Nothing | Removed in 0.6 |
| `Prompts` | Nothing | Removed in 0.6 |
| `Buildup` | Tests | Removed in 0.7 |
| `Beside` | Tests | Removed in 0.7 |
| `Flow` | Nothing | Removed in 0.6. Back with a use since [ADR 0172](0172-a-drawing-of-how-an-amount-divides.md) |
| `Swings` | Nothing | Removed in 0.6 |
| `StandsOut` | Nothing | Removed in 0.7 |
| `Findings` | Nothing | Removed in 0.6 |
| `NamedThings` | Nothing | Removed in 0.7 |
| `Merging` | Nothing | Removed in 0.7 |
| `Suggestions` | Sample app | Stays: what is worth doing next |
| `Planning` | Nothing | Removed in 0.5 |
| `Balance` | Nothing | Removed in 0.5 |

## Rejected

- **Letting an app bring its own part of the page.** An app's code would then run in the page, beside everything the page can read and approve. That needs a design of its own.
- **Keeping `Findings` as a general list.** `Notices` already shows what fixed checks found, with the rows behind each and an answer.
- **Moving the removed kinds to a separate package.** The page is built once, with every part in it, so a package can't add one.
- **Removing every unused kind at once.** The change would be too large to review, and some kinds only lack an example.

## Consequences

- An app on 0.4 gets no fixes from 0.5 by itself. Each one that it needs, security fixes included, has to be carried to a branch for 0.4 by hand. That lasts until the app does without the removed kinds, or until an app can bring its own.
- Every kind that is left has a use in Redoubt Home. A new kind comes with one.
- No screen has two columns of blocks any more. The removed kinds were the only ones laid out beside another block.
- An app has no table to edit many rows in at once. A row opens on its own page, and one form changes one thing. [ADR 0160](0160-a-person-orders-the-work.md) brings one back, for Redoubt Home's work list.
- The page keeps nothing that was typed on a screen while a person looks at another one, and no longer warns before a reload. No other kind of block used that. A new one that takes long to fill in would need it back.
