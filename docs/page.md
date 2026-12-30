# The parts of the page

An app says what is on its page, and the page draws it. The app sends no HTML and no script ([ADR 0028](adr/0028-packs-describe-screens.md)). The blocks are in `src/redoubt/surface/`, and an app imports them from `redoubt.app.screens`. [Build an app](build-an-app.md) uses the first few.

Redoubt Home uses only some of these. The others were made for a larger app, which is not in this repository. The small **i** beside each part leads here.

## The total so far

The total so far, beside earlier ones at the same point. The dashed lines add the least and the most that an earlier one still added from there. Drag to look back.

`Buildup` in `surface/figures.py`. The app gives this period's running total and the earlier ones, and code adds them up. No model runs.

## Where it went

Each band is as thick as its amount. The list under it has every amount, and the rows behind it.

A `Flow` block. The app gives each amount and the question it came from, so pressing a band opens its rows.

## A plan that people set

You set every amount, and the page only adds up. Nothing is saved until you confirm it.

A `Planning` block. The form it names makes one proposal of every amount.

## What was typed for a year

You type every amount. Redoubt adds them up, looks nothing up, and can't tell whether one is right. Nothing is saved until you confirm it.

A `Balance` block. The app compares two years, and the page only chooses which form of the difference to show.

## What stands out

Found by fixed rules in code, and not by a model. Each says what was, and never what to do. Show me opens the step that has it.

A `Findings` block. The app states the rule beside each one.

## Questions from fixed checks

Found by fixed checks in code, and not by a model. Each is a question for you and may be nothing. Marking one as expected waits for approval, and then it stays quiet.

A `Notices` block. Each answer is a form of the app.

## A question only you can answer

Something the file does not say and only you know. Pressing an answer makes that change at once, as an approval, and it is in the record. Nothing is counted either way before that.

An `Asking` block. It lists every answer it can have. The press proposes that answer and approves it, so it is in the trace and the write log.

## A list of rows

Where an answer can be pressed, choosing another one saves it at once, and Undo takes it back. A dashed line marks a guess, which is saved nowhere until you choose it. To change many rows, tick them and choose what to do with them. You then see each row that would change and what it does to the total. Nothing of that is saved until you confirm, and then all of it is saved or none.

A `Sheet` block. A change to one row is approved on the press, if its form names a way back. A change to many rows is shown first.

## A list to fill in

A list to fill in. Nothing changes while you do. Checking it shows what each merge would do. When you confirm, a backup is saved to a file first, and then all of the list is saved or none. The newest merge can be undone.

A `Merging` block. One proposal holds the whole list.

## One field that finds and changes

What you type is looked for in every row, on every date. Words that ask for a change open it for you to check: fixed rules turn them into lists, and a word they don't know is never skipped. No model runs, and typing changes nothing.

A `Typing` block. The app reads the words in code, and says which one it did not understand.

## A change to look over

The lists say what was understood, and code finds the rows from them. Only the ticked ones change, all of them or none, when you press Save. Undo then takes the whole change back.

A `Check` block. It names every row that would change.

## What to do next

Fixed rules look at facts Redoubt has, in a fixed order. No model runs. Nobody has to do any of these, so they are not in the count. Hiding one saves nothing.

An app's own fixed order, in `PackSurface.to_do`.

## What an agent found

The model on this computer chooses which findings answer the question, and which checks to run. The ones marked only Calculated always run. Code runs each check, writes every sentence and works out every amount. What no finding explains is always shown. It only reads.

An `Inquiry` block. The agent picks findings by their id, and code writes the sentences and works out the amounts.

## One line of a table, explained

Code runs five checks on one line, over the last twelve full months. The model on this computer chooses which findings to show, and can say that some rare rows belong together. Code works out every amount. Every row counts once, and what no finding names is shown too. It only reads.

The same, for one line over the last twelve full months.

## A first list to sort into

A first list to sort your data into. The model on this computer suggests it, and only you can save it. Saving adds the names. It sorts nothing by itself.

`PackSurface.starting`, for an app whose data has to be sorted into groups.

## How a file is read

Each question is about this one file. What the file says by itself is not asked. The rows are shown as they read so far, and nothing is saved until you press the button that adds them. Your answers are kept for the next file like it.

The app says what it could not read from the file, and the page asks only that.

## What waits in To do

What a rule or your earlier choices know is ready to sign for. What the model on this computer thinks is only a guess, and To do asks you about each one. A suggestion changes nothing until you approve it.

`PackSurface.queue`. A suggestion from a rule, from an earlier choice and from a model are marked apart.

## Adding a file

Reads one file. Rows already imported are skipped, so importing the same file twice is safe. The file stays on this computer.

`imports.py` keeps one record for each file, with its hash. The app reads the rows.
