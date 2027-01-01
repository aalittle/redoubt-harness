"""The page of costs: what the house cost, month by month, and what that went to."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from urllib.parse import quote

from home_maintenance.asking import quoted
from home_maintenance.house import day, dollars
from redoubt.app import Reading, ReadingField, ToolError, ToolResult
from redoubt.app.screens import (
    Answers,
    Bar,
    Bars,
    Block,
    Branch,
    Figure,
    Filters,
    Flow,
    Listing,
    Option,
    Past,
    Question,
    Row,
    ScreenView,
    Step,
    Word,
)

COSTS = "costs"
ALL = "all"
SHOWN_THINGS, SHOWN_JOBS = 7, 4  # parts of the drawing, with the small ones together as the last
MONTHS = 12  # columns, with this month as the last
ITEMS = "SELECT item FROM home.jobs UNION SELECT item FROM home.repairs ORDER BY item"
# Work that comes back and repairs are both paid for, so they are one list here.
PAID = (
    "SELECT paid_on, what, cost FROM ("
    "SELECT item, done_on AS paid_on, item || ': ' || job AS what, cost FROM home.work"
    " UNION ALL SELECT item, fixed_on, item || ': ' || repair, cost FROM home.repairs WHERE fixed"
    ") AS paid WHERE paid_on >= DATE '{first}' AND paid_on < DATE '{end}'{only}"
    " ORDER BY paid_on DESC, what"
)
OPEN = (
    "SELECT item, repair, estimate FROM home.repairs"
    " WHERE NOT fixed AND estimate IS NOT NULL{only} ORDER BY estimate DESC, id"
)


@dataclass(frozen=True)
class Paid:
    on: date
    what: str
    cost: Decimal | None  # None: nobody said


def month(on: date, later: int = 0) -> date:
    """The first day of a month, so many months later than the one of `on`."""
    at = on.year * 12 + on.month - 1 + later
    return date(at // 12, at % 12 + 1, 1)


def as_pick(item: str) -> str:
    """A thing's name as the page sends it back. The page puts a full stop between its lists."""
    return "one-" + quote(item, safe="").replace(".", "%2E")


def _rows(answer: ToolResult | None) -> Sequence[Sequence[str | None]]:
    return () if answer is None or answer.table is None else answer.table.rows


def _total(paid: Sequence[Paid]) -> Decimal:
    return sum((one.cost for one in paid if one.cost is not None), Decimal(0))


def _paid(answer: ToolResult | None) -> list[Paid]:
    return [
        Paid(date.fromisoformat(on or ""), what or "", None if cost is None else Decimal(cost))
        for on, what, cost in _rows(answer)
    ]


def _figure(label: str, paid: Sequence[Paid], question: str) -> Figure:
    """A cost that nobody wrote down is never $0.00."""
    missing = sum(one.cost is None for one in paid)
    if not paid:
        return Figure(label, "Nothing", question, "No work was done.")
    many = "1 time" if len(paid) == 1 else f"{len(paid)} times"
    if missing == len(paid):
        return Figure(label, "Not known", question, f"Work was done {many}, with no cost.")
    without = f", {missing} of them with no cost in the log" if missing else ""
    return Figure(label, dollars(_total(paid)), question, f"Work was done {many}{without}.")


