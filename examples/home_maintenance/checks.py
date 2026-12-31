"""What code works out for the chat: what is late, all about one thing, and what the work costs. A
small model gets these wrong now and then when it writes the queries itself."""

from collections.abc import Callable, Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from home_maintenance.costs import Period, add_up
from home_maintenance.house import House, Job, Repair, day, dollars
from redoubt.app import Check, Table, ToolError, ToolResult

Run = Callable[[str], ToolResult]


class DueArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    days_ahead: int = Field(
        default=30, ge=0, le=366, description="Also what comes due in this many days"
    )


class ItemArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item: str = Field(description="One thing in the house, such as Furnace", max_length=80)


class CostArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    period: Period
    item: str = Field(
        default="", description="One thing in the house. Empty for all of it", max_length=80
    )


def _table(columns: Sequence[str], rows: Sequence[Sequence[str]]) -> Table:
    return Table(tuple(columns), tuple(tuple(row) for row in rows))


def _words(text: str) -> set[str]:
    """Whole words, each without the s of a plural. So a dishwasher is not the washer."""
    return {word.removesuffix("s") for word in text.casefold().split()}


def _planned(one: Job | Repair) -> dict[str, str]:
    """Who does it, and the day that somebody chose for it."""
    who = {"us": "us", "hired": "somebody hired"}.get(one.who, one.who)
    return {
        **({"who_does_it": who} if who else {}),
        **({"reminder_on": day(one.remind_on)} if one.remind_on else {}),
    }


def _named(house: House, asked: str) -> str:
    """The item as the log spells it. A model says "the smoke alarm" for Smoke alarms."""
    plain = asked.casefold().removeprefix("the ").strip()
    words = _words(plain)
    items = list(dict.fromkeys([*house.items(), *(note.item for note in house.notes)]))
    same = [item for item in items if item.casefold() == plain]
    near = same or [
        item for item in items if words and (words <= _words(item) or _words(item) <= words)
    ]
    if len(near) == 1:
        return near[0]
    raise ToolError(
        f"No single item has that name. The items are: {', '.join(near or items) or 'none'}"
    )


def _job(job: Job, today: date) -> dict[str, Any]:
    last = job.done[-1] if job.done else None
    return {
        "job_id": job.id,
        "item": job.item,
        "job": job.name,
        "when": job.when(today),
        "every_days": job.every,
        "last_done": "never, as far as anybody wrote down" if last is None else day(last),
        "risk_if_it_waits": job.risk,
        **({"place": job.place} if job.place else {}),
        **_planned(job),
        **({"details": job.details} if job.details else {}),
        **({"priority": job.priority} if job.priority else {}),
    }


def _repair(one: Repair, today: date) -> dict[str, Any]:
    if one.fixed:
        cost = "nobody wrote down the cost" if one.cost is None else dollars(one.cost)
        when = "on a day that nobody knows" if one.fixed_on is None else day(one.fixed_on)
        return {"repair_id": one.id, "repair": one.name, "fixed": f"{when}, {cost}"}
    return {
        "repair_id": one.id,
        "repair": one.name,
        "fixed": "no, it is open",
        "noticed": "nobody knows when" if one.noticed_on is None else day(one.noticed_on),
        "estimate": "none" if one.estimate is None else dollars(one.estimate),
        **({"do_by": day(one.do_by)} if one.do_by else {}),
        **_planned(one),
        **({"details": one.details} if one.details else {}),
        **({"priority": one.priority} if one.priority else {}),
    }


