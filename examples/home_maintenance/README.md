# Redoubt Home, a sample app

What should be fixed first in this house? An agent looks through a made-up house log, chooses one job, and proposes a reminder. You approve it, or you don't.

It is small on purpose. Read it to see what a Redoubt app is made of.

## Run it

The quick way is [the demo](../../README.md#see-it-work): one command that sets everything up, loads the house and opens the page.

For one command at a time, run the demo once first, because it makes the passwords and the page. Then, from the top of the repository:

```bash
uv run python scripts/sample_app.py house first --fixed-order
uv run python scripts/sample_app.py approve ID      # the id that the line above printed
uv run python scripts/sample_app.py web             # the page
```

It has its own database and its own folder, `~/.redoubt/sample/`, so it never touches a household you already have. The choice of model is the one setting it shares: `sample_app.py model use` changes it for Redoubt too. After `demo.py --with-model`, it has a choice of its own. Where the app prints `redoubt`, type `uv run python scripts/sample_app.py`. Each run builds the app again, and `uv cache prune` frees that space.

`house first` without `--fixed-order` asks the local model. With no model, it says so and runs the same checks in a fixed order. `sample_app.py model status` says which model is used.

## Add something yourself

Open **Work list**. Three buttons are above the list.

- **Add a repair** takes work that is done once, such as a cracked window. If you don't know the day or the cost, leave it empty. The thing doesn't have to be in the log yet.
- **Add work that comes back** takes a new job: what it is about, the work, how often, such as "every 6 months", and what is at risk if it waits.
- **Add a note** takes something that you noticed about one thing in the house, such as "It makes a new noise".

For work that is done, press **Done** in its row. The day and what it cost can be changed in the **Done** tab.

Each is saved at once, with **Undo**. After that, **Find out** counts it. What you type in the chat, or what the model drafts, waits in **Review** until you approve it.

## Put the work in order

**Work list** has every open repair, and the work that comes back from 30 days before it is due.

- **Priority** is yours to set: Immediate, Soon or Minor. Each group says what belongs in it. What has none yet stands first, with a button for each. No model sets it, and the agents don't see it yet.
- **Do by, Estimate and Who does it** are changed in the row. Press the name for the rest, such as what is wrong. **What the columns mean** explains each column.
- **Drag a row** by its grip to move it, or use the arrow keys.
- **Remove it**, in an opened repair, is for a mistake or for work that you decide against. It isn't counted as done.
- **Done** takes a repair off the list, and gives other work its next day. The **Done** tab has the days and the costs.

Each change is saved at once, with **Undo**. A house that you loaded before this was added keeps all it has, and nothing in it has a priority until you set one.

## Settle late work

**Review** lists each job that is late. Press **I did this today**, and the work waits below for you to approve. For another day, or to give the cost, press **Done** in the **Work list**, and change it in the **Done** tab. Under it is the work that is due in the next month, which isn't in the count.

## See what it cost

**Costs** adds up what was paid in the last twelve months, this one included, and in the twelve before. Pick one thing, such as the furnace, to see only that. Press an amount to see the work behind it. A cost that nobody wrote down is not counted, and the page says how many there are.

## Ask an open question

Ask "What is the most important thing to fix next?" or "How expensive will the maintenance be this year?" on the page, under **Ask**.

- **With a model,** an agent gets every job, every open repair and every note, and can look up more, such as the costs of a year. It weighs them, and answers with a job, a repair or the facts. It says in one sentence why they answer the question. That sentence is marked as its own. Code refuses it if it finds a figure in it, and leaves it out the second time.
- **If the log alone can't answer it,** as in "What are we forgetting to maintain?", another agent answers from what the model knows about houses. The harness has a model sort the questions between the two first. It also knows the questions that the app has no answer to, so "What could I sell the house for?" is refused with a reason and a better question. General knowledge has its own part of the answer, "What the model knows in general", because nothing checked it and it can be wrong. It may say how often to do something. Code leaves out a point with an amount of money, a date, or a figure about your own records, and says how many it left out. What your log says stays apart, and code writes that.
- **Advice can go on your list.** Under "Have the chimney swept every fall" is a button, **Add to my list**. It opens a form that code filled in: the chimney, the work, every year. You can change it, and the job waits in **Review** until you approve it. "Add a yearly chimney check" under **Ask** opens the same form, also with no model.
- **If the model can't answer,** the page says so in one sentence. What the log has is folded away under it.
- **With no model,** a rule answers questions about what the work costs. For any other open question the page lists the facts, and says that nothing weighed them. The steps page says why no model answered: none was on, or how it failed.

A plain question, such as "What is late?", is answered at once by a rule, with or without a model. A rule answers only if it knows every word of the question.

Ask "What can you do?" to see the kinds of question, what each answer rests on, and what the app has no answer to, such as a fair price. That is written once, in `purpose.py`. A test asks every example in it.

The agents don't get the priority that you set in the work list, so without a model code ranks none of them, and says so. The estimates of open repairs have a sum of their own. They are not in what a year will cost, because no day is planned.

Code adds up every amount. The answer lists each job behind it, and what is not in it, such as work with no cost in the log and repairs that nobody planned.

A house that you loaded before this was added has no costs in it. They come in as you add work.

## Read it, in this order

| File | What it shows |
|---|---|
| `demo.py` | The made-up house. Eleven things, seven jobs, what people noticed, and five repairs. |
| `migrations/` | The app's tables, and the views that questions may read. |
| `house.py` | Every calculation. No model runs here. |
| `purpose.py` | What the app answers, and what it won't. |
| `agent.py` | The agent's instructions and tools, and the same checks in a fixed order. |
| `reminders.py` | The one change the agent can propose. It is made once a person approves. |
| `log.py` | The forms for a note, for work that was done and for work that comes back, and the changes they propose. |
| `deciding.py` | The changes a person makes in the work list, and how each is taken back. |
| `work_screen.py` | The work list: its rows, its columns and what they mean. |
| `often.py` | How often work comes back, read from words such as "twice a year". |
| `drafting.py` | A job drafted from advice, or from what a person typed. |
| `screen.py` | What the web page shows. The app draws nothing itself. |
| `cost_screen.py` | The Costs page: what was paid each month, and what it went to. |
| `todo_screen.py` | Late work and coming work, as Review shows them. |
| `checks.py` | What code works out for the chat: what is late, all about one thing, and what the work costs. |
| `costs.py` | What the work cost, and what the work ahead will come to. |
| `adviser.py` | The two agents for open questions, and the rule that answers without a model. |
| `asking.py` | Questions such as "What is late?", read by rules. |
| `score.py` | 31 made-up houses and 42 questions with a known answer, to measure the agents. |
| `command.py` | `redoubt house load`, `house first` and `house ask`. `load` uses the household that is there if it is for made-up data and has no house log, and makes one if there is none. |
| `pack.py` | All of the above, handed to the harness. |
| `pyproject.toml` | How Redoubt finds the app. |

## What to notice

- **The model writes nothing about your house in its own words, except where the page marks them as its own.** To say what to fix first, it picks a job or a repair by its id, such as `J3` or `R2`, and the checks that are the reason, such as `F1`. Code looks both up and refuses an id that isn't there.
- **Code checks the choice against the log.** The agent that decides what comes first doesn't get a job that isn't due and that nobody noted anything about since it was last done, and code refuses it if the agent names one. It can't say that nothing needs fixing while a job is late or a repair is open. It is told why once, and a second mistake ends its run.
- **The agent can't save anything.** Its last tool returns a proposal. The harness stores it and ends the run.
- **Notes are data.** Anyone in the house can type one, so one could hold an instruction. It could sway the choice, but nothing is saved without you. `tests/home_maintenance/` has a model that obeys such a note.
- **The agent has to earn its time.** `sample_app.py evals --suite house` scores it beside the fixed order. See [what was measured](../../docs/evals.md#what-to-fix-first-in-a-house).
- **Every step is in a trace.** `sample_app.py trace ID` shows it.

To write one of your own, follow [Build an app](../../docs/build-an-app.md).
