# ADR 0144: An app owns its own tables and nothing else

Status: accepted, Dec 31, 2026 (#338). Replaces "a pack's grants run in the pack migration" in the technical design. Adds to [ADR 0103](0103-no-app-sql.md).

## Context

Every migration ran as `redoubt_owner`, which owns the database. So the SQL files of an app could switch off the protection on members' notes, read them, change what was approved, or read another app's tables. A security review found this. The audit would have caught some of it, after it had run.

## Decision

1. **Each pack has a role and two schemas.** `redoubt_pack_NAME` owns `pack_NAME`, where its tables are, and its read schema, such as `ask`. The harness's tables stay in `public`. Bootstrap makes all three, and every grant on them. A migration only makes tables and views.
2. **A pack's migrations log in as that role**, on a connection of their own. A `set role` on the harness's connection would not do, because a file could take it back with `reset role`.
3. **That role can point at two ids of the harness's**: `household.id` and `import_batch.id`, with `references`. It can't read either table. It gets nothing else outside its schemas.
4. **It can't write functions.** A trigger or a check runs as whoever saves the row, so a function in one could borrow the rights of somebody with more. Bootstrap takes the languages `sql` and `plpgsql` away from every role but `redoubt_owner`. That also stops `do` blocks.
5. **A restore fills a pack's tables on a login of that pack's role.** It used to do it as the superuser. A `check` can call Postgres's own functions, and some of those read files on the server when a superuser runs them. A `set role` on the superuser's login would not do, for the reason in 2. The tables point at each other, so that login must not check what points to what. Only the superuser can allow that: the setting is stored for the role while it logs in, and then taken away.
6. **The role's password is worked out** from the owner's in `.env`. So an app needs no new line there, and `db migrate` still needs no superuser.
7. **`redoubt_app` finds tables by name in `public` first, then in each pack's schema.** This is stored for each database, because two databases on one server can have other packs. A pack's table can't stand in for one of the harness's, and the audit refuses the same name in two places.
8. **The audit checks all of this**, after `db setup` and each time `ask` or `web` starts. It also refuses what an app can write in its own schemas that would run later with somebody else's rights:
   - A view with `security_invoker`. It reads as whoever asks, and `redoubt_app` can read the harness's tables.
   - A check, default, policy or view that calls a function that isn't a plain calculation, apart from five such as `gen_random_uuid`. With `set_config`, a check could change which member `redoubt_app` acts for.
   - An operator, a cast, a conversion, a rule, or a table in the read schema, which a backup would leave out.
9. **An app made for the older interface is refused.** `INTERFACE` is now 4, because the older migrations made the schema and grants themselves.

## A household from before

`redoubt db setup` moves it, in one transaction: the pack's tables, views and sequences get their new owner and schema. No row is written. A table that somebody made by hand in `public` moves too, and the output names each one. It moves a database only if one pack has tables in it. With two it can't tell whose is whose, so it stops and changes nothing.

The first migration of finance and of the sample app changed, because the old text can't run with fewer rights. Each names the hash of the text it replaces (`-- replaces sha256 ...`), and the runner accepts either.

## Rejected

- **Keep the owner's role, and look for bad SQL in the text.** SQL can be written in too many ways.
- **A password for each app in `.env`.** Everyone would have to edit it with each app they add.
- **Let a file's row in `schema_migrations` be written by the pack.** It could then say anything about any pack.

## Consequences

- **This is about an app's SQL files. It is not a wall around an app.** Its Python runs inside Redoubt, with the same rights as Redoubt, and can read the notes and `.env`. Until it runs in a process of its own, install only an app whose author you trust.
- A pack's file and its row in `schema_migrations` are on two connections. If the computer stops between the two commits, the file has run and the row is missing, and the next run fails on a table that is there already. The time between them is a few milliseconds. A file with `commit` in it leaves the same state. It is refused, but what came before the `commit` stays.
- A restore also saves on two connections. The pack's rows are saved first. If the computer stops in between, there is no household yet, and the restore can be run again.
- After the move, an older version of Redoubt refuses the database. To go back, restore a backup made before.
- A pack that needs to point at another of the harness's tables needs a change to `PACK_MAY_REFERENCE` in `migrate.py`.
