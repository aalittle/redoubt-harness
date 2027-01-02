"""The work list: everything there is to do in the house, in the order a person puts it in."""

from collections.abc import Callable, Sequence
from datetime import date, timedelta
from decimal import Decimal

from home_maintenance.deciding import (
    EDITED,
    NO_DAY,
    NOBODY,
    PLACED,
    PRIORITIES,
    REMOVED,
    REOPENED,
    UNSET,
    WHO,
    DoneForm,
    NewJobForm,
    NewNoteForm,
    NewWorkForm,
    add_fields,
    span_label,
    spans,
)
from home_maintenance.house import (
    JOBS,
    NOTICED,
    REPAIRS,
    RISKS,
    SOON,
    WORK,
    House,
    Job,
    Repair,
    day,
    id_of,
)
from home_maintenance.log import job_fields, note_fields
from redoubt.app import Reading, ReadingField, ToolResult
from redoubt.app.screens import (
    Adding,
    Answers,
    Grid,
    GridCell,
    GridColumn,
    GridGroup,
    GridRow,
    Question,
    ScreenView,
)

ABOUT = {
    "": "Choose one for each. The row then moves to its group.",
    "now": "It is unsafe, or it gets worse while it waits.",
    "soon": "Plan it for the next few months.",
    "minor": "Nothing bad happens if it waits.",
}
COLUMNS = [
    GridColumn(
        "name",
        "Work",
        "what needs doing",
        "One thing to do. It is a repair, which is done once, or work that comes back, such as"
        " changing a filter. Press its name to see and change the rest.",
    ),
    GridColumn(
        "group",
        "Priority",
        "how soon it matters",
        "You choose it, and no model does. Immediate: it is unsafe, or it gets worse while it"
        " waits. Soon: plan it for the next few months. Minor: nothing bad happens if it waits.",
    ),
    GridColumn(
        "do_by",
        "Do by",
        "latest day or season",
        "For a repair, you choose the month, season or year to have it done by. For work that"
        " comes back, it is worked out: the day it was last done, and how often it comes back.",
    ),
    GridColumn(
        "estimate_cents",
        "Estimate",
        "likely cost",
        "For a repair, what you think it will cost. For work that comes back, what it cost last"
        " time. Empty means that nobody knows, which is not the same as $0.",
        amount=True,
    ),
    GridColumn(
        "who",
        "Who does it",
        "you, or someone hired",
        "Whether you do it yourselves or hire someone.",
    ),
]
DONE_COLUMNS = [
    GridColumn("name", "Work", "what was done"),
    GridColumn("done_on", "Done on", "the day it was done"),
    GridColumn("cost_cents", "Cost", "what was paid", amount=True),
]
REPAIR, JOB = "repair", "job"


def whole(amount: Decimal) -> str:
    """$150, and $85.50 where there are cents."""
    return f"${amount:,.0f}" if amount == amount.to_integral_value() else f"${amount:,.2f}"


def _short_day(on: date) -> str:
    return f"{on:%b} {on.day}, {on.year}"


class WorkScreen:
    name = "work"
    title = "Work list"

    def __init__(self, run: Callable[[str], ToolResult], today: Callable[[], date]) -> None:
        self._run, self._today = run, today

    def run(self, sql: str) -> ToolResult:
        return self._run(sql)

    def rows(self, sql: str) -> ToolResult:
        return self._run(sql)

    def questions(self) -> Sequence[Question]:
        def ask(id: str, label: str, sql: str) -> Question:
            return Question(id, label, Reading((ReadingField("about", label, "fixed"),), sql))

        return [
            ask("jobs", "Work that comes back", JOBS),
            ask("work", "Work done", WORK),
            ask("repairs", "Repairs", REPAIRS),
            ask("noticed", "What was noticed", NOTICED),
        ]

    def draw(self, answers: Answers) -> ScreenView:
        by_sql = {q.reading.sql: answers[q.id] for q in self.questions()}
        if any(answer is None for answer in by_sql.values()):
            return ScreenView("The work list can't be read", "Try again in a moment.", [])
        house = House.read(lambda sql: by_sql[sql] or ToolResult({}), self._today())
        work = sorted((*house.open(), *house.jobs), key=lambda one: (one.rank, id_of(one)))
        now = [one for one in work if not _later(one, house.today)]
        return ScreenView(
            _headline(now), _under(now, house.today), [_to_do(work, house), _done(house)]
        )