class CostScreen:
    """What was paid, for the whole house or for one thing in it."""

    name = COSTS
    title = "Costs"

    def __init__(
        self, run: Callable[[str], ToolResult], today: Callable[[], date], item: str | None = None
    ) -> None:
        self._run, self._today, self._item = run, today, item

    def run(self, sql: str) -> ToolResult:
        return self._run(sql)

    def rows(self, sql: str) -> ToolResult:
        return self._run(sql)

    def picked(self, pick: str) -> "CostScreen | None":
        """`pick` comes from the browser, so it is only compared with the things in the log."""
        if pick == ALL:
            return CostScreen(self._run, self._today)
        try:
            items = [row[0] or "" for row in _rows(self._run(ITEMS))]
        except ToolError:
            return None
        found = next((item for item in items if as_pick(item) == pick), None)
        return None if found is None else CostScreen(self._run, self._today, found)

    def questions(self) -> Sequence[Question]:
        start = month(self._today(), 1 - MONTHS)
        only = "" if self._item is None else f" AND item = {quoted(self._item)}"
        about = self._item or "everything in the house"

        def paid(id: str, label: str, first: date, end: date) -> Question:
            fields = (
                ReadingField("about", about, "fixed"),
                ReadingField("from", day(first), "fixed"),
                ReadingField("before", day(end), "fixed"),
            )
            sql = PAID.format(first=first, end=end, only=only)
            # As `rows_sql` too, so that the rows behind the number are added up under them.
            return Question(id, label, Reading(fields, sql), sql)

        def plain(id: str, label: str, sql: str) -> Question:
            return Question(id, label, Reading((ReadingField("about", about, "fixed"),), sql), sql)

        now = month(self._today(), 1)
        return [
            paid("since", f"Paid since {start:%B %Y}", start, now),
            paid("before", "Paid in the 12 months before that", month(start, -12), start),
            plain("open", "Estimates of open repairs", OPEN.format(only=only)),
            plain("items", "Things in the log", ITEMS),
        ]

    def draw(self, answers: Answers) -> ScreenView:
        if any(answers[one.id] is None for one in self.questions()):
            return ScreenView("The house log can't be read", "Try again in a moment.", [])
        items = [row[0] or "" for row in _rows(answers["items"])]
        if not items:
            return ScreenView("There are no costs yet", "The house log is empty.", [])
        today = self._today()
        start = month(today, 1 - MONTHS)
        paid = _paid(answers["since"])
        options = [Option(ALL, "Everything"), *(Option(as_pick(one), one) for one in items)]
        chosen = ALL if self._item is None else as_pick(self._item)
        blocks: list[Block] = [
            Filters([Word("Show", options, chosen)]),
            _figure(f"Since {start:%B %Y}", paid, "since"),
            _figure("The 12 months before that", _paid(answers["before"]), "before"),
        ]
        if repairs := _rows(answers["open"]):
            total = sum((Decimal(row[2] or 0) for row in repairs), Decimal(0))
            many = "1 repair is" if len(repairs) == 1 else f"{len(repairs)} repairs are"
            note = f"{many} open and has an estimate."
            if len(repairs) > 1:
                note = f"{many} open and have an estimate."
            blocks.append(Figure("Still to repair, about", dollars(total), "open", note))
        if any(one.cost for one in paid):
            blocks.append(_months(paid, start))
            if (
                self._item is None
                and (flow := divided(paid, items, f"Paid since {start:%B %Y}")) is not None
            ):
                blocks.append(flow)
            if self._item is None and (
                bars := beside_before(paid, _paid(answers["before"]), items, f"Since {start:%B %Y}")
            ):
                blocks.append(bars)
            blocks.append(_parts(paid))
        return ScreenView(
            f"What the {'house' if self._item is None else self._item.lower()} cost",
            "Added up from the work and repairs in the log.",
            blocks,
            limits=["Not counted: a cost that nobody wrote down, or a repair with no day."],
        )


def _months(paid: Sequence[Paid], start: date) -> Past:
    steps: list[Step] = []
    for at in range(MONTHS):
        first = month(start, at)
        size = _total([one for one in paid if month(one.on) == first])
        last = at == MONTHS - 1
        over = f"${size:,.0f}" if size else ""
        name = f"{first:%B %Y}"
        steps.append(Step(name, f"{first:%b}", size, dollars(size), over, unfinished=last))
    return Past("What each month cost", steps, "", "since", "This month is not over yet.")


