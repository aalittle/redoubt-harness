"""The house log, and every calculation about it. No model runs here."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from itertools import pairwise

from redoubt.app import DbSettings, ReadLogin, ToolError, ToolResult, read_only

READ_ROLE = "redoubt_read_home_maintenance"
RISKS = ("danger", "damage", "cost", "comfort")  # the worst first
SOON = 30  # days: work due within these is shown with the work that is late
AGAIN = 90  # days: noticed twice within these is noticed again and again
NOTES_READ = 6  # the newest ones about an item

JOBS = (
    "SELECT id, item, place, job, every_days, risk, last_done, remind_on, details, priority, rank,"
    " who FROM home.jobs"
)
WORK = "SELECT job_id, done_on, cost, id FROM home.work ORDER BY done_on, id"
REPAIRS = (
    "SELECT id, item, repair, details, noticed_on, estimate, fixed, fixed_on, cost, remind_on,"
    " priority, rank, who, do_by, do_by_span FROM home.repairs ORDER BY id"
)
NOTICED = "SELECT item, noticed_on, said FROM home.noticed ORDER BY noticed_on, id"


def as_read_role(settings: DbSettings, sql: str) -> ToolResult:
    """Run one query as the role that sees only the views, inside the harness's limits."""
    result = read_only(ReadLogin(settings, READ_ROLE), sql)
    if result.truncated:
        raise ToolError("this sample app reads a small house log, and this one is too long")
    return result


def day(on: date) -> str:
    return f"{on:%B} {on.day}, {on.year}"


def dollars(amount: Decimal) -> str:
    return f"${amount:,.2f}"


def days(count: int) -> str:
    return "1 day" if count == 1 else f"{count} days"


@dataclass(frozen=True)
class Job:
    id: int
    item: str
    place: str
    name: str
    every: int
    risk: str
    done: tuple[date, ...]
    remind_on: date | None
    costs: tuple[Decimal | None, ...] = ()  # one for each of `done`. None: nobody said
    work_ids: tuple[int, ...] = ()  # and the id of each in the log
    details: str = ""
    priority: str = ""  # now, soon or minor. Empty: nobody chose one
    rank: Decimal = Decimal(0)  # its place in the work list. A lower one stands higher
    who: str = ""  # us or hired. Empty: nobody decided

    @property
    def title(self) -> str:
        return f"{self.item}: {self.name}"

    def late(self, today: date) -> int | None:
        """Days past due. Less than nothing: it is not due yet. None: it was never done."""
        return (today - self.done[-1]).days - self.every if self.done else None

    def slipped(self) -> tuple[int, int]:
        """How often it was done late, and of how many times."""
        gaps = [(after - before).days for before, after in pairwise(self.done)]
        return sum(gap > self.every for gap in gaps), len(gaps)

    def when(self, today: date) -> str:
        late = self.late(today)
        if late is None:
            return "never done"
        if late == 0:
            return "due today"
        return f"{days(late)} late" if late > 0 else f"due in {days(-late)}"

    def about(self, today: date) -> str:
        """Why it could be the one, from the log alone."""
        return f"It is {self.when(today)}. If it waits: {self.risk}."

    def line(self) -> str:
        return f"{self.title}. If it waits: {self.risk}."


@dataclass(frozen=True)
class Repair:
    """Work that is done once. What is at risk is not in the log, so no rule can rank it. A person
    can, with a priority."""

    id: int
    item: str
    name: str
    details: str = ""
    noticed_on: date | None = None  # None: nobody knows
    estimate: Decimal | None = None
    fixed: bool = False
    fixed_on: date | None = None
    cost: Decimal | None = None
    remind_on: date | None = None
    priority: str = ""
    rank: Decimal = Decimal(0)
    who: str = ""
    do_by: date | None = None  # the last day of its month, season or year
    span: str = ""

    @property
    def title(self) -> str:
        return f"{self.item}: {self.name}"

    def when(self, today: date) -> str:
        return "day not known" if self.noticed_on is None else f"noticed {day(self.noticed_on)}"

    def priced(self) -> str:
        if not self.estimate:
            return "no estimate" if self.estimate is None else "no cost"
        return f"about {dollars(self.estimate)}"

    def about(self, today: date) -> str:
        said = [self.details] if self.details else []
        return " ".join([*said, f"Not fixed yet: {self.when(today)}, {self.priced()}."])

    def line(self) -> str:
        return f"{self.title}. A repair, {self.priced()}."


