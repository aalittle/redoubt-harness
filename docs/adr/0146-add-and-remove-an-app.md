# ADR 0146: One command adds an app, and one removes it

Status: accepted, Dec 31, 2026 (#340). [ADR 0170](0170-names-of-its-own.md) changes the consequence about passwords. Adds to [ADR 0007](0007-packs-found-through-entry-points.md), [ADR 0144](0144-an-app-owns-only-its-own-tables.md) and [ADR 0145](0145-the-harness-and-each-app-are-packages.md).

## Context

To add an app, a person needed `uv` and to know which environment Redoubt runs in. `uv sync` then took the app out again. After an app was removed, its tables stayed, the audit took them for something planted, and Redoubt no longer started. A Mac app that is signed can't be changed either, so an app could never go inside it.

## Decision

1. **`redoubt app add FILE`, `redoubt app list` and `redoubt app remove NAME`.** The file is a Python wheel, one file that anyone who builds an app can make.
2. **Redoubt unpacks the file into `~/.redoubt/apps/NAME/`**, and Python finds it there. It uses no package installer. Nothing in the environment or the program changes, so an update of the harness keeps the app.
3. **It looks before it asks, and asks before it runs anything.** Reading the file runs none of its code. A file is refused if it would write outside its own folder, holds a link, has more than one package, has parts for one kind of computer, asks for a package that Redoubt doesn't have, or has the name of a module that is here. It is unpacked in pieces and up to a limit, because a small file can hold gigabytes. Then Redoubt says that an app has full access, and waits for `yes`.
4. **Adding does what `redoubt db setup` does**, and ends with the audit. If anything fails, a new app is taken out again and an older version is put back. If some of a newer version's migrations are in already, its files stay, because the older ones don't know the tables. Three things are refused before the database changes, because undoing them could touch another app: adding one while another app's files are gone, a schema that belongs to somebody else, and a newer version that reads through another login or schema.
5. **The same command puts a newer version in place.** The data stays.
6. **The database has a record of its apps**, in `installed_app`: the pack's name, its read role and its read schema. The migration runner writes it, and `redoubt_app` can't read it. With it, the audit can say "the app X has data here, and is not installed" and give the two ways on. Redoubt still doesn't start in that state, because nothing can show or check what those tables hold.
7. **Removing deletes the app's data, after a backup.** Nobody can write to the tables from before the backup until the end, so no row is lost in between. Its two schemas, its migrations' history and its roles go, in one transaction. So does what the harness wrote down about it: its imports, its proposals and approvals, and the lines of the write log about its tables. Members' notes, runs, budgets and traces stay.
8. **`redoubt app` never loads an installed app's code to show its commands.** An app that can't start stops every other command, and must still be possible to replace or remove.
9. (Changed by [ADR 0171](0171-several-apps-in-one-window.md): Redoubt shows every app.) **One app with screens.** A second is refused by name, before the database changes. An app without screens can stand beside it.

## Why the write log's lines go

The write log is there so that the app's own process can't hide a change: `redoubt_app` still can't delete from it. Removing an app is a person's own command, with the superuser's password. The lines hold the app's data, such as an amount before and after. Many name a row by a number, and an app that is added again starts counting from 1, so an old line would point at a new row. The trace says that the app was removed, and the backup has the lines.

## Rejected

- **Run `uv pip install` or `pip`.** Neither is there in a Mac app, and both write into the environment.
- **Keep the data when an app is removed.** The tables would stay with nobody to show or check them. The backup keeps the data, and a removed folder that comes back finds its tables again.
- **Drop everything the role owns (`drop owned by`).** It would also take away what the role may do in another database on the same server.
- **Check a signature on the file.** There is nobody to sign for yet. The trace has the file's SHA-256.

## Review

A fresh reviewer attacked the first version and found nine problems. The worst: a failed `add` could drop the read schema of another app whose files were gone, such as finance after `uv sync`. All nine are fixed, and tests cover them.

## Consequences

- **An app still has full access.** Asking is all that stands between a bad file and everything this person can read. The checks in 3 find mistakes. They don't make a bad app safe.
- An app can't bring other packages. One that needs them has to carry them inside its own package. Redoubt compares names and not versions, and doesn't look at a package that an app asks for only under a condition.
- An app installed with Python's own tools, as in this repository after `uv sync`, is listed but not touched. Remove it with those tools, and then `redoubt app remove` deletes its data.
- Two apps can't read through one login. A second app needs a read role of its own. Since ADR 0170 its password isn't in `.env` if the role is called `redoubt_read_` and the app's name.
- With two apps, a proposal that never changed anything can't be told apart by app, so it stays when one is removed. It expires after a day.
- The household and its people stay when the app goes.
- To get a removed app's data back, restore the backup into a new database that has the app.
- A role stays on the server while another database uses it, and can then do nothing in this one.
- Everyone has to run `redoubt db setup` once after this update. Until then the audit asks for it.
