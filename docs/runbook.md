# Runbook

How to run Redoubt on your own data. Everything stays on this computer. To only try it, use [the demo](../README.md#see-it-work).

These commands use the app that is installed with `uv sync`, which is the sample app, [Redoubt Home](../examples/home_maintenance/README.md). To use your own, [add it](#add-or-remove-an-app).

## Start it

Once, and again after pulling new code:

```bash
uv sync
```

```bash
docker compose up -d
```

```bash
uv run redoubt db setup
```

```bash
uv run python web/build.py
```

`db setup` creates the tables or adds new ones. It never removes data, and it is safe to repeat. `build.py` builds the page, and downloads its pinned packages.

Every time:

```bash
uv run redoubt web
```

Open the link it prints. It is new each time Redoubt starts, and it keeps other accounts on this Mac out, so a bookmark of the plain address won't work. Ctrl-C stops Redoubt. Only this Mac can reach it. The profile switcher says who you are; it is not a login.

After an update (`git pull`), run `uv sync`, `uv run redoubt db setup` and `uv run python web/build.py` again, then restart `redoubt web`. `redoubt web` refuses to start on a database that is out of date.

## Add people

A household has one owner to start with. To name it and yourself:

```bash
uv run redoubt household create "Our home" --owner Ana
```

That household is for real data. Add `--made-up` for one that isn't, and never put real data in it: a cloud model can be turned on there.

Add another person on the page, or propose them here and approve the id it prints. They can look and ask, unless you add `--role owner`:

```bash
uv run redoubt household add Ben
```

Once there are several people, say who you are with `--as Ana`.

## Back up and restore

```bash
uv run redoubt db backup
```

It saves one file in `~/.redoubt/backups/` and prints its name. Removing an app does the same by itself. The file has everything you imported and is **not encrypted**. Members' notes and chats are not in it. Old files stay until you delete them.

A backup goes into an empty database, never over the one you have. Make one beside it and look:

```bash
REDOUBT_DATABASE=redoubt_restored uv run redoubt db setup
REDOUBT_DATABASE=redoubt_restored uv run redoubt db restore ~/.redoubt/backups/FILE.zip
REDOUBT_DATABASE=redoubt_restored uv run redoubt web
```

To keep using it, put `REDOUBT_DATABASE=redoubt_restored` in `.env`. The first database stays as it was. Use the version of Redoubt that made the file.

## Add or remove an app

An app comes as one file that ends in `.whl`.

```bash
uv run redoubt app add FILE
uv run redoubt app list
uv run redoubt app remove NAME
```

`add` says what the app is and asks first. **An app has full access**: it can read, change and send your files and everything Redoubt keeps, so add one only if you trust whoever made it. Then it makes the app's tables. To update an app, add the newer file. Its data stays. Each app with screens has a page of its own, at `/apps/NAME/`. The link that `redoubt web` prints opens the first one by name, and a bar along the top leads to the others.

`remove` **deletes everything the app saved**, after a backup. Your household, its people and members' notes stay. To see the data again, put the backup in a new database, as above, with the app added to it: `REDOUBT_DATABASE=redoubt_restored uv run redoubt app add FILE` in place of `db setup`.

Stop `redoubt web` before you remove an app, and start it again after you add one.

The sample app is installed with `uv sync`. `remove` tells you to take it out with `uv` first: `uv sync --no-dev`.

## Use another model

For the demo alone, `uv run python scripts/demo.py --with-model` gets Gemma and uses it there. On Linux, start a model in another program, choose it as below with `uv run python scripts/sample_app.py` in place of `uv run redoubt`, and run the demo again.

Redoubt runs two models itself, Gemma 4 E4B and Command R7B. An owner changes between them in Settings, on the page Model, and no restart is needed. In a terminal it is:

```bash
scripts/prepare.sh gemma-4-e4b             # downloads it if it is missing, and uses it; or: command-r7b
uv run redoubt model use command-r7b       # uses one that is downloaded; restart `redoubt web` after this
uv run redoubt model list                  # both, with their licences
```

Only the one that answers is in memory. To delete one, delete its folder in `~/.redoubt/models/`.

Redoubt can also ask a model that another program on this computer runs, such as LM Studio, Ollama or llama.cpp's server. Start that program's server first, then:

```bash
uv run redoubt model list --port 1234      # what it offers: 1234 is LM Studio's port, 11434 Ollama's, 8080 llama.cpp's
uv run redoubt model use NAME --port 1234
```

Restart `redoubt web` after that. From then on, every question to a model goes to that one: suggestions, the agents and Ask. `uv run redoubt model` says which one is used, and `uv run redoubt model reset` goes back to one that Redoubt runs itself: Command R7B if it is here, or else Gemma.

**That program gets your questions and rows from your data.** Redoubt sends them only to this computer, and refuses the cloud models that Ollama offers. It can't see what the program does next. So before you choose one:

- In LM Studio, turn off LM Link, under Settings.
- In Ollama, set `OLLAMA_NO_CLOUD=1` before you start it.

The page shows "Can't confirm" beside "No question is answered by a cloud model" on a day when such a model answered, because Redoubt doesn't know.

Another model may be better or worse than those two. `uv run redoubt evals` measures the one that is chosen.

## See what it did

Under each answer in **Ask** is how the question was read, with the words that each part came from. **Change** sets a part to something else, and the answer changes with it. Beside that, **The steps** opens the trace: every step the harness took, in order. Choose a step to see everything it recorded, and the small **i** beside it to see what it is.

**Asked before** lists your own questions, newest first, including ones an owner asked in the terminal. **Open** works the answer out again from your data as it is now, so an amount can differ from the first time. The amounts themselves are not kept. The address of the page leads to the same question, also after a reload, until its trace is deleted. For a question that a model answered in the terminal, only the steps are kept.

## Add a person

Open **Settings**, **People and permissions**, and go to **Who uses this**. Type a name and choose what they may do. A viewer can look, ask and keep notes. An owner can also approve changes, import files and add people. They then pick their name at the right of the bar along the top, or under Menu on a phone. It is not a login. To change what someone may do later, press **Change** beside their name, choose, and press **Save**. **Undo** is there for a moment. It counts at once, also in a page that they have open. You can't change your own, and the household always keeps one owner. Nobody can be removed yet.

## If something goes wrong

| What you see | What to do |
|---|---|
| "Redoubt has stopped on this computer" | Start `uv run redoubt web` again, open the link it prints, then press the button. What was on the page is still there |
| "Redoubt was started again", or "Open Redoubt from its link" | Open the link in the terminal where `redoubt web` runs. Each start has a new one |
| "I don't know if that was saved" | Press **Look again** before you repeat anything. The page then shows what was saved |
| "There is no model to ask on this computer" | Totals and questions still work. `scripts/prepare.sh` downloads the model |
| "could not connect to the database" | `docker compose up -d`. If it is running, check the passwords in `.env` and run `uv run redoubt db setup` |
| "the database connection was lost, so this may or may not have been saved" | Look for the change on the page before you do it again |
| "The screens are not built yet" | `uv run python web/build.py` |
| "This copy of Redoubt was packaged without its screens" | Whoever made the package left the page out. Run `uv run python web/build.py` in the repository, then `uv build`, and install that one |
| "the app X has data here, and is not installed" | Its files are gone, such as after `uv sync` or on a new computer. `uv run redoubt app add FILE` puts it back with its data. `uv run redoubt app remove X` deletes the data, after a backup |
| "the app X is installed, and has no place here yet" | `uv run redoubt db setup` |
| "the app X reads through other names than this database has" | `uv run redoubt db setup`. It saves a backup first, and changes no row |
| "X and Y can't be in one Redoubt" | Both read through the same login or schema. One of them needs a newer version. Until then, keep one, or give it a database of its own with `REDOUBT_DATABASE` |
| "this version of X reads through another login or schema" | An app that you put in with `redoubt app add` can't change these names in place. Run `uv run redoubt db backup`. Set `REDOUBT_DATABASE` to a new name in `.env`, and run `uv run redoubt app add FILE` and `uv run redoubt db restore BACKUP`. The old database stays as it was |
| "No app is installed" | The page works, but there is nothing to import or ask about until you [add an app](#add-or-remove-an-app). `uv run redoubt household create` still makes your household |
| "port 8321 is in use" | Redoubt is running already, or another program has the port. The message says what to type to start it on another one |
| "the CSRF token is missing or wrong" | Reload the page. Another tab changed the profile, or 12 hours passed. |
| "the Host header is not this server" | Use the address it printed, not another name |
| A proposal says it expired | Make it again. Proposals last a day. |

Traces are in `~/.redoubt/traces/`. They hold your questions and the SQL, so treat them as private. `redoubt web` deletes them after 30 days. The first time that would delete something, it tells you and waits: `uv run redoubt traces` lists the old ones, and `uv run redoubt traces --delete-old` says yes. To keep them longer, use `uv run redoubt traces --keep 90`. Backups in `~/.redoubt/backups/` are not deleted.