def _later(one: Job | Repair, today: date) -> bool:
    """Work that comes back stands in the list from 30 days before it is due."""
    return isinstance(one, Job) and (late := one.late(today)) is not None and late < -SOON


def _cost(one: Job | Repair) -> Decimal | None:
    if isinstance(one, Repair):
        return one.estimate
    return one.costs[-1] if one.costs else None


def _sum(work: Sequence[Job | Repair]) -> tuple[Decimal, int]:
    """What is known, and how many have no cost."""
    costs = [_cost(one) for one in work]
    return sum((one for one in costs if one is not None), Decimal(0)), costs.count(None)


def _headline(work: Sequence[Job | Repair]) -> str:
    if not work:
        return "Nothing to do in the house now"
    return f"{len(work)} {'thing' if len(work) == 1 else 'things'} to do in the house"


def _under(work: Sequence[Job | Repair], today: date) -> str:
    if not work:
        return "You can add to it. Work that comes back shows 30 days before it is due."
    now = sum(one.priority == "now" for one in work)
    if now:
        many = "1 is" if now == 1 else f"{now} are"
        said = "All are immediate." if now == len(work) > 1 else f"{many} immediate."
    else:
        unset = all(not one.priority for one in work)
        said = "None has a priority yet." if unset else "None is immediate."
    late = sum(isinstance(one, Job) and (one.late(today) or 0) > 0 for one in work)
    if late:
        said += f" {late} {'is' if late == 1 else 'are'} late."
    total, none = _sum(work)
    if none == len(work):
        return f"{said} None has a cost yet."
    missing = f", and {none} more {'has' if none == 1 else 'have'} no cost yet" if none else ""
    return f"{said} All of it could cost about {whole(total)}{missing}."


def _group_sum(work: Sequence[Job | Repair]) -> str:
    total, none = _sum(work)
    left = f"{none} with no cost known"
    if not work or none == len(work):
        return left if work else ""
    return f"About {whole(total)}, and {left}" if none else f"About {whole(total)}"


def _to_do(work: Sequence[Job | Repair], house: House) -> Grid:
    groups: list[GridGroup] = []
    for priority, label in {"": UNSET, **PRIORITIES}.items():
        inside = [one for one in work if one.priority == priority]
        now = [one for one in inside if not _later(one, house.today)]
        groups.append(
            GridGroup(
                label,
                ABOUT[priority],
                _group_sum(now),
                _group_sum(inside),
                ("", "") if priority else ("has no priority yet", "have no priority yet"),
                waits=not priority,
            )
        )
    return Grid(
        "To be done",
        ("jobs", "work", "repairs", "noticed"),
        COLUMNS,
        [_row(one, house) for one in work],
        groups,
        none="Nothing is on the list yet.",
        find="Find work",
        kinds=((REPAIR, "Only repairs"), (JOB, "Only work that comes back")),
        every_kind="All work",
        later=(
            f"job is not due in the next {SOON} days.",
            f"jobs are not due in the next {SOON} days.",
        ),
        edits=EDITED,
        places=PLACED,
        ends=DoneForm.name,
        ends_label="Done",
        removes=REMOVED,
        removes_label="Remove it",
        adding=Adding("Add a repair", NewWorkForm.name, add_fields(), "Add the repair", ""),
        also=_also(house),
    )


def _also(house: House) -> list[Adding]:
    """Work that comes back, and a note. A note is no row: it stands with work about its thing."""
    job = Adding("Add work that comes back", NewJobForm.name, job_fields(), "Add the work", "")
    if not (items := house.items()):
        return [job]
    note = Adding(
        "Add a note",
        NewNoteForm.name,
        note_fields(items, house.today),
        "Add the note",
        "It is for something you noticed. The agent reads it when it picks what to do first.",
    )
    return [job, note]


def _with(options: Sequence[str], now: str) -> tuple[str, ...]:
    """What was chosen earlier stays a choice, such as a month that has passed."""
    return tuple(options) if now in options else (now, *options)


