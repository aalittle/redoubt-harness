# ADR 0151: The page has no parts made for one subject

Status: proposed (#34). It replaces [ADR 0130](0130-both-plans-are-kept.md), and [ADR 0107](0107-typed-work-outlives-a-look-elsewhere.md). It follows the rule for versions in [ADR 0145](0145-the-harness-and-each-app-are-packages.md).

## Context

An app describes its screens with blocks, and the page draws them ([ADR 0028](0028-packs-describe-screens.md)). There were 34 kinds. The sample app and the guide use 4. Many of the others were made for one app about money, which is not in this repository. A reader has to go through all of them to learn what the harness is, and nothing here shows most of them working.

## Decision

1. **A kind of block stays if apps on different subjects could want it, and something in this repository shows it.** A kind made for one subject goes, with its class, its part of the page, its styles, its tests and its text in [page.md](../page.md).
2. **`Planning` and `Balance` go first.** One was a yearly plan with goals. The other was two lists of what someone owns and owes, typed once a year. Each had its own sums and its own words about money in the page's code.
3. **What only they used goes too:** keeping what was typed when someone else saves first, and `GET /api/proposals/{id}`, which said who that was.
4. **`Flow`, `Swings`, `Findings`, `Invite` and `Prompts` go second.** They were the parts of a yearly review of money: an amount dividing into parts, what went up and down, what stood out, the way into the review, and questions to talk about at its end. `Steps` and `Columns` stay, because a screen gone through in order and columns on one scale say nothing about a subject.
5. **`Buildup`, `Beside`, `StandsOut`, `NamedThings` and `Merging` go third, and `Suggestions` stays.** The first compared a month's spending so far with earlier months. The second set each part of one total beside another. The third listed amounts that stood out. The fourth held what someone gave a name to, such as a trip, with what it cost. The fifth put many categories into fewer. `Suggestions` lists what is worth doing next, which any app could want, and To do shows new files in a watched folder in the same list.
6. **What only that group used goes too:** keeping what was typed while a person looks elsewhere (ADR 0107), because a list of merges was the last thing that needed it. So do `TakesBack` and `GET /api/forms/{name}/last`, which found the newest merge to undo. An Undo after a change that was just saved works as before.
7. **Each group that goes raises the version of the interface for apps.** The first made it 5 and the harness 0.5. The second made them 6 and 0.6, and the third 7 and 0.7. An app made for an earlier version is refused when Redoubt starts, with a message that names both versions.
8. **An app that uses a removed kind stays on the last version that had it.** For `Planning` and `Balance` that is 0.4, for the second group 0.5, and for the third 0.6. It can't bring its own part of the page.

## The kinds

"Tests" means that a test here builds a screen with it. "Nothing" means that only the harness's own code names it.

| Kind | What uses it here | What happens to it |
|---|---|---|
| `Listing` | Sample app, guide, tests | Stays: any app has rows to show |
| `Paragraph` | Sample app, tests | Stays: a sentence whose numbers name their question |
| `Adding` | Sample app, guide | Stays: a form to add one thing |
| `Inquiry` | Sample app | Stays: it offers what the app's agent can look into |
| `Figure` | Tests | Stays: one number and the rows behind it. Needs a use |
| `Series` | Tests | Stays: a chart over time. Needs a use |
| `Lines` | Tests | Stays: a small chart for each thing. Needs a use |
| `Past` | Nothing | Stays: one thing over time, where each step opens. Needs a use |
| `Columns` | Nothing | Stays: columns on one scale. Needs a use |
| `Differences` | Tests | Stays: what made two amounts differ. Needs a use |
| `Sheet` | Tests | Stays: rows that can be changed. Needs a use |
| `Opened` | Tests | Stays: one row beside its list. Needs a use |
| `Filters` | Tests | Stays: it narrows what a screen shows. Needs a use |
| `Choice` | Tests | Stays: a closer look at one thing from a list. Needs a use |
| `Sentence` | Nothing | Stays: a question with words that can be changed. Needs a use |
| `Typing` | Nothing | Stays: one field that finds and changes. Needs a use |
| `Check` | Nothing | Stays: a change to look over before it is saved. Needs a use |
| `Notices` | Tests | Stays: questions from fixed checks. Needs a use |
| `Asking` | Nothing | Stays: a question only a person can answer. Needs a use |
| `QueueLink` | Tests | Stays: the way to what waits in To do. Needs a use |
| `Steps` | Nothing | Stays: a screen gone through in order. Needs a use |
| `Invite` | Nothing | Removed in 0.6 |
| `Prompts` | Nothing | Removed in 0.6 |
| `Buildup` | Tests | Removed in 0.7 |
| `Beside` | Tests | Removed in 0.7 |
| `Flow` | Nothing | Removed in 0.6 |
| `Swings` | Nothing | Removed in 0.6 |
| `StandsOut` | Nothing | Removed in 0.7 |
| `Findings` | Nothing | Removed in 0.6 |
| `NamedThings` | Nothing | Removed in 0.7 |
| `Merging` | Nothing | Removed in 0.7 |
| `Suggestions` | Nothing | Stays: what is worth doing next. Needs a use |
| `Planning` | Nothing | Removed in 0.5 |
| `Balance` | Nothing | Removed in 0.5 |

"Needs a use" is work that #34 still has to do: the sample app or the guide shows the kind, or it goes.

## Rejected

- **Letting an app bring its own part of the page.** An app's code would then run in the page, beside everything the page can read and approve. That needs a design of its own.
- **Keeping `Findings` as a general list.** `Notices` already shows what fixed checks found, with the rows behind each and an answer.
- **Moving the removed kinds to a separate package.** The page is built once, with every part in it, so a package can't add one.
- **Removing every unused kind at once.** The change would be too large to review, and some kinds only lack an example.

## Consequences

- An app on 0.4 gets no fixes from 0.5 by itself. Each one that it needs, security fixes included, has to be carried to a branch for 0.4 by hand. That lasts until the app does without the removed kinds, or until an app can bring its own.
- Each later pull request that removes a kind changes the interface again, so it raises the version again.
- No screen has two columns of blocks any more, but for `Steps` and an open row. The removed kinds were the only ones laid out beside another block.
- The page keeps nothing that was typed on a screen while a person looks at another one, and no longer warns before a reload. No other kind of block used that. A new one that takes long to fill in would need it back.
