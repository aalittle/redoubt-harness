# ADR 0142: One command shows it working, and a test follows the guide

Status: accepted, Dec 31, 2026 (#337). Adds to [ADR 0140](0140-a-sample-app-of-its-own.md).

## Context

Seeing Redoubt work took seven steps, a 4.54 GB model and a loop of `sed`. There was no page that said how to build an app. A guide goes stale without anyone noticing, unless something runs it.

## Decision

1. **`scripts/demo.py` is the first thing a new reader runs.** It makes `.env`, starts Postgres, builds the page if it is missing or old, loads the sample app's made-up house and opens the page. It uses no model. Running it again does only what isn't done. With `--with-model` it gets the recommended model, through `scripts/prepare.sh`, which shows the licence and asks (#32). That choice is in a file of the demo's own, `~/.redoubt/sample/model.json`, so the model of a person's own Redoubt stays as it is.
2. **It makes the passwords, and never changes a file that is there.** They are random, in a file that only that account can read. It stops if a file that is there still has a password from the example. A new file also gives Docker a name of its own for the database, so that two copies in folders of one name don't share one (#3). It leaves out what the Terminal says about a database, such as another copy's `REDOUBT_ENV_FILE`, and names what it left out (#9). The port and where the models are stay. `scripts/sample_app.py` does the same (#27). If the passwords still don't fit the database, it shows which port and role refused, and says what to do. It never deletes a database, and never suggests it.
3. **`redoubt web --open` opens the page, on a Mac only.** The link holds the key that keeps other accounts out. A command's arguments can be read by every account on the computer, so the link goes to `osascript` through its input. On Linux, `xdg-open` takes it only as an argument, so the link is printed and a person opens it.
4. **`scripts/sample_app.py --app FOLDER` runs any app.** Each has a database and a folder named for it. The first app to use a name keeps it: another folder of the same name is refused, so two apps never share data. A link in the app's folder is refused too, because what it leads to would be copied.
5. **`docs/build-an-app.md` is the guide, and `tests/test_guide.py` reads it.** The test writes each file that the page shows and runs each command. A command or a block that it doesn't know fails the test.
6. **`read_only` is in the interface.** Every app needs to run a query as its read role and turn an error into words. The sample did it by hand.

## Rejected

- **Put the demo in `redoubt`.** Making the passwords and starting Docker is about this repository, and not about an installed Redoubt.
- **Use the finance app for the demo.** It is larger, and what it does best needs the model.
- **A guide with its files in a folder, and a test of the folder.** The page and the folder would drift apart.

## Consequences

- Between two checks of the port, another program could take it and be sent the link. The key in it opens nothing, because Redoubt then can't start.
- The test asks for the pages without a browser, and a scripted reply stands in for the model. The form was tried in a real browser while the guide was written.
- An app's overview (`letter`) draws only some blocks, and leaves out the others without a word. The guide uses an ordinary screen.
