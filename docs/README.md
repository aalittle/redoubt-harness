# Redoubt docs

To build something, start with [Build an app](build-an-app.md). To understand the harness, read the architecture, then the technical design.

| Doc | What it is |
|---|---|
| [build-an-app.md](build-an-app.md) | For app authors: a small app in five steps, which a test follows |
| [architecture.md](architecture.md) | Processes, trust boundaries, package layout |
| [technical-design.md](technical-design.md) | Schema, agent loop, providers, tokens, isolation, memory, trace, evals |
| [page.md](page.md) | The parts of the page that an app can use, and what each promises the reader |
| [runbook.md](runbook.md) | Start it, back it up, add and remove apps, choose a model, and what to do when something goes wrong |
| [privacy.md](privacy.md) | What stays on your computer, what could send data out, and what Redoubt doesn't protect you from |
| [evals.md](evals.md) | What was measured |
| [pull-request-reviews.md](pull-request-reviews.md) | How Claude reviews each pull request, how to answer it, and what keeps its token safe |
| [website.md](website.md) | The public website in `site/`: how to change it, and how it is published |
| [security-scan.md](security-scan.md) | What seven scanning tools found on December 31, 2026, and what they can't show |
| [design/](design/README.md) | How the page looks: colors, parts and what they do |
| [spikes/open-chat.md](spikes/open-chat.md) | A chat where the model leads, scored on 50 questions next to Ask |
| [spikes/split-special-tokens.md](spikes/split-special-tokens.md) | Why `split_special_tokens=True` does not replace escaping |
| [spikes/postgres-without-docker.md](spikes/postgres-without-docker.md) | Postgres without Docker: four builds measured, which security tests pass, and what is lost |
| [spikes/mac-app.md](spikes/mac-app.md) | Redoubt inside a Mac app: the database, the model and generated Python in a signed app |

## Architecture decision records

One file for each decision, in [`adr/`](adr/). The file's name says what was decided, and the line under its title says whether it still holds: `accepted`, `replaced by` another record, or `proposed`, which means that nothing is built for it. Merging a pull request accepts the record in it, so a new record says `accepted`.

The harness was built together with an app for household finance, which is not in this repository. So some records take their examples from purchases and categories. The numbers have gaps, because the records about that app are not here. A number such as #40 is an issue from that time.

### Records that are not here

The records in `adr/` name these, which were about that app. This is what each one decided.

| Number | What it decided |
|---|---|
| 0013 | Import pairs only transfers that say so, and never mixes real and synthetic data |
| 0032 | Where a month could finish is a range from past months |
| 0033 | Two checks in code flag odd charges, and a flag is a question |
| 0034 | One purchase can be left out of every total, and each total says so |
| 0036 | Filing a store and adding its rule is one approval |
| 0039 | The page asks the local model, a few stores at a time |
| 0044 | Explaining a month is subtraction, and says what differed |
| 0047 | One signature covers what the person settled, and never an unchecked guess |
| 0049 | Ask what money in is, and count none of it before the answer |
| 0051 | The first list of categories is made on the page |
| 0055 | Ask by changing the words of a sentence |
| 0056 | A guess is in pencil until a person confirms it |
| 0058 | Taking a signature back is one approval that follows the write log |
| 0059 | The letter holds everything the screens did |
| 0068 | Accounts and categories have a page each, and old names still work |
| 0072 | A change to transactions can be typed, and is checked as lists before it is saved |
| 0075 | Many categories are merged in one approval, after a backup, and one undo returns them |
| 0081 | A household can save a plan for a year, and sets every amount in it |
| 0085 | The agent picks the checks and the findings, and code does the sums |
| 0090 | Fixed rules say what to do today |
| 0106 | Net worth is typed once a year, as a step of Year in review |
| 0114 | To do asks one question at a time, and each answer is saved |
| 0116 | An amount opens where it stands |
| 0117 | Overview answers, and stops |
| 0120 | Everything about a purchase is on the purchase |
| 0131 | A file is added in numbered questions, and every file is seen before it goes in |
| 0133 | A bank file can be taken out again |
| 0139 | Every file lists what is new before it is added |
