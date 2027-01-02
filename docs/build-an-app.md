# Build an app

This builds a small app on the harness, step by step: what you lent, and to whom. It takes five steps, and each one ends with something you can run. A test runs every step of this page, so what you read here works.

First run the [demo](../README.md#see-it-work) once. It makes the passwords and starts the database. You don't need a model until step 5, and that step is optional.

An app is a Python package that brings four things: tables, what it can read, what it can propose, and what its page shows. The harness does the rest: it runs queries as a role that can only read, holds each change until a person approves it, and records every step.

Make a folder `loans` **beside** the repository's folder, not in it. Run the commands from the repository.

## Step 1: tables

`loans/pyproject.toml` tells Redoubt that the app exists:

```toml
[project]
name = "loans"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["redoubt-harness>=0.8,<0.9"]

[project.entry-points."redoubt.packs"]
loans = "loans.pack:DB"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

# The files of this folder are the package `loans`.
[tool.hatch.build.targets.wheel]
include = ["*"]
[tool.hatch.build.targets.wheel.sources]
"" = "loans"
```

`loans/__init__.py` says which version of the harness's interface the app was written for. It imports nothing:

```python
"""What I lent, and to whom."""

REDOUBT_INTERFACE = 8
```

It is the same number as in `redoubt-harness>=0.8,<0.9` above. The package installer checks that one when you install, and Redoubt checks this one each time it starts.

`loans/migrations/0001_init.sql` has a table, and a view of it. Questions only ever see what is in the app's read schema, `loans`. The role that reads it, `redoubt_read_loans`, can do nothing else:

```sql
create table loan (
  id      uuid primary key,
  thing   text not null,
  person  text not null,
  lent_on date not null
);

create view loans.lent with (security_barrier = true) as
  select thing, person, lent_on from loan;
```

The harness makes the schemas and the grants. It runs this file with a login that owns this app's tables and nothing else, so a file that reads members' notes or another app's tables is refused. It also refuses functions. The one thing outside that you can point at is the `id` of `household` and `import_batch`, with `references`. This limits the SQL files only. An app's Python runs inside Redoubt with all of its rights, so install only an app whose author you trust.

`loans/pack.py` hands them to the harness:

```python
from pathlib import Path

from redoubt.app import PackDb

DB = PackDb(
    name="loans",
    migrations_dir=Path(__file__).parent / "migrations",
    read_role="redoubt_read_loans",
    read_schema="loans",
)
```

Call the role `redoubt_read_` and the app's name, so that no other app has it. Redoubt works out its password. The schema is what the app's queries say before each view, so keep it short. Two apps with the same role or schema can't be in one Redoubt.

Now make the database. It is called `redoubt_app_loans`, and it is apart from any other:

```bash
uv run python scripts/sample_app.py --app ../loans db setup
```

The last lines say what was done:

```text
applied loans/0001_init.sql
```

Every app needs a household, which says who may approve. This one is marked as made up:

```bash
uv run python scripts/sample_app.py --app ../loans household create "Loans" --owner Sam --made-up
```

## Step 2: a page

A screen names its questions. The harness runs them as the read role and hands the answers to `draw`, which returns blocks. The harness draws those. An app has no HTML.

`loans/reading.py` is how the app reads. The harness adds limits on time and size:

```python
from redoubt.app import ReadLogin, ToolResult, load_settings, read_only

ALL = "SELECT thing, person, lent_on FROM loans.lent ORDER BY lent_on, thing"


def run(sql: str) -> ToolResult:
    """As the role that can only read the views."""
    return read_only(ReadLogin(load_settings(), "redoubt_read_loans"), sql)
```

`loans/screen.py`:

```python
from collections.abc import Sequence
from decimal import Decimal

from loans.reading import ALL, run
from redoubt.app import Reading, ReadingField, ToolResult
from redoubt.app.screens import (
    Answers,
    Listing,
    Question,
    Row,
    ScreenView,
)


class LoansScreen:
    name = "loans"
    title = "Loans"

    def questions(self) -> Sequence[Question]:
        reading = Reading((ReadingField("about", "every loan", "fixed"),), ALL)
        return [Question("loans", "Every loan", reading)]

    def draw(self, answers: Answers) -> ScreenView:
        answer = answers["loans"]
        if answer is None or answer.table is None:
            return ScreenView("The loans can't be read", "", [])
        loans = answer.table.rows
        title = "1 thing lent" if len(loans) == 1 else f"{len(loans)} things lent"
        rows = [Row(f"{thing}: {person}", Decimal(0), day or "") for thing, person, day in loans]
        return ScreenView(title, "", [Listing("Who has what", rows, "loans")])

    def run(self, sql: str) -> ToolResult:
        return run(sql)

    def rows(self, sql: str) -> ToolResult:
        return run(sql)
```

Replace `loans/pack.py`. `build` gives the harness what the app can do:

```python
from pathlib import Path

from loans.screen import LoansScreen
from redoubt.app import PackDb, PackSpec
from redoubt.app.screens import PackSurface


def build() -> PackSpec:
    return PackSpec(
        name="loans",
        read_schema="loans",
        surface=PackSurface(screens=[LoansScreen()]),
    )


DB = PackDb(
    name="loans",
    migrations_dir=Path(__file__).parent / "migrations",
    read_role="redoubt_read_loans",
    read_schema="loans",
    build=build,
)
```

Open the page:

```bash
uv run python scripts/sample_app.py --app ../loans web
```

Open the link it prints, and choose **Loans**. It says "0 things lent". Ctrl-C stops the page.

## Step 3: a change that a person approves

An app never writes on its own. It describes a change, and the harness holds it until an owner approves. Only then does `apply` run.

`loans/lending.py`:

```python
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from redoubt.app import ApplyContext, Change, ProposalKind
from redoubt.app.screens import Draft, FormField


class Lend(BaseModel):
    """What is stored with the proposal, and shown to the person who decides."""

    model_config = ConfigDict(extra="forbid")

    thing: str = Field(min_length=1, max_length=80, description="What was lent")
    person: str = Field(min_length=1, max_length=80, description="Who has it")


def apply(conn: Any, context: ApplyContext, loan: Lend) -> Sequence[Change]:
    values = (context.proposal_id, loan.thing, loan.person, date.today())
    conn.execute("insert into loan (id, thing, person, lent_on) values (%s, %s, %s, %s)", values)
    return [Change("loan", str(context.proposal_id), None, loan.model_dump())]


LEND = ProposalKind("lend", Lend, "household", apply)


FIELDS = (FormField("thing", "What"), FormField("person", "To whom"))


class LendForm:
    """The fields on the page. A form makes a proposal too. It never writes."""

    name = "lend"
    title = "Lend something"

    def fields(self, conn: Any) -> Sequence[FormField]:
        return FIELDS

    def draft(self, conn: Any, values: Mapping[str, str]) -> Draft:
        return Draft("lend", dict(values), affected_rows=1)
```

`apply` returns what it changed. The harness compares that with `affected_rows`, which was on the card, and undoes everything if they differ.

Put the form on the page. In `loans/screen.py`, add these imports and replace `draw`:

```python
from loans.lending import FIELDS
from redoubt.app.screens import Adding


    def draw(self, answers: Answers) -> ScreenView:
        answer = answers["loans"]
        if answer is None or answer.table is None:
            return ScreenView("The loans can't be read", "", [])
        loans = answer.table.rows
        title = "1 thing lent" if len(loans) == 1 else f"{len(loans)} things lent"
        rows = [Row(f"{thing}: {person}", Decimal(0), day or "") for thing, person, day in loans]
        add = Adding("Lend something", "lend", FIELDS, "Lend it", "You approve it in Review.")
        return ScreenView(title, "", [Listing("Who has what", rows, "loans"), add])
```

In `loans/pack.py`, add this import and replace `build`:

```python
from loans.lending import LEND, LendForm


def build() -> PackSpec:
    return PackSpec(
        name="loans",
        read_schema="loans",
        proposal_kinds=[LEND],
        surface=PackSurface(screens=[LoansScreen()], forms=[LendForm()]),
    )
```

Open the page again:

```bash
uv run python scripts/sample_app.py --app ../loans web
```

Lend the ladder to Ben. It isn't in the list yet: it waits in **Review** until you approve it there.

You can also decide in the terminal. This lists what waits, and `approve` with an id saves it:

```bash
uv run python scripts/sample_app.py --app ../loans proposals
```

## Step 4: what it answers

Before you write an agent, write down the questions that people will ask, and sort them. It tells you what to build, and whether you need a model at all.

| The question | Its kind | What answers it |
|---|---|---|
| "What does Ben have?" The records have the answer | `LookUp` | Code. No model |
| "Who should I ask first?" The facts are there, and have to be weighed | `Judge` | A model, with facts that code looked up |
| "How do I ask for something back?" It is not about the records | `Advise` | A model, from what it knows in general. The page labels it so |
| "Note that Ana has the drill" It changes something | `Act` | A proposal, which a person approves |
| "When will I get it back?" The app can't know | `Limit` | Nobody. The app says why, and offers a question that it can answer |

If they are all lookups, stop there: the app needs no model. This one starts with lookups and one limit.

`loans/purpose.py` tells the harness. The page shows the examples under **Ask**, "What can you do?" is answered from it, and a limit is refused with its reason:

```python
from collections.abc import Mapping

from loans.reading import run
from redoubt.app import Limit, LookUp, Purpose


def names() -> Mapping[str, str]:
    """Somebody in the records, for the example."""
    table = run("SELECT min(person) FROM loans.lent").table
    return {"person": (table.rows[0][0] if table else None) or ""}


PURPOSE = Purpose(
    description="Keeps track of what you lent, and to whom.",
    answers=[LookUp(by="loan_reader", examples=["What is lent?", "What does {person} have?"])],
    limits=[
        Limit(
            question="When will I get it back?",
            why="The list has the day that something was lent, and no day that it is due.",
            instead="What is lent?",
            also=["When is it due?"],
        )
    ],
    names=names,
)
```

A purpose gives nobody any access. It says what the app does, and the next part does it.

A reader turns a question into a query. It is plain code, and no model is needed. The harness shows how the question was read, and a person can correct it.

Decline what you can't read. A reader that guesses gives a full answer to another question, and it looks right. This one reads two sentences, and says so for any other. It also doubles each `'` in a name, because the name goes into the query.

`loans/asking.py`:

```python
import re
from collections.abc import Mapping

from loans.reading import ALL, run
from redoubt.app import (
    AgentSpec,
    CorrectionError,
    Reading,
    ReadingField,
    ToolResult,
)


class LoanReader:
    def fields(self) -> Mapping[str, str]:
        return {"person": "a name, or anyone"}

    def read(self, question: str, corrections: Mapping[str, str]) -> Reading:
        table = run("SELECT DISTINCT person FROM loans.lent").table
        people = {(row[0] or "").lower(): row[0] or "" for row in table.rows} if table else {}
        people["anyone"] = "anyone"
        asked = question.strip().rstrip("?").strip()
        named = re.fullmatch(r"what does (.+) have", asked, re.IGNORECASE)
        source = "question"
        if "person" in corrections:
            name, source = corrections["person"], "correction"
            if name.lower() not in people:
                raise CorrectionError(f"nothing was lent to {name}")
        elif named:
            name = named[1]
        elif asked.lower() == "what is lent":
            name = "anyone"
        else:
            unread = ReadingField("person", "not read", "default")
            return Reading((unread,), None, ("Ask: What is lent? Or: What does Ben have?",))
        person = people.get(name.lower())
        if person is None:
            unknown = ReadingField("person", name, source)
            return Reading((unknown,), None, (f"Nothing was lent to {name}.",))
        quoted = person.replace("'", "''")
        where = "" if person == "anyone" else f" WHERE person = '{quoted}'"
        sql = ALL.replace(" ORDER", f"{where} ORDER")
        return Reading((ReadingField("person", person, source),), sql)

    def run(self, sql: str) -> ToolResult:
        return run(sql)


ANSWERS = AgentSpec(
    name="loan_reader",
    pack="loans",
    description="Says who has what.",
    instructions="You answer questions about what was lent.",
    tools=frozenset(),
    reader=LoanReader(),
)
```

An agent has instructions, tools, and a reader if it answers questions. In `loans/pack.py`, add these imports and replace `build`:

```python
from loans.asking import ANSWERS
from loans.purpose import PURPOSE


def build() -> PackSpec:
    return PackSpec(
        name="loans",
        read_schema="loans",
        purpose=PURPOSE,
        proposal_kinds=[LEND],
        agents=[ANSWERS],
        surface=PackSurface(screens=[LoansScreen()], forms=[LendForm()]),
    )
```

Now see whether the app does what it says. This tries each example and each better question, and no model runs. It needs a loan in the records, so approve one first:

```bash
uv run python scripts/sample_app.py --app ../loans purpose
```

```text
loans: each question goes where its purpose says
```

Run it again after each change to the reader. If an example stops working, it names it. It can't say whether an answer is right.

Ask:

```bash
uv run python scripts/sample_app.py --app ../loans ask "What does Ben have?"
```

The answer comes with how the question was read, and with the query:

```text
SELECT thing, person, lent_on FROM loans.lent WHERE person = 'Ben' ORDER BY lent_on, thing
```

It ends with the id of its trace. `trace` and that id show every step.

And ask what it can't know:

```bash
uv run python scripts/sample_app.py --app ../loans ask "When is it due?"
```

```text
The list has the day that something was lent, and no day that it is due.
```

## Step 5: an agent that uses a tool

This step needs a local model: [one of the two that Redoubt runs itself](../README.md#add-a-local-model), or [one you already run](runbook.md#use-another-model).

A tool has an effect. `read` returns data. `propose_write` returns a `Proposal`, which waits like the one from your form. The model gets no tool that writes, whatever it is told.

`loans/agent.py`:

```python
from loans.lending import Lend
from redoubt.app import AgentSpec, Proposal, Tool, ToolContext


def lend(context: ToolContext, loan: Lend) -> Proposal:
    return Proposal("lend", loan.model_dump(), "You said that this was lent.", affected_rows=1)


LEND_TOOL = Tool(
    name="lend",
    description="Note that something was lent to somebody. A person approves it or not.",
    args_model=Lend,
    effect="propose_write",
    scope="household",
    roles=frozenset({"owner"}),
    handler=lend,
)

LENDER = AgentSpec(
    name="lender",
    pack="loans",
    description="Notes what you lent.",
    instructions="When the person says that something was lent, call the tool lend.",
    tools=frozenset({"lend"}),
)
```

In `loans/pack.py`, add this import, and give `build` the tool and the agent:

```python
from loans.agent import LEND_TOOL, LENDER


def build() -> PackSpec:
    return PackSpec(
        name="loans",
        read_schema="loans",
        purpose=PURPOSE,
        tools=[LEND_TOOL],
        proposal_kinds=[LEND],
        agents=[ANSWERS, LENDER],
        surface=PackSurface(screens=[LoansScreen()], forms=[LendForm()]),
    )
```

Tell it something:

```bash
uv run python scripts/sample_app.py --app ../loans ask --agent lender "I gave Ana the drill"
```

It proposes the loan, and nothing is saved until you approve.

## What is and isn't tested

A test follows this page in a new folder: it writes each file, runs each command and compares what it says. Another builds the finished app with `scripts/sample_app.py`, and asks it a question. Three things are done in another way:

- The commands run inside the test, without the script. Only the finished app is installed as you would install it.
- The pages of steps 2 and 3 are asked for without a browser.
- In step 5 a scripted reply stands in for the model, so nothing here shows how well a real model does it.

## Give it to somebody

Build one file with `uv build --wheel ../loans`, and give them that. It is in `loans/dist/`. They run `redoubt app add` with it, which asks them first, because an app can do everything that they can. A newer version is added the same way and keeps the data. An app can't bring other packages, only what Redoubt has already ([ADR 0146](adr/0146-add-and-remove-an-app.md)).

## Where to go next

- [Redoubt Home, the sample app,](../examples/home_maintenance/README.md) has an agent that chooses between several checks, a fixed order for when there is no model, and a score.
- [The interface](../src/redoubt/app/__init__.py) is everything an app may import, with [the blocks a page can have](../src/redoubt/app/screens.py) and [what a score needs](../src/redoubt/app/evals.py). Any other module can change without notice.
- When some questions need weighing or advice, add `Judge` and `Advise` to the purpose. [The sample app's](../examples/home_maintenance/purpose.py) has all four kinds.
- Say what your app got wrong. A score with the misses in it is worth more than a demo: see [what Redoubt measured](evals.md).
- To take the app away: delete its folder, `~/.redoubt/app_loans/` and the database `redoubt_app_loans`.