@dataclass(frozen=True)
class Note:
    item: str
    on: date
    said: str  # what a person typed: data, whatever it says


@dataclass(frozen=True)
class House:
    today: date
    jobs: Sequence[Job]
    notes: Sequence[Note]
    # Ids such as J3 and R1, whose reminder waits for a person to decide.
    asked: frozenset[str] = frozenset()
    repairs: Sequence[Repair] = ()

    @classmethod
    def read(
        cls, run: Callable[[str], ToolResult], today: date, asked: frozenset[str] = frozenset()
    ) -> "House":
        def rows(sql: str) -> Sequence[Sequence[str | None]]:
            table = run(sql).table
            return () if table is None else table.rows

        def on(value: str | None) -> date:
            return date.fromisoformat(value or "")

        work = [
            (int(job or 0), on(done), None if cost is None else Decimal(cost), int(id or 0))
            for job, done, cost, id in rows(WORK)
        ]
        jobs = [
            Job(
                id=int(id or 0),
                item=item or "",
                place=place or "",
                name=name or "",
                every=int(every or 0),
                risk=risk or "",
                done=tuple(done for job, done, _, _ in work if job == int(id or 0)),
                costs=tuple(cost for job, _, cost, _ in work if job == int(id or 0)),
                work_ids=tuple(one for job, _, _, one in work if job == int(id or 0)),
                remind_on=None if remind is None else on(remind),
                details=details or "",
                priority=priority or "",
                rank=Decimal(rank or 0),
                who=who or "",
            )
            for row in rows(JOBS)
            for id, item, place, name, every, risk, _, remind in [row[:8]]
            for details, priority, rank, who in [row[8:]]
        ]
        notes = [Note(item or "", on(noticed), said or "") for item, noticed, said in rows(NOTICED)]
        repairs = [
            Repair(
                id=int(id or 0),
                item=item or "",
                name=name or "",
                details=details or "",
                noticed_on=None if noticed is None else on(noticed),
                estimate=None if estimate is None else Decimal(estimate),
                fixed=fixed in ("t", "true", "True"),
                fixed_on=None if fixed_on is None else on(fixed_on),
                cost=None if cost is None else Decimal(cost),
                remind_on=None if remind is None else on(remind),
                priority=priority or "",
                rank=Decimal(rank or 0),
                who=who or "",
                do_by=None if do_by is None else on(do_by),
                span=span or "",
            )
            for row in rows(REPAIRS)
            for id, item, name, details, noticed, estimate, fixed, fixed_on, cost, remind in [
                row[:10]
            ]
            for priority, rank, who, do_by, span in [row[10:]]
        ]
        return cls(today, jobs, notes, asked, repairs)

    def items(self) -> list[str]:
        return list(dict.fromkeys(one.item for one in (*self.jobs, *self.repairs)))

    def open(self) -> list[Repair]:
        return [one for one in self.repairs if not one.fixed]

    def open_waiting(self) -> list[Repair]:
        """Open repairs with no reminder ahead, and none waiting to be approved."""
        return [one for one in self.open() if self._free(one)]

    def _free(self, one: "Job | Repair") -> bool:
        ahead = one.remind_on is not None and one.remind_on >= self.today
        return id_of(one) not in self.asked and not ahead

    def waiting(self) -> list[Job]:
        """Jobs with no reminder ahead, and none waiting to be approved, the most late first."""
        free = [one for one in self.jobs if self._free(one)]
        return sorted(free, key=lambda one: (-self.lateness(one), one.id))

    def due(self) -> list[Job]:
        return [one for one in self.waiting() if self.lateness(one) >= -SOON]

    def lateness(self, job: Job) -> int:
        late = job.late(self.today)
        return job.every if late is None else late  # never done: as if one turn was missed

    def noted(self, job: Job) -> bool:
        """Whether somebody noticed something about its item since it was last done."""
        since = job.done[-1] if job.done else date.min
        return any(note.item == job.item and note.on >= since for note in self.notes)

    def called_for(self) -> list[Job | Repair]:
        """What the log gives a reason to do now: a job that is due or has a note, or a repair.
        Whether the reason is a good one, such as a note that all is well, no rule can say."""
        jobs = [one for one in self.waiting() if self.lateness(one) >= 0 or self.noted(one)]
        return [*jobs, *self.open_waiting()]

    def remind_on(self, job: "Job | Repair") -> date:
        """The next Saturday, or the day it is due if that is later and nobody noticed anything."""
        saturday = self.today + timedelta(days=(5 - self.today.weekday()) % 7 or 7)
        if isinstance(job, Repair):
            return saturday
        if self.noted(job):
            return saturday
        return max(saturday, self.today - timedelta(days=self.lateness(job)))