def checks(run: Run, today: Callable[[], date]) -> Sequence[Check[Any]]:
    def house() -> House:
        return House.read(run, today())

    def due(args: DueArgs) -> ToolResult:
        here = house()
        by_lateness = sorted(here.jobs, key=lambda job: (-here.lateness(job), job.id))
        late = [job for job in by_lateness if job.done and here.lateness(job) > 0]
        never = [job for job in by_lateness if not job.done]
        soon = [
            job for job in by_lateness if job.done and -args.days_ahead <= here.lateness(job) <= 0
        ]
        rows = [(job.item, job.name, job.when(here.today)) for job in (*late, *never, *soon)]
        return ToolResult(
            {
                "late": [_job(job, here.today) for job in late],
                "never_done_and_so_due_now": [_job(job, here.today) for job in never],
                f"not_late_but_due_in_{args.days_ahead}_days": [
                    _job(job, here.today) for job in soon
                ],
            },
            f"what is late, and due in the next {args.days_ahead} days",
            table=_table(("item", "job", "when"), rows),
        )

    def about(args: ItemArgs) -> ToolResult:
        here = house()
        item = _named(here, args.item)
        jobs = [job for job in here.jobs if job.item == item]
        done = sorted(
            (
                (on, job.name, cost)
                for job in jobs
                for on, cost in zip(job.done, job.costs, strict=True)
            ),
            key=lambda one: one[0],
            reverse=True,
        )
        notes = [note for note in here.notes if note.item == item][::-1]
        repairs = [one for one in here.repairs if one.item == item]
        work = [(day(on), name, "" if cost is None else dollars(cost)) for on, name, cost in done]
        fixed = [one for one in repairs if one.fixed]
        paid = [*(cost for *_, cost in done), *(one.cost for one in fixed)]
        in_all = dollars(sum((cost for cost in paid if cost is not None), Decimal()))
        if missing := paid.count(None):
            in_all += f", and {missing} more with no cost in the log"
        rows = [
            *((when, f"Done: {name}", cost) for when, name, cost in work),
            *((day(note.on), f"Noticed: {note.said}", "") for note in notes),
            *(
                (
                    "" if one.fixed_on is None else day(one.fixed_on),
                    f"{'Fixed' if one.fixed else 'To repair'}: {one.name}",
                    "" if one.cost is None else dollars(one.cost),
                )
                for one in repairs
            ),
        ]
        return ToolResult(
            {
                "item": item,
                "regular_work": [_job(job, here.today) for job in jobs],
                "work_done_newest_first": [
                    {"on": when, "job": name, "cost": cost or "nobody wrote it down"}
                    for when, name, cost in work
                ],
                "paid_in_all_with_repairs": in_all,
                "what_people_noticed_newest_first": [
                    {"on": day(note.on), "said": note.said} for note in notes
                ],
                "repairs": [_repair(one, here.today) for one in repairs],
            },
            f"all that is written down about {item}",
            table=_table(("on", "what", "cost"), rows),
        )

    def costs(args: CostArgs) -> ToolResult:
        here = house()
        item = _named(here, args.item) if args.item.strip() else ""
        found = add_up(here, args.period, item)
        return ToolResult(
            {
                "answer": found.said,
                "made_of": {what: dollars(amount) for what, amount in found.parts},
                "not_counted": list(found.unknown),
            },
            f"what the work costs, {args.period}" + (f", {item}" if item else ""),
            table=_table(
                ("what", "cost"), [(what, dollars(amount)) for what, amount in found.parts]
            ),
        )

    return (
        Check(
            "what_is_due",
            "Works out which regular jobs are late, were never done, or come due soon. For what is"
            " late, overdue, due or next, and whether something is on time. It leaves out the jobs"
            " that are not due by then.",
            DueArgs,
            due,
        ),
        Check(
            "about_item",
            "Gives all that is written down about one thing in the house: its jobs and when each is"
            " due, the work done on it with dates and costs, what people noticed, and its repairs."
            " For most questions about one thing, also what it has cost in all.",
            ItemArgs,
            about,
        ),
        Check(
            "what_it_costs",
            "Works out what the work will cost, from what each job cost the last time: the rest of"
            " this year, next year, or the next 12 months, for the house or for one thing. Also the"
            " total of last year. Not for an average, for what was paid in some months, or for all"
            " that was ever paid: write a query for those.",
            CostArgs,
            costs,
        ),
    )