def divided(paid: Sequence[Paid], items: Sequence[str], whole: str) -> Flow | None:
    """The cost of each thing, and of each job on it. One thing alone divides into nothing."""
    sums = _by_thing(paid, items)
    if len(sums) < 2:
        return None
    parts = [(item, _few(jobs, SHOWN_JOBS, "more")) for item, jobs in sums.items()]
    parts.sort(key=lambda part: (-_sum(part[1]), part[0]))
    small = parts[SHOWN_THINGS - 1 :] if len(parts) > SHOWN_THINGS else []
    branches = [_branch(item, jobs) for item, jobs in parts[: len(parts) - len(small)]]
    if small:
        each = {item: _sum(jobs) for item, jobs in small}
        branches.append(_branch(f"{len(small)} other things", _few(each, SHOWN_JOBS, "more")))
    size = _total(paid)
    return Flow("Where it went", whole, size, dollars(size), branches, "since")


def beside_before(
    paid: Sequence[Paid], before: Sequence[Paid], items: Sequence[str], since: str
) -> Bars | None:
    """These 12 months and the 12 before, each divided by thing, in the order of these. None where
    one of the two has no cost to draw."""
    each = [
        {item: sum(jobs.values(), Decimal(0)) for item, jobs in _by_thing(one, items).items()}
        for one in (paid, before)
    ]
    if not all(each):
        return None
    now, then = each
    zero = Decimal(0)
    order = sorted(
        {*now, *then}, key=lambda item: (-now.get(item, zero), -then.get(item, zero), item)
    )
    # A thing is small only if it was in both years. A large cost of one year keeps its name.
    ranked = sorted(order, key=lambda item: -max(now.get(item, zero), then.get(item, zero)))
    small = ranked[SHOWN_THINGS - 1 :] if len(order) > SHOWN_THINGS else []
    large = [item for item in order if item not in small]

    def bar(label: str, sums: Mapping[str, Decimal]) -> Bar:
        sizes = [(item, sums.get(item, zero)) for item in large]
        if small:
            others = sum((sums.get(item, zero) for item in small), zero)
            sizes.append((f"{len(small)} other things", others))
        parts = [Branch(item, size, dollars(size)) for item, size in sizes]
        return Bar(label, f"{dollars(sum(sums.values(), zero))} paid", parts)

    bars = [bar(since, now), bar("The 12 months before that", then)]
    note = "The same thing has the same color in both."
    return Bars("Beside the year before", bars, "before", note)


def _by_thing(paid: Sequence[Paid], items: Sequence[str]) -> dict[str, dict[str, Decimal]]:
    """What each thing cost, job by job."""
    sums: dict[str, dict[str, Decimal]] = {}
    for one in paid:
        if one.cost:
            named = (item for item in items if one.what.startswith(f"{item}: "))
            item = max(named, key=len, default=one.what)
            jobs = sums.setdefault(item, {})
            job = one.what.removeprefix(f"{item}: ")
            jobs[job] = jobs.get(job, Decimal(0)) + one.cost
    return sums


def _sum(jobs: Sequence[tuple[str, Decimal]]) -> Decimal:
    return sum((size for _, size in jobs), Decimal(0))


def _few(sums: Mapping[str, Decimal], most: int, rest: str) -> list[tuple[str, Decimal]]:
    """The largest of them, and the others together."""
    ordered = sorted(sums.items(), key=lambda part: (-part[1], part[0]))
    if len(ordered) <= most:
        return ordered
    others = ordered[most - 1 :]
    return [*ordered[: most - 1], (f"{len(others)} {rest}", _sum(others))]


def _branch(name: str, jobs: Sequence[tuple[str, Decimal]]) -> Branch:
    rows = [Row(job, size, dollars(size)) for job, size in jobs]
    return Branch(name, _sum(jobs), dollars(_sum(jobs)), rows)


def _parts(paid: Sequence[Paid]) -> Listing:
    sums = dict.fromkeys((one.what for one in paid if one.cost), Decimal(0))
    for one in paid:
        if one.cost:
            sums[one.what] += one.cost
    ordered = sorted(sums.items(), key=lambda part: (-part[1], part[0]))
    return Listing("Each job", [Row(what, size, dollars(size)) for what, size in ordered], "since")
