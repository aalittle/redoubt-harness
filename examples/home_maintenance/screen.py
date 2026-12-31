"""What the app shows in the web page: the house, and the agent's answer. The harness draws it."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from pathlib import Path

from home_maintenance.adviser import CANNOT, Advice, Study, advise, by_rule
from home_maintenance.agent import (
    NONE_ON,
    QUESTION,
    Answer,
    fixed_order,
    look_at,
    nothing,
    traced_rules,
    unranked,
    with_agent,
)
from home_maintenance.asking import HouseReader
from home_maintenance.cost_screen import CostScreen
from home_maintenance.deciding import forms as deciding
from home_maintenance.drafting import ADDS, asked_to_add, draft, said_of
from home_maintenance.house import (
    JOBS,
    NOTICED,
    REPAIRS,
    WORK,
    House,
    Job,
    Look,
    Repair,
    day,
    dollars,
)
from home_maintenance.log import (
    DONE,
    FIXED,
    JOB,
    NOTE,
    REPAIR,
    FixedForm,
    JobForm,
    NoteForm,
    RepairForm,
    WorkForm,
    fixed_fields,
    job_fields,
    labels,
    note_fields,
    repair_fields,
    work_fields,
)
from home_maintenance.reminders import Connection
from home_maintenance.todo_screen import HouseNeeds, TodoScreen
from home_maintenance.work_screen import WorkScreen
from redoubt.app import (
    Caller,
    ModelProvider,
    PackSpec,
    Reading,
    ReadingField,
    ToolError,
    ToolResult,
    limited,
)
from redoubt.app.screens import (
    Adding,
    Answers,
    Block,
    Cause,
    ColumnName,
    Drafted,
    Fact,
    Found,
    Inquiry,
    Listing,
    LookedAt,
    Opens,
    Option,
    PackSurface,
    Paragraph,
    Question,
    Row,
    ScreenView,
    SurfaceError,
    Told,
    Wording,
)

FIRST = "first"  # the one thing there is to look into
ADD = "add"
NO_MODEL = "There is no model to ask on this computer, so the checks ran in a fixed order."
OPEN = "ask:"  # before a question in the person's own words
LONGEST_PICK = 300
GET_MODEL = "Settings says how to get one"
# What an answer's columns are called on the page.
COLUMNS = {
    "item": ColumnName("Item"),
    "job": ColumnName("Work"),
    "last_done": ColumnName("Last done"),
    "how_often": ColumnName("How often"),
    "when_due": ColumnName("When"),
    "done_on": ColumnName("Done on"),
    "cost": ColumnName("Cost", "$", adds=True),
    "repair": ColumnName("What is wrong"),
    "estimate": ColumnName("Estimate", "$", adds=True),
    "paid_on": ColumnName("Day"),
    "what": ColumnName("Work"),
    "status": ColumnName("Status"),
    "noticed_on": ColumnName("Noticed on"),
    "said": ColumnName("Note"),
}
# The rows behind the work that is listed, without the ids that code needs.
WORK_ROWS = "SELECT item, job, done_on, cost FROM home.work ORDER BY done_on DESC"
LATELY = 6  # the newest times that work was done
Run = Callable[[str], ToolResult]


@dataclass(frozen=True)
class Given:
    """What the harness gives for one look."""

    conn: Connection
    caller: Caller
    root: Path
    pack: PackSpec
    provider: ModelProvider | None
    master_key: bytes
    tell: Callable[[Sequence[LookedAt]], None]
    stopped: Callable[[], bool]


def _question(id: str, label: str, sql: str, rows_sql: str | None = None) -> Question:
    return Question(id, label, Reading((ReadingField("about", label, "fixed"),), sql), rows_sql)


class HouseScreen:
    """The page that opens first."""

    name = "house"
    title = "The house"

    def __init__(self, run: Run, today: Callable[[], date]) -> None:
        self._run, self._today = run, today

    def run(self, sql: str) -> ToolResult:
        return self._run(sql)

    def rows(self, sql: str) -> ToolResult:
        return self._run(sql)

    def questions(self) -> Sequence[Question]:
        return [
            _question("jobs", "Every job", JOBS),
            _question("work", "Work done", WORK, WORK_ROWS),
            _question("repairs", "Repairs", REPAIRS),
            _question("noticed", "What was noticed", NOTICED),
        ]

    def draw(self, answers: Answers) -> ScreenView:
        by_sql = {q.reading.sql: answers[q.id] for q in self.questions()}
        if any(answer is None for answer in by_sql.values()):
            return _only("The house log can't be read.", "Try again in a moment.")
        house = House.read(lambda sql: by_sql[sql] or ToolResult({}), self._today())
        if not house.jobs and not house.repairs:
            how = "To load the made-up house, run `redoubt house load` in the terminal."
            return _only("The house log is empty.", how)
        due = house.due()
        late = [one for one in due if house.lateness(one) > 0]
        still = house.open()
        planned = [
            one
            for one in (*house.jobs, *still)
            if one.remind_on is not None and one.remind_on >= house.today
        ]
        many = {0: "No work", 1: "One job"}.get(len(late), f"{len(late)} jobs")
        verb = "is" if len(late) < 2 else "are"
        headline = f"{many} {verb} late"
        title: list[str | Fact] = [Fact(many, "jobs"), f" {verb} late."]
        if still:
            count = "one repair" if len(still) == 1 else f"{len(still)} repairs"
            verb_open = "is" if len(still) == 1 else "are"
            headline = f"{headline}, and {count} {verb_open} open"
            title = [
                Fact(many, "jobs"),
                f" {verb} late, and ",
                Fact(count, "repairs"),
                f" {verb_open} open.",
            ]
        blocks = [
            Paragraph(title, title=True),
            Inquiry(
                QUESTION,
                Paragraph(
                    ["An agent reads the log, picks what to do first and proposes a reminder."]
                ),
                FIRST,
                "Find out",
            ),
            Listing(
                "Late, or due soon",
                [
                    Row(one.title, Decimal(max(house.lateness(one), 0)), one.when(house.today))
                    for one in due
                ],
                "jobs",
                "" if due else "Nothing is late or due soon.",
            ),
            Listing(
                "Repairs that are open",
                [Row(one.title, one.estimate or Decimal(0), one.priced()) for one in still],
                "repairs",
                "" if still else "None. You can add one under Add to the log.",
            ),
            Listing(
                "Reminders",
                [
                    Row(one.title, Decimal(0), day(one.remind_on))
                    for one in planned
                    if one.remind_on
                ],
                "jobs",
                "" if planned else "None yet. One is added when you approve it.",
            ),
            Listing(
                "What was noticed",
                [
                    Row(f"{note.item}: {note.said}", Decimal(0), day(note.on))
                    for note in reversed(house.notes)
                ],
                "noticed",
                "" if house.notes else "Nothing yet. You can add it under Add to the log.",
            ),
        ]
        return ScreenView(headline, "", blocks)


class AddScreen(HouseScreen):
    """Where a person adds to the log. It has a place of its own, one press from the first page."""

    name = ADD
    title = "Add to the log"

    def draw(self, answers: Answers) -> ScreenView:
        by_sql = {q.reading.sql: answers[q.id] for q in self.questions()}
        if any(answer is None for answer in by_sql.values()):
            return ScreenView("The house log can't be read", "Try again in a moment.", [])
        today = self._today()
        house = House.read(lambda sql: by_sql[sql] or ToolResult({}), today)
        if not house.jobs and not house.repairs:
            return ScreenView("There is nothing to add to yet", "The house log is empty.", [])
        still = labels([(one.id, one.title) for one in house.open()])
        done = [
            (on, one, cost)
            for one in house.jobs
            for on, cost in zip(one.done, one.costs, strict=True)
        ]
        done.sort(key=lambda each: each[0], reverse=True)
        waits = "It waits in To do until you approve it."
        blocks: list[Block] = [
            Adding(NoteForm.title, NOTE, note_fields(house.items(), today), "Add the note", waits),
            Adding(RepairForm.title, REPAIR, repair_fields(), "Add the repair", waits),
            Adding(JobForm.title, JOB, job_fields(), "Add the job", waits),
        ]
        if house.jobs:
            fields = work_fields([one.title for one in house.jobs], today)
            blocks.append(Adding(WorkForm.title, DONE, fields, "Add the work", waits))
        if still:
            fields = fixed_fields(still, today)
            blocks.append(Adding(FixedForm.title, FIXED, fields, "Mark it as fixed", waits))
        blocks.append(
            Listing(
                "Work done lately",
                [
                    Row(
                        f"{one.title}, {day(on)}",
                        cost or Decimal(0),
                        "cost not known" if cost is None else dollars(cost),
                    )
                    for on, one, cost in done[:LATELY]
                ],
                "work",
            )
        )
        return ScreenView(
            "What happened in the house?",
            "Find out counts what you add, once you approve it.",
            blocks,
        )


def _only(title: str, then: str) -> ScreenView:
    return ScreenView(title, "", [Paragraph([title], title=True), Paragraph([then])])


class HouseInquirer:
    title = "Home agent"
    about = (
        "Finds what to fix first in the house, and proposes a reminder that you approve or not."
        " It also answers open questions, from the house log and from what the model knows in"
        " general."
    )
    suite = "house"
    checks = (
        ("Costs", "What work cost, and what the work that is due will cost"),
        ("Notes", "What people noticed about one item"),
        ("Past work", "How often the work on one item was late"),
        ("Noticed again", "Items that people noticed something about more than once lately"),
    )

    def __init__(self, run: Run, today: Callable[[], date], reader: HouseReader) -> None:
        self._run, self._today, self._reader = run, today, reader

    def asks(self, pick: str) -> str | None:
        for start in (OPEN, ADDS):
            if pick.startswith(start) and len(pick) <= LONGEST_PICK:
                return pick.removeprefix(start) or None
        return QUESTION if pick == FIRST else None

    def ways(self, pick: str) -> Sequence[Option]:
        return []

    def opens(self, pick: str) -> Opens | None:
        return None

    def hears(self, text: str) -> str | None:
        plain = " ".join(text.lower().replace("?", " ").split())
        start = ("what should i ", "what should we ", "what do i ", "what should be ")
        end = ("fix first", "fixed first", "do first", "done first")
        if plain.startswith(start) and plain.endswith(end):
            return FIRST
        said = " ".join(text.split())
        if asked_to_add(text) is not None and len(ADDS + said) <= LONGEST_PICK:
            return ADDS + said
        pick = OPEN + said
        if len(plain.split()) < 3 or len(pick) > LONGEST_PICK:
            return None
        try:
            read = self._reader.read(text, {})
        except ToolError:
            return None  # the log can't be read, and asking the plain way says so
        return pick if read.sql is None else None

    def look_into(
        self,
        pick: str,
        conn: Connection,
        caller: Caller,
        trace_root: Path,
        pack: PackSpec,
        provider: ModelProvider | None,
        master_key: bytes,
        tell: Callable[[Sequence[LookedAt]], None],
        stopped: Callable[[], bool],
    ) -> Found | None:
        if pick.startswith(OPEN):
            run = Given(conn, caller, trace_root, pack, provider, master_key, tell, stopped)
            return self._advise(pick.removeprefix(OPEN), run)

        if pick.startswith(ADDS):
            return self._add(pick.removeprefix(ADDS), caller, trace_root)

        def look(chosen: bool) -> Look:
            try:
                one = look_at(self._run, self._today(), conn)
            except ToolError as error:
                raise SurfaceError(str(error)) from None
            one.tell = lambda: tell(_steps(one, chosen, one.given))
            return one

        # A proposal is part of the agent's answer, and only an owner may propose.
        if provider is None or caller.role != "owner":
            why = NO_MODEL if provider is None else "Only an owner can have a reminder proposed."
            traced = NONE_ON if provider is None else "only an owner can have a reminder proposed"
            return _found(fixed_order(look(False), conn, caller, trace_root, why=traced), why)
        tried = with_agent(
            look(True), conn, caller, trace_root, pack, provider, master_key, stopped=stopped
        )
        if not tried.unfinished:
            return _found(tried, " ".join(tried.notices))
        if stopped():
            return None
        why = f"The agent did not finish: {tried.unfinished}. The checks then ran in a fixed order."
        return _found(
            fixed_order(look(False), conn, caller, trace_root, instead_of=tried), why, tried
        )

    def _add(self, asked: str, caller: Caller, root: Path) -> Found:
        """The form for a job that somebody typed. Code reads the words, and no model is asked."""
        drafted = None
        try:
            with traced_rules(
                asked, "house_list", caller, root, "it asks to add work", False
            ) as run:
                if caller.role == "owner":
                    items = House.read(self._run, self._today()).items()
                    drafted = draft(asked_to_add(asked) or "", items)
                else:
                    run.declined = "only an owner can add work"
                run.check("draft_job", asked, lambda: said_of(drafted))
        except ToolError as error:
            raise SurfaceError(str(error)) from None
        return Found(
            run.id,
            "Add this to your list?" if drafted else "Only an owner can add work to the list",
            [],
            Cause("Nothing is on the list yet", Decimal(0), ""),
            [],
            False,
            "Code read this from your words.",
            drafts=() if drafted is None else (Drafted(replace(drafted, label=JobForm.title)),),
        )

    def _advise(self, question: str, on: Given) -> Found | None:
        def study(chosen: bool) -> Study:
            try:
                one = Study(House.read(self._run, self._today()))
            except ToolError as error:
                raise SurfaceError(str(error)) from None
            one.tell = lambda: on.tell(_steps(one, chosen, one.given))
            return one

        tried, why = None, f"There is no model to ask on this computer. {GET_MODEL}"
        if on.provider is not None:
            tried = advise(
                question,
                study(True),
                on.conn,
                on.caller,
                on.root,
                on.pack,
                on.provider,
                on.master_key,
                stopped=on.stopped,
            )
            if tried.limit is not None:
                return limited(tried.limit, tried.run_id, " ".join(tried.notices))
            if not tried.unfinished:
                return _advised(tried, " ".join(tried.notices))
            if on.stopped():
                return None
            why = f"The agent did not finish: {tried.unfinished}"
        advice = by_rule(question, study(False), on.caller, on.root, instead_of=tried, why=NONE_ON)
        why = " ".join([*advice.notices, why])
        if not advice.study.ended:
            return _unweighed(advice, f"{why}.", tried)
        return _advised(advice, f"{why}. A rule read the question.", tried)

    def suggests(self, pick: str) -> Sequence[str]:
        return []

    def follow(
        self,
        pick: str,
        about: Found,
        earlier: Sequence[Told],
        text: str,
        conn: Connection,
        caller: Caller,
        trace_root: Path,
        pack: PackSpec,
        provider: ModelProvider | None,
        master_key: bytes,
        stopped: Callable[[], bool],
    ) -> Told | None:
        raise SurfaceError("this sample app answers no follow-up questions. Try the Ask page")


def _steps(look: Look, chosen: bool, given: int = 0) -> list[LookedAt]:
    """`given`: how many of them code did before the agent chose any."""
    return [
        LookedAt(
            f"{one.check}: {one.item}" if one.item else one.check, one.said, chosen and at >= given
        )
        for at, one in enumerate(look.findings)
    ]


def _found(answer: Answer, note: str = "", tried: Answer | None = None) -> Found:
    look, job = answer.look, answer.look.chosen
    house, none = look.house, Decimal(0)
    headline, summary, causes = nothing(house).rstrip("."), "", list[Cause]()
    others = [one for one in house.due() if one != job and house.lateness(one) > 0]
    late = len(others) + (isinstance(job, Job) and house.lateness(job) > 0)
    sums = [("Late jobs", str(late))]
    if still := house.open():
        sums.append(("Open repairs", str(len(still))))
    if job is not None:
        headline = f"{job.title}, first"
        when = Cause(job.about(house.today), none, "")
        causes = [when, *(Cause(one.said, none, "", rows=one.rows) for one in look.because)]
        on = day(house.remind_on(job))
        sums.append(("Reminder", on))
        summary = f"A reminder for {on} waits in To do. It is saved only if you approve it."
        if answer.proposal is None:
            summary = "No reminder was proposed."
    if not answer.by_agent and (left := unranked(house)):
        summary = f"{summary} {left}".strip()
    return Found(
        answer.run_id,
        headline,
        causes,
        Cause(
            "Other late jobs", none, "", rows=[f"{o.title}, {o.when(house.today)}" for o in others]
        ),
        sums,
        answer.by_agent,
        "Code worked out every date from the house log.",
        note,
        tried=None if tried is None else tried.run_id,
        summary=summary,
    )


def _line(study: Study, job: Job | Repair) -> Cause:
    """One job or repair as a line, with how late it is where an amount would be."""
    return Cause(job.line(), Decimal(0), job.when(study.house.today))


def _unweighed(advice: Advice, note: str, tried: Advice | None) -> Found:
    """The facts, and no answer. The most late comes first, which is not what matters most."""
    study, none = advice.study, Decimal(0)
    if tried is not None:
        return _no_answer(advice, note, tried)
    return Found(
        advice.run_id,
        "This needs a model to weigh it, and none is on",
        [
            *(_line(study, job) for job in study.listed),
            *(Cause(f"{one.item}: {one.said}", none, day(one.on)) for one in study.notes),
        ],
        Cause("Not in this list: which of these matters most", none, ""),
        [],
        False,
        "Code listed what the house log says, late jobs first. It chose nothing.",
        note,
        summary="These are the facts that a model would weigh.",
    )


def _no_answer(advice: Advice, note: str, tried: Advice) -> Found:
    """The model was asked and has no answer. That is the answer, so the log is folded away."""
    study = advice.study
    today = study.house.today
    rows = [f"{job.title}, {job.when(today)}" for job in study.listed]
    rows += [f"{one.item}, {day(one.on)}: {one.said}" for one in study.notes]
    return Found(
        advice.run_id,
        "The model could not answer this",
        [],
        Cause("What the house log has about it, late jobs first", Decimal(0), "", rows=rows)
        if rows
        else Cause("The house log has nothing about it", Decimal(0), ""),
        [],
        False,
        "Code read this from the house log. It chose nothing.",
        note,
        tried=tried.run_id,
    )


def _left(study: Study) -> Cause:
    """What the answer does not cover. It is never an empty heading."""
    house, rows = study.house, study.left_out()
    if study.general.points:
        used = study.picked or study.facts
        said = "The rest is general knowledge" if used else "It names nothing from the house log"
        return Cause(said, Decimal(0), "", rows=rows)
    said = "Not in this answer" if rows else "These facts left nothing out"
    if study.picked:
        late = [
            f"{job.title}, {job.when(house.today)}"
            for job in house.due()
            if job not in study.picked and house.lateness(job) > 0
        ]
        if not rows:
            said = "Late, and not chosen" if late else "No other job is late"
        rows += late
        others = [one for one in house.open() if one not in study.picked]
        rows += [f"{one.title}, open" for one in others]
        if others and said != "Not in this answer":
            said = "Late or open, and not chosen"
    return Cause(said, Decimal(0), "", rows=rows)


def _advised(advice: Advice, note: str = "", tried: Advice | None = None) -> Found:
    """Every fact and amount is from code. The model's one sentence is marked as its own."""
    study, none = advice.study, Decimal(0)
    causes, sums = list[Cause](), list[tuple[str, str]]()
    headline = CANNOT
    if study.general.points:
        headline = study.short
        causes = [_line(study, job) for job in study.picked]
        causes += [Cause(one.said, none, "", rows=one.rows) for one in study.facts]
    elif study.picked:
        headline = study.picked[0].title
        causes = [Cause(study.picked[0].about(study.house.today), none, "")]
        causes += [_line(study, job) for job in study.picked[1:]]
        causes += [Cause(one.said, none, "", rows=one.rows) for one in study.facts]
    elif not study.cannot:
        first = study.facts[0]
        headline = first.said
        causes = [Cause(what, amount, dollars(amount)) for what, amount in first.parts]
        if causes:
            sums = [("In all", dollars(sum((one.size for one in causes), none)))]
        rest = study.facts[1:] if causes or not first.rows else study.facts
        causes += [Cause(one.said, none, "", rows=one.rows) for one in rest]
    if study.why:
        causes.append(Cause(study.why, none, "", guess=True))
    return Found(
        advice.run_id,
        headline,
        causes,
        _left(study),
        sums,
        advice.by_agent,
        "Code looked up every fact and added up every amount, from the house log.",
        note,
        tried=advice.before if tried is None else tried.run_id,
        general=study.general.points,
        drafts=[Drafted(one, at) for at, one in study.drafts.items()],
        missing=study.general.missing,
    )


def build_surface(run: Run, today: Callable[[], date], reader: HouseReader) -> PackSurface:
    return PackSurface(
        called="Redoubt Home",
        theme="pine",
        letter=HouseScreen(run, today),
        to_do=TodoScreen(run, today, ADD),
        needs=HouseNeeds(run, today),
        screens=[WorkScreen(run, today), AddScreen(run, today), CostScreen(run, today)],
        forms=[
            NoteForm(today),
            WorkForm(today),
            RepairForm(today),
            FixedForm(today),
            JobForm(today),
            *deciding(today),
        ],
        inquirer=HouseInquirer(run, today, reader),
        follow_ups=False,
        columns=COLUMNS,
        wording=Wording(
            guarded="reminder",
            ask="Ask about the house",
            guess="In its own words. Code did not check it.",
        ),
    )