def _row(one: Job | Repair, house: House) -> GridRow:
    who = GridCell("who", WHO.get(one.who, NOBODY), edits=True, options=(NOBODY, *WHO.values()))
    by_whom = f" · {who.value}" if one.who else ""
    notes = [note for note in reversed(house.notes) if note.item == one.item]
    many = "" if not notes else ", 1 note" if len(notes) == 1 else f", {len(notes)} notes"
    said = [("What was noticed", f"{note.said} {day(note.on)}") for note in notes]
    cost = _cost(one)
    thing = GridCell("item", one.item, "Thing in the house", edits=True)
    more = GridCell("details", one.details, "More about it", edits=True, long=True)
    if isinstance(one, Repair):
        by = NO_DAY if one.do_by is None else span_label(one.span, one.do_by)
        passed = one.do_by is not None and one.do_by < house.today
        known = "" if cost is None else whole(cost)
        return GridRow(
            id_of(one),
            one.title,
            f"Repair{many}",
            PRIORITIES.get(one.priority, UNSET),
            [
                GridCell(
                    "do_by",
                    by,
                    note="This day has passed" if passed else "",
                    edits=True,
                    options=_with((NO_DAY, *spans(house.today)), by),
                ),
                GridCell("estimate_cents", known, edits=True, example="None"),
                who,
            ],
            [
                GridCell("name", one.name, "What is wrong", edits=True),
                thing,
                more,
                GridCell(
                    "noticed_on",
                    "" if one.noticed_on is None else day(one.noticed_on),
                    "Day you noticed it",
                    edits=True,
                    example="Not known",
                ),
            ],
            said,
            f"{by}{', which has passed' if passed else ''}"
            f" · {f'about {known}' if known else 'no estimate'}{by_whom}",
            REPAIR,
            removable=True,
            record=f"home.repairs, id {one.id}",
        )
    late = one.late(house.today)
    due = None if late is None else house.today - timedelta(days=late)
    when = one.when(house.today).removeprefix("due ")
    last = "Not known" if cost is None else whole(cost)
    came = "It was never done, as far as the log says."
    if due is not None:
        came = f"Last done on {day(one.done[-1])}. So it is due on {day(due)}."
    return GridRow(
        id_of(one),
        one.title,
        f"Every {one.every} days{many}",
        PRIORITIES.get(one.priority, UNSET),
        [
            GridCell("do_by", "Not known" if due is None else _short_day(due), note=when),
            GridCell("estimate_cents", last, note="last time" if one.done else ""),
            who,
        ],
        [
            GridCell("name", one.name, "What has to be done", edits=True),
            thing,
            more,
            GridCell("every_days", f"{one.every} days", "Comes back every", came, edits=True),
            GridCell(
                "risk",
                one.risk.capitalize(),
                "If it waits, the risk is",
                edits=True,
                options=tuple(risk.capitalize() for risk in RISKS),
            ),
        ],
        said,
        f"{when if due is None else f'{_short_day(due)}, {when}'}"
        f" · {'cost not known' if cost is None else f'{last} last time'}{by_whom}",
        JOB,
        later=_later(one, house.today),
        record=f"home.jobs, id {one.id}. In home.work it is job_id {one.id}",
    )


def _done(house: House) -> Grid:
    found: list[tuple[date | None, str, str, Decimal | None]] = [
        (one.fixed_on, id_of(one), one.title, one.cost) for one in house.repairs if one.fixed
    ]
    for job in house.jobs:
        for on, cost, id in zip(job.done, job.costs, job.work_ids, strict=True):
            found.append((on, f"W{id}", job.title, cost))
    found.sort(key=lambda each: (each[0] or date.min, int(each[1][1:])), reverse=True)
    return Grid(
        "Done",
        ("jobs", "work", "repairs"),
        DONE_COLUMNS,
        [
            GridRow(
                id,
                title,
                cells=[
                    GridCell(
                        "done_on",
                        "" if on is None else day(on),
                        edits=True,
                        example="Not known",
                    ),
                    GridCell(
                        "cost_cents",
                        "" if cost is None else whole(cost),
                        edits=True,
                        example="Not known",
                    ),
                ],
            )
            for on, id, title, cost in found
        ],
        none="Nothing is done yet.",
        find="Find work that is done",
        edits=EDITED,
        ends=REOPENED,
        ends_label="Not done",
    )
