# ADR 0084: Traces are deleted after 30 days, once the person knows

Status: accepted, Dec 31, 2026 (#287).

## Context

The PRD keeps traces for 30 days. The design said that a sweep did this, and nobody had built it, so every question ever asked was still on disk. An update that deletes files a person didn't know were there would be a bad surprise. Deleting can't be undone.

## Decision

1. **`redoubt web` deletes old traces** when it starts and every hour, beside the job that erases expired notes.
2. **It never deletes the first ones unasked.** If traces are already old and nobody has agreed, it lists what it would delete and gives the command. If none is old yet, it says that it will delete them from now on, and how to keep them longer.
3. **`redoubt traces --keep DAYS` changes the time.** If a shorter time makes more traces old, those wait for a yes too.
4. **It deletes only what Redoubt wrote:** a file with a trace's name, in a real folder named as a day. It follows no links, and removes a folder only when it is empty.
5. **A file written to within the time stays**, even in an old folder. A server that runs for weeks writes to one file.
6. **Each deletion is traced**, with the count and the days. If the trace can't be written, nothing is deleted.
7. **A setting that can't be read deletes nothing.**

## Rejected

- **Deleting from every command.** `redoubt ask` would do work that nobody asked it for.
- **A setting in `.env`.** A yes has to be written by Redoubt, and that file belongs to the person.
- **Moving traces to the bin.** They hold what is private, and the bin keeps it.

## Consequences

- Someone who uses only the terminal has to run `redoubt traces --delete-old` themselves.
- After the time, the reason for an old answer or approval is gone. The approval itself stays in the database.
- Deleted files can still be in a backup that the person's Mac makes, such as Time Machine.
- Backups that Redoubt makes are kept until the person deletes them.
