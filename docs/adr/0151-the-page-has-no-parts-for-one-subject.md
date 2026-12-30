# ADR 0151: The page has no parts made for one subject

Status: proposed (#34). It replaces [ADR 0130](0130-both-plans-are-kept.md), and the parts of [ADR 0107](0107-typed-work-outlives-a-look-elsewhere.md) that are about a plan. It follows the rule for versions in [ADR 0145](0145-the-harness-and-each-app-are-packages.md).

## Context

An app describes its screens with blocks, and the page draws them ([ADR 0028](0028-packs-describe-screens.md)). There were 34 kinds. The sample app and the guide use 4. Many of the others were made for one app about money, which is not in this repository. A reader has to go through all of them to learn what the harness is, and nothing here shows most of them working.

## Decision

1. **A kind of block stays if apps on different subjects could want it, and something in this repository shows it.** A kind made for one subject goes, with its class, its part of the page, its styles, its tests and its text in [page.md](../page.md).
2. **`Planning` and `Balance` go first.** One was a yearly plan with goals. The other was two lists of what someone owns and owes, typed once a year. Each had its own sums and its own words about money in the page's code.
3. **What only they used goes too:** keeping what was typed when someone else saves first, and `GET /api/proposals/{id}`, which said who that was. What was typed into a list of merges is still kept while a person looks elsewhere.
4. **The interface for apps is version 5, and the harness is 0.5.** An app made for version 4 is refused when Redoubt starts, with a message that names both versions.
5. **An app that uses a removed kind stays on 0.4.** It can't bring its own part of the page.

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
| `Invite` | Nothing | Goes or stays with `Steps`: it is the way into them |
| `Prompts` | Nothing | Goes or stays with `Steps`: questions to talk about in a step |
| `Buildup` | Tests | To decide |
| `Beside` | Tests | To decide |
| `Flow` | Nothing | To decide |
| `Swings` | Nothing | To decide |
| `StandsOut` | Nothing | To decide |
| `Findings` | Nothing | To decide |
| `NamedThings` | Nothing | To decide |
| `Merging` | Nothing | To decide |
| `Suggestions` | Nothing | To decide |
| `Planning` | Nothing | Removed here |
| `Balance` | Nothing | Removed here |

"Needs a use" is work that #34 still has to do: the sample app or the guide shows the kind, or it goes.

## Rejected

- **Letting an app bring its own part of the page.** An app's code would then run in the page, beside everything the page can read and approve. That needs a design of its own.
- **Moving the two kinds to a separate package.** The page is built once, with every part in it, so a package can't add one.
- **Removing every unused kind at once.** The change would be too large to review, and some kinds only lack an example.

## Consequences

- An app on 0.4 gets no fixes from 0.5 by itself. Each one that it needs, security fixes included, has to be carried to a branch for 0.4 by hand. That lasts until the app does without the removed kinds, or until an app can bring its own.
- Each later pull request that removes a kind changes the interface again, so it raises the version again.
- The page no longer compares what was typed with what someone else saved meanwhile. A list of merges is now the only thing typed that it keeps while a person looks elsewhere, and it did not compare that before either.
