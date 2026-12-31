# ADR 0097: The harness makes the household

Status: accepted, Dec 31, 2026 (#330). Changes one rejected option of [ADR 0054](0054-an-owner-adds-people-from-the-page.md), and adds to point 2 of ADR 0013.

## Context

The household and its first owner are rows in the harness's tables, but only the finance app wrote them: once in its importer and once in its demo loader. With no app installed, or with another app, every command that needs a person stopped and said to import a file.

## Decision

1. **`redoubt household create NAME --owner PERSON` makes the household and its first owner.** Typing it is the approval, as with an import: nobody exists yet who could approve it.
2. **One function does it for everyone.** `create_household` runs in the caller's transaction, so an app whose first step brings in data can still do both or neither. The finance importer and demo loader call it.
3. **A household is for real data unless `--made-up` is given.** The kind is fixed there. The database still refuses to turn real into made-up.
4. **The trace is written before the household is saved.** With no trace, no household is made. The trace holds the owner's id and the kind of data, and no names.
5. **`redoubt household add PERSON` proposes a person**, with the same proposal as the page's form, and `redoubt approve` adds them. Only an owner may ask, and a refusal is traced.
6. **A refused `create` is traced as a block of its own kind, `household`.** It may name nobody, because there may be nobody.

## Rejected

- **Making a household during `db setup`.** Setup is safe to repeat and asks nothing. A name and the kind of data are for a person to say.
- **Adding a person at once from the terminal.** One path that skips approval is one too many.

## Consequences

- ADR 0054 rejected a terminal command for adding people, because the page should be enough. With no app installed there is no page yet.
- Before this, only `demo-load` and a signed file from the generator made a household for made-up data. Now a person can say so. The cloud model still needs each member to turn it on. The finance importer still refuses a real file in such a household, and an app that takes typed data can't check. The command says never to put real data in it.
- The write log has no row for this, because each of its rows needs a proposal or an import. The trace has it.
