# The parts of the page

An app says what is on its page, and the page draws it. The app sends no HTML and no script ([ADR 0028](adr/0028-packs-describe-screens.md)). The blocks are in `src/redoubt/surface/`, and an app imports them from `redoubt.app.screens`. [Build an app](build-an-app.md) uses the first few.

Redoubt Home uses every kind of block there is. There were more, and [ADR 0151](adr/0151-the-page-has-no-parts-for-one-subject.md) says why they are gone. The small **i** beside each part leads here.

## Questions from fixed checks

Found by fixed checks in code, and not by a model. Each is a question for you and may be nothing. The button beside one asks for the change that settles it.

A `Notices` block. Each answer is a form of the app. Redoubt Home asks about late work this way, in Review.

## Amounts, and how they changed

A `Figure` is one number, and a press on it lists the rows that it counts. A `Past` is one column for each month, or for any other step in time, with the numbers as text under it. A step can also have an amount under zero and a line across, such as hours planned across hours worked. `Bars` are a few wholes on one scale, each divided into parts that keep their color, and the Costs page has these 12 months beside the 12 before ([ADR 0185](adr/0185-two-amounts-on-a-column-and-bars.md)). `Filters` are lists that narrow all of it, and one can be a field to type in (`typed`), for an app with more records than a page shows. The Costs page of Redoubt Home has figures, a `Past` and `Filters`. A `Flow` is one amount that divides into parts, and those into theirs, as bands as thick as their amounts. The same page has one, over a list with the same amounts ([ADR 0172](adr/0172-a-drawing-of-how-an-amount-divides.md)). The app's `picked` gets what the lists are set to, and may only compare it with what the app knows. What was typed comes as one part of that, which `typed_in` reads. It is a person's own text, so an app looks for it and never runs it.

## What to do next

Fixed rules look at facts Redoubt has, in a fixed order. No model runs. Nobody has to do any of these, so they are not in the count. Hiding one saves nothing.

A `Suggestions` block, in the app's own fixed order, in `PackSurface.to_do`. Redoubt Home lists the work that is due next. `PackSurface.needs` says how much of Review counts as something that needs you.

## What an agent found

The model on this computer chooses which findings answer the question, and which checks to run. A check without the label "Chosen by the model" always runs. Code runs each check, writes every sentence and works out every amount. What no finding explains is always shown. It only reads.

An `Inquiry` block. The agent picks findings by their id, and code writes the sentences and works out the amounts.

## A first list to sort into

A first list to sort your data into. The model on this computer suggests it, and only you can save it. Saving adds the names. It sorts nothing by itself.

`PackSurface.starting`, for an app whose data has to be sorted into groups.

## How a file is read

Each question is about this one file. What the file says by itself is not asked. The rows are shown as they read so far, and nothing is saved until you press the button that adds them. Your answers are kept for the next file like it.

The app says what it could not read from the file, and the page asks only that.

## What waits in Review

What a rule or your earlier choices know is ready to sign for. What the model on this computer thinks is only a guess, and Review asks you about each one. A suggestion changes nothing until you approve it.

`PackSurface.queue`. A suggestion from a rule, from an earlier choice and from a model are marked apart.

## A list to put in order

A `Grid` holds rows that a person puts in groups and in order, and edits where they stand. The Work list of [Redoubt Home](../examples/home_maintenance/README.md) is one ([ADR 0160](adr/0160-a-person-orders-the-work.md)). The app gives the rows, the groups, what each column means, and a form for each kind of change. Two grids on one screen are two tabs.

- **A change is saved when you leave the field, or on the press.** It shows at once, and the message at the bottom has Undo. Each is approved as any other change is, so it is in the write log and in the trace ([ADR 0113](adr/0113-what-has-an-undo-saves-at-once.md)). Undo says so and does nothing if the row was changed since.
- **What can't be saved stays where you typed it**, with the reason under it. Escape gives back what was there.
- **Rows that wait for a choice come first.** One press puts a row in a group, and the keyboard goes to the next one.
- **To move a row,** drag its grip, or press the up and down arrow keys on it. Arrow presses that follow each other are saved as one change. An opened row has buttons for the same.
- **An opened row can have a button that takes it out for good** (`removes`), also with Undo.
- **On a narrow screen each row is a card**, with the rest behind its name.
- **Someone who may only look** sees the same rows as text. The server refuses their changes too.

## Adding a file

Reads one file. Rows already imported are skipped, so importing the same file twice is safe. The file stays on this computer.

`imports.py` keeps one record for each file, with its hash. The app reads the rows.
