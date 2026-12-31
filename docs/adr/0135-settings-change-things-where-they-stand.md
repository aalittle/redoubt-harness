# ADR 0135: Settings change a thing where it stands

Status: accepted, Dec 31, 2026 (#428). It changes ADR 0068, and ADR 0075 for joining one category with another. The parts about accounts and categories are the finance app's. What holds here is the page for rules and notes, and saving on the press.

## Context

Rules held up to 14 forms, for categories and stores as well as for rules. Each change there was proposed, and then approved on another page. On Accounts and Categories a person ticked a row, chose what to do from a list, and confirmed a card, also to change one name.

## Decision

1. **Each form is where its thing is.** Adding a category is at the end of Categories, and adding a rule beside the rules. What a category counts as and its heading are lists on its row. A rule has its own button to remove it.
2. **A press on a name opens the thing beside its list**, as a purchase does (ADR 0120), with everything that can be done with it. What can't be done says why. A category in use can't be removed: it says how many rows to move first, and opens them.
3. **Each change is saved on the press, with Undo** ([ADR 0113](0113-what-has-an-undo-saves-at-once.md)). `undo_change` now returns an account's name and type, a category's name, heading and what it counts as, one that was added or removed, and a rule that was removed. It has the checks of the change itself, and refuses if something changed since.
4. **Joining is a merge**, also for two. So it has a backup first, and an undo. The move of ADR 0068 had neither, and no page offers it now.
5. **Many at once stay together.** Ticked categories can still go under one heading, be counted another way or be joined, with a card first. Merge categories is opened from Categories and has no tab.
6. **Rules and notes share a page.** A rule says how many purchases it matched and how many of those you kept. The one that is used the most comes first.
7. **A new rule asks two things:** which words, and which category. It matches a name that has those words anywhere. `redoubt rule add` still takes an exact name, a beginning and a priority.

## Rejected

- **A card before a rename.** It showed what the person had just typed.
- **Removing a category together with its rows.** The rows would wait in To do again without anyone having said so.
- **"Nothing leaves this computer" as the headline of People and permissions**, as the board has it. Redoubt doesn't record network traffic, so nobody could check it.

## Consequences

- An undo of a name leaves the name that was taken back as a former name. A file that says it still finds its way.
- A category that was removed and came back has a new number. Nothing was filed under the old one.
- A page of one thing has an address, so a reload opens it again. If it was renamed since, the list opens.
