# ADR 0138: Files wait in a folder, and a person adds each one

Status: accepted, Dec 31, 2026 (#454). ADR 0139 does the same for a file that is chosen by hand. It adds to ADR 0131 and ADR 0133.

## Context

Bank files come once a month, one for each account. Choosing each on the page, and remembering which are done, is the part of the chore that Redoubt can take over. Getting them from the bank is not: a program that signs in needs the person's password, and banks can refuse to cover a loss after that.

## Decision

1. **One folder, `~/Redoubt files`.** The person makes it with a press on the page. `REDOUBT_FILES_DIR` names another.
2. **Redoubt only reads it.** It never changes, moves or deletes a file. It follows no link.
3. **A file is known by the SHA-256 of what it holds.** `import_batch` has that for every import, so a file that was added is not offered again, whatever its name, and nothing new is stored. One that was taken out again is offered once more.
4. **The folder is only another way to answer question 1.** A file in it goes through the same numbered questions, and ends on the same page with the same way to take it out. Nothing is added until the last question's button. The folder is never the approval.
5. **The last question also shows what is new**: how many rows, how many are in already, and the new ones. ADR 0131 left that count out because another import can make it wrong. Point 7 is the answer to that.
6. **What they see is the import itself, rolled back.** It runs in a transaction that always ends in a rollback. A second way to work out what is new could differ from what is then saved.
7. **The button says what was shown.** The page sends back a hash of it. The server looks again first. If anything differs, such as after another import, it adds nothing, and asks again with what is new now. No other file goes in from a page in between. One from the terminal in that instant is not covered.
8. **The page asks for a file by its hash,** and never sends a name or a path. So no request can read another file on the computer.
9. **Only an owner sees any of it.** What is in the files is not in the household yet.

## Rejected

- **Adding files as they arrive.** A file in the wrong account, or with its sign turned, would change every total with nobody looking. It would also break the rule that nothing writes without a person.
- **Moving added files to a second folder.** They are the person's, and a program that moves them surprises.
- **Watching Downloads.** It holds everything else too, and macOS asks before a program may read it.
- **Guessing the account from the headings.** ADR 0131 chooses no account for anyone, and two cards from one bank look the same. So a file that names no account asks each time.
- **A program that runs while Redoubt is closed.** Nothing can be shown then.

## Consequences

- The files stay until the person deletes them, and they are not encrypted.
- Looking takes the household's lock for as long as the import would, usually well under a second.
- A look is not traced, because nothing was decided. An import is.
- A file with nothing new stays on the list until the person takes it off, which records it as an import of no rows.
