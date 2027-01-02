"""What Review shows for the house: late work to settle, and work that comes up next."""

from collections.abc import Callable, Sequence
from datetime import date, timedelta

from home_maintenance.house import JOBS, NOTICED, REPAIRS, WORK, House, Job, day
from home_maintenance.log import DONE
from redoubt.app import Reading, ReadingField, ReadingUnavailable, ToolError, ToolResult
from redoubt.app.screens import (
    Answers,
    Block,
    Fact,
    Need,
    Notice,
    Notices,
    Paragraph,
    Question,
    ScreenView,
    Suggested,
    Suggestions,
)

Run = Callable[[str], ToolResult]
HISTORY = "SELECT done_on, cost FROM home.work WHERE job_id = {id} ORDER BY done_on DESC"
TIMES = "times-"  # before a job's id: the question of when it was done


def _fixed(id: str, label: str, sql: str) -> Question:
    return Question(id, label, Reading((ReadingField("about", label, "fixed"),), sql), sql)


def late(house: House) -> list[Job]:
    """Late work with no reminder ahead, the most late first."""
    return [job for job in house.due() if house.lateness(job) > 0]


class TodoScreen:
    name = "to_do"
    title = "Late work"

    def __init__(self, run: Run, today: Callable[[], date], work: str) -> None:
        self._run, self._today = run, today
        self._work = work  # the screen where work is said to be done

    def run(self, sql: str) -> ToolResult:
        return self._run(sql)

    def rows(self, sql: str) -> ToolResult:
        return self._run(sql)

    def questions(self) -> Sequence[Question]:
        return [
            _fixed("jobs", "Every job", JOBS),
            _fixed("work", "Work done", WORK),
            _fixed("repairs", "Repairs", REPAIRS),
            _fixed("noticed", "What was noticed", NOTICED),
        ]

    def find(self, question_id: str) -> Question | None:
        """The id comes from the browser, so it is only compared with the jobs in the log."""
        try:
            jobs = House.read(self._run, self._today()).jobs
        except ToolError:
            return None
        return next((one for one in map(_times, jobs) if one.id == question_id), None)

    def draw(self, answers: Answers) -> ScreenView:
        by_sql = {one.reading.sql: answers[one.id] for one in self.questions()}
        if any(answer is None for answer in by_sql.values()):
            raise ReadingUnavailable("the house log can't be read")
        house = House.read(lambda sql: by_sql[sql] or ToolResult({}), self._today())
        today = house.today
        blocks: list[Block] = []
        if waiting := late(house):
            blocks.append(
                Notices(
                    "Is this late work done?",
                    [_notice(job, today) for job in waiting],
                    "Was it another day, or do you know the cost? Press Done in the"
                    " Work list. You can change both in its Done tab.",
                )
            )
        soon = [job for job in house.due() if house.lateness(job) <= 0]
        state = Paragraph(["No work is in the log yet."])
        if done := [on for job in house.jobs for on in job.done]:
            newest = Fact(day(max(done)), "work")
            state = Paragraph(["The newest work in the log was done on ", newest, "."])
        blocks.append(
            Suggestions(
                "Coming up",
                [self._suggest(job, today) for job in soon],
                state,
                "No other work without a reminder is due in the next month.",
            )
        )
        return ScreenView("Late work", "", blocks, behind=[_times(job) for job in waiting])

    def _suggest(self, job: Job, today: date) -> Suggested:
        due = today + timedelta(days=-(job.late(today) or 0))
        about = Paragraph(["It is due on ", Fact(day(due), "jobs"), "."])
        return Suggested(f"job-{job.id}", job.title, about, "Open the Work list", self._work)


def _times(job: Job) -> Question:
    return _fixed(f"{TIMES}{job.id}", f"{job.title}, each time", HISTORY.format(id=job.id))


def _notice(job: Job, today: date) -> Notice:
    last = f"Last done on {day(job.done[-1])}. " if job.done else ""
    said = job.when(today).capitalize()
    return Notice(
        job.title,
        f"{said}. {last}If it waits: {job.risk}.",
        f"{TIMES}{job.id}",
        "I did this today",
        DONE,
        {"job": job.title, "on": "today", "cost": ""},
    )


class HouseNeeds:
    """How much of it counts as something that needs a person: the late work, not what comes up."""

    def __init__(self, run: Run, today: Callable[[], date]) -> None:
        self._run, self._today = run, today

    def now(self) -> Sequence[Need] | None:
        try:
            many = len(late(House.read(self._run, self._today())))
        except ToolError:
            return None
        if not many:
            return []
        jobs = "1 late job is" if many == 1 else f"the {many} late jobs are"
        return [Need(many, f"Say whether {jobs} done.")]
