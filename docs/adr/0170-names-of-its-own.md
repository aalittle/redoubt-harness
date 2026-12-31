# ADR 0170: Each app has a read login and a read schema of its own

Status: accepted, Dec 31, 2026 (#110). Carries out rule 4 of [ADR 0005](0005-agents-over-domain-packs.md). Adds to [ADR 0144](0144-an-app-owns-only-its-own-tables.md), and changes two consequences of [ADR 0146](0146-add-and-remove-an-app.md).

## Context

ADR 0005 says that each app reads through a login of its own, `redoubt_read_NAME`, which sees that app's views and nothing else. Redoubt Home and the app in the guide both used `redoubt_ask` and the schema `ask`. So no two of them could be in one Redoubt, and the error listed the names of roles and not of apps. A new login also needed a new password in `.env`.

## Decision

1. **Redoubt Home reads through `redoubt_read_home_maintenance` and the schema `home`.** The guide's app does the same with its own names.
2. **The password of a login that starts with `redoubt_read_` is worked out from the owner's**, as an app's owner's is (ADR 0144). Any other name still needs its line in `.env`.
3. **`redoubt db setup` moves an app that has other names than the database knows.** It renames the schema with its views in it, gives the new login what the old one had, takes it from the old one, and writes the new names down. This is one transaction, and no row is written. The old login goes too, unless another database on the server uses it.
4. **It saves a backup first**, and moves nothing if that fails.
5. **Only setup moves.** `redoubt db migrate`, `ask` and `web` stop and say to run it.
6. **Two apps that want the same login or schema are both named**, with what they share.

An app may still use any names, and `redoubt_ask` is one. So the interface keeps its number.

## The way back

The move works in both directions, because it goes from what the database has to what the installed app says. An older Redoubt doesn't have the move. To go back to one, take a backup and restore it with that version into a new database ([runbook](../runbook.md#back-up-and-restore)): the tables are the same, so either version reads the other's backup. If an older version was started on a moved database, it stops at its audit, and it leaves an empty schema `ask`. The next setup with this version takes that away.

## Rejected

- **A migration of the app that makes the views again under a new name.** An app's files can't change roles, and a file can't remove a schema that it needs to be able to run.
- **Copy the data into a new database.** It writes every row to change two names.
- **Let the harness name both, and take the fields away.** Then every app would have to change at once.
- **Move an app in `redoubt app add` too.** Adding can fail halfway, and then puts the older files back. It still refuses a version that reads through other names, and says how to take the data along: a backup, restored in a new database.

## Consequences

- Everyone with a house log has to run `redoubt db setup` once after this update. Until then Redoubt says so and doesn't start.
- `redoubt web` has to be started again after the move. One that is running can't read until then.
- The backup has no members' notes in it, as always. The move doesn't touch them.
