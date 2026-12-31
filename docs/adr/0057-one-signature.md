# ADR 0057: The signature is a list of changes that says how each one got in

Status: accepted, Dec 31, 2026 (#199). ADR 0114 changes how To do does it. [ADR 0115](0115-to-do-holds-the-rest.md) moves the signature there, for what matches an earlier choice. The two kinds of change that it names are the finance app's.

Implements ADR 0047. Replaces the save button on each store from ADR 0056.

## Context

ADR 0047 decided what one signature may hold. This record is about how the server knows, and what happens when a reply is lost.

## Decision

- **`signature` in `approvals.py` makes a kind of proposal that holds any number of changes, of kinds that a pack names.** Finance names two: setting categories, and adding a rule. Each is checked, applied and described by its own kind, in one transaction.
- **Each change says how it got in**: `before` or `chosen`. It is stored, traced and shown on the card.
- **`before` is checked when it is applied**, in the same transaction, with the transactions and the suggestions locked. Finance accepts it only where the waiting suggestion comes from an approved rule or the store's own purchases, and is for that category. A guess by the model is refused, and everything else in the signature with it.
- **A rule can only be `chosen`**, because it is shown beside a choice. As in ADR 0036, the server works it out again and refuses another one.
- **The page sends the number on its button.** The harness undoes an approval that changes another number of rows.
- **The page makes the signature's id**, and it becomes the proposal's id. If the reply is lost, the page asks the record about that id before it offers to sign again. The same id can't be used twice.
- **What needs a choice comes last in the letter**, after the charts, and the signature closes it.
- **Nothing that would be signed is folded away.** What was seen before is signed without a press for each, so all of it is on the page. A way of writing the name that nobody has filed is written out beside it.

### Answers about money coming in are not in it

ADR 0047 lets a signature hold answers the person pressed. Today there is one such question in the letter: is this your pay? (ADR 0049). Its answer is still saved when it is pressed. The letter has no total until then, so waiting for a signature would mean signing a page with no figures on it.

## Rejected

- **Trusting the page about what is a guess.** Any program on this computer that holds the session could then save guesses as if they were decided.
- **Checking before the proposal is stored, and not when it is applied.** The model could replace a suggestion in between.
- **Having the server work out the list by itself.** Then something that arrived after the person read the page would be signed unread.

## Consequences

- The server knows that a guess was sent as chosen. It can't know that the person looked.
- If the rule for a choice can't be shown, the choice is signed without one, and no rule is proposed later.
- If the database is busy at that moment, the signature stays in Review as a waiting proposal for 24 hours. Signing again works. The older one can then only be refused, because its rows have changed.
- ADR 0058 says how a signature is taken back.
