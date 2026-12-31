# ADR 0103: An app has no SQL on the harness's tables

Status: accepted, Dec 31, 2026 (#355). Adds to [ADR 0100](0100-one-public-interface-for-apps.md).

## Context

ADR 0100 says which names an app may import. The finance app still ran its own SQL on the harness's tables in 14 files: to record an import, to find the last change and take it back, to say what is new, to not suggest the same thing twice, and to set up its evals. Renaming one column of `write_log` would have broken it, and the interface's version would have said nothing about it.

## Decision

1. **An app asks the harness through functions in `redoubt.app`.**
   - `src/redoubt/history.py`: proposals that wait or were refused, the last one applied, whether it still stands, what it changed, and what is news to a member.
   - `src/redoubt/imports.py`: start an import, log each row it changes, finish it, and list them.
   - `src/redoubt/household.py`: the household's id, and its first owner.
   - `redoubt.app.evals`: add a person, lift the budgets, and read the rows that the "no unapproved writes" check compares.
2. **A pack's migrations may point at a harness table** with `references`. They may do nothing else with one.
3. **`tests/test_harness_boundary.py` reads every string in a pack** and fails on SQL that names a harness table after `from`, `join`, `into`, `update` or a similar word. The names come from the harness's own migrations, so a new table is covered.
4. **An import's changes are logged as by whoever started it.** The app names the import and not the person, so the two can't differ.

## Rejected

- **Database views for apps.** An app would still depend on column names, and it could not record an import through them.
- **A database role that can't reach these tables.** It would be a real wall, but approving a proposal writes the app's rows and the log in one transaction. Fewer rights are issue 338.
- **One general "read the log" function with a filter.** Every app would work out for itself what counts as taken back, and that rule belongs to the harness.

## Consequences

- An app works out some things in Python that one query did before. The news reads each change to a transaction or category since the member last looked, and undoing a merge asks one more question for each category.
- The test looks for a table's name after certain words. SQL written another way, such as with the name in a variable, gets past it. It stops a mistake and not a hostile app.
- An app still opens the harness's database connection with all its rights.