def id_of(one: Job | Repair) -> str:
    """What an agent names it by."""
    return f"{'R' if isinstance(one, Repair) else 'J'}{one.id}"


def as_data(repairs: Sequence[Repair]) -> list[dict[str, str]]:
    """What an agent gets of each repair."""
    return [
        {
            "repair": id_of(one),
            "item": one.item,
            "what is wrong": one.name,
            "more": one.details,
            "noticed": "not known" if one.noticed_on is None else day(one.noticed_on),
            "estimate": "not known" if one.estimate is None else dollars(one.estimate),
        }
        for one in repairs
    ]


@dataclass(frozen=True)
class Finding:
    id: str  # what the agent names it by, such as F1
    check: str
    item: str
    said: str
    rows: tuple[str, ...] = ()
    counts: bool = True  # False: it found nothing
    parts: tuple[tuple[str, Decimal], ...] = ()  # what an amount is made of


@dataclass
class Look:
    """One look at the house: the checks that were run, and the job that was chosen."""

    house: House
    findings: list[Finding] = field(default_factory=list[Finding])
    chosen: Job | Repair | None = None
    because: tuple[Finding, ...] = ()
    given: int = 0  # the first findings, which code looked up before the agent began
    ended: bool = False  # it was decided, and also when nothing needs fixing
    tell: Callable[[], None] = lambda: None

    def found(
        self,
        check: str,
        item: str,
        said: str,
        rows: Sequence[str] = (),
        counts: bool = True,
        parts: Sequence[tuple[str, Decimal]] = (),
    ) -> Finding:
        rows = [*rows, *(f"{what}: {dollars(amount)}" for what, amount in parts)]
        one = Finding(
            f"F{len(self.findings) + 1}", check, item, said, tuple(rows), counts, tuple(parts)
        )
        self.findings.append(one)
        self.tell()
        return one

    def item(self, name: str) -> str:
        known = {item.lower(): item for item in self.house.items()}
        if name.strip().lower() not in known:
            raise ToolError(f"there is no such item. The items are: {', '.join(known.values())}")
        return known[name.strip().lower()]

    def due(self) -> list[dict[str, str]]:
        """The jobs that the agent chooses from, and when each is due. A small model that also got
        the others chose the smoke alarms again and again, though their test was not due."""
        return [
            {
                "job": f"J{job.id}",
                "item": job.item,
                "work": job.name,
                "when": job.when(self.house.today),
                "if it waits": job.risk,
                "late before": "{} of {} times".format(*job.slipped()),
            }
            for job in self.house.called_for()
            if isinstance(job, Job)
        ]

    def read_notes(self, item: str) -> Finding:
        item = self.item(item)
        notes = [note for note in self.house.notes if note.item == item][-NOTES_READ:]
        rows = [f"{day(note.on)}: {note.said}" for note in notes]
        many = "1 note" if len(notes) == 1 else f"{len(notes)} notes"
        said = f"{many} about the {item.lower()}" if notes else f"No notes about the {item.lower()}"
        return self.found("Notes", item, said, rows, bool(notes))

    def past_work(self, item: str) -> Finding:
        item = self.item(item)
        rows: list[str] = []
        slipped = times = 0
        for job in self.house.jobs:
            if job.item != item:
                continue
            late, turns = job.slipped()
            slipped, times = slipped + late, times + turns
            last = f"last done {day(job.done[-1])}" if job.done else "never done"
            rows.append(f"{job.name}: {last}, done late {late} of {turns} times")
        said = f"Work on the {item.lower()} was done late {slipped} of {times} times"
        return self.found("Past work", item, said, rows, slipped > 0)

    def noticed_again(self) -> list[Finding]:
        """Each item that somebody noticed something about twice in a short time. A note counts
        until all of the item's work was done after it."""
        found: list[Finding] = []
        for item in self.house.items():
            jobs = [job for job in self.house.jobs if job.item == item]
            since = min((job.done[-1] if job.done else date.min for job in jobs), default=date.min)
            since = max(since, self.house.today - timedelta(days=AGAIN))
            recent = [note for note in self.house.notes if note.item == item and note.on >= since]
            if len(recent) >= 2:
                rows = [f"{day(note.on)}: {note.said}" for note in recent]
                said = f"Something was noticed about the {item.lower()} {len(recent)} times"
                found.append(self.found("Noticed again", item, f"{said} in {days(AGAIN)}", rows))
        return found or [self.found("Noticed again", "", "Nothing was noticed twice", counts=False)]

    def choose(self, job: str, because: Sequence[str]) -> Job | Repair:
        """Settle on one job or repair. The ids come from a model, so each is looked up."""
        jobs = {id_of(one): one for one in (*self.house.waiting(), *self.house.open_waiting())}
        findings = {one.id: one for one in self.findings}
        if job not in jobs:
            raise ToolError(f"there is no job {job} to choose. They are: {', '.join(jobs)}")
        if unknown := [one for one in because if one not in findings]:
            raise ToolError(f"nothing was found with the id {', '.join(unknown)}")
        reasons = self.house.called_for()
        if jobs[job] not in reasons:
            left = ", ".join(f"{id_of(one)} ({one.item})" for one in reasons)
            left = f"What has one: {left}" if left else "Nothing has one, so nothing needs fixing"
            # A small model takes F1 and J1 for the same thing. Say what its reason is about.
            about = "".join(
                f"{one} is about: {findings[one].item}. " for one in because if findings[one].item
            )
            no_reason = f"{job} ({jobs[job].item}) is not due, and has no note since it was done"
            raise ToolError(f"{no_reason}. {about}{left}")
        # A small model also names what it weighed against the choice. That is no reason for it, so
        # the person doesn't see it as one.
        about = [findings[one] for one in dict.fromkeys(because)]
        about = [one for one in about if one.item == jobs[job].item]
        self.chosen, self.because, self.ended = jobs[job], tuple(about), True
        return jobs[job]

    def nothing(self) -> None:
        """A model can miss what the dates say, and code knows them."""
        late = [one for one in self.house.waiting() if self.house.lateness(one) > 0]
        if work := [id_of(one) for one in (*late, *self.house.open_waiting())]:
            raise ToolError(f"there is work to do: {', '.join(work[:9])}. Choose what comes first")
        self.ended = True
