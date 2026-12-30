"""What work on the house cost, and what the work ahead will come to. Code adds it all up."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal, get_args

from home_maintenance.house import House, Job, Repair, day, dollars

Period = Literal["last year", "last 12 months", "this year", "next 12 months", "next year"]
PERIODS: tuple[Period, ...] = get_args(Period)
PAST: frozenset[Period] = frozenset({"last year", "last 12 months"})
ABOUT_COST = re.compile(
    r"\b(costs?|expensive|expenses?|spend|spent|pay|paid|price|budget|cheap|money)\b", re.IGNORECASE
)
UNPLANNED = "Repairs that nobody planned are not counted."


@dataclass(frozen=True)
class Costs:
    said: str
    parts: Sequence[tuple[str, Decimal]]  # each job, and what it comes to. They add up to `total`
    unknown: Sequence[str]  # what the total leaves out
    total: Decimal


def _times(count: int) -> str:
    return "once" if count == 1 else f"{count} times"


def _span(period: Period, today: date) -> tuple[date, date]:
    year = {"last year": -1, "this year": 0, "next year": 1}.get(period)
    if year is not None:
        return date(today.year + year, 1, 1), date(today.year + year, 12, 31)
    if period == "last 12 months":
        return today - timedelta(days=364), today
    return today, today + timedelta(days=364)


def due_between(job: Job, today: date, first: date, last: date) -> int:
    """How often the work comes up from `first` to `last`, if it is always done on the day. What
    is late counts as done today."""
    due = today if not job.done else max(today, job.done[-1] + timedelta(days=job.every))
    count = 0
    while due <= last:
        count += due >= first
        due += timedelta(days=job.every)
    return count


def usual_cost(job: Job) -> Decimal | None:
    """What it cost the last time that somebody wrote it down."""
    return next((cost for cost in reversed(job.costs) if cost is not None), None)


def _said(
    period: Period,
    work: str,
    first: date,
    last: date,
    spent: Decimal,
    ahead: Decimal,
    known: bool,
    unknown: bool,
) -> str:
    """The total in a sentence. What nobody knows the cost of is never $0.00."""
    when = {
        "last 12 months": "in the last 12 months",
        "next 12 months": f"from today to {day(last)}",
    }.get(period, f"in {first.year}")
    if not known and not unknown:
        is_there = {"past": "was done", "this year": "was done or is due"}
        return f"No w{work} {is_there.get('past' if period in PAST else period, 'is due')} {when}"
    if not known:
        return f"No cost is in the log for the w{work} {when}"
    more = " or more" if unknown else ""
    if period in PAST:
        return f"W{work} came to {dollars(spent)}{more} {when}"
    if period == "this year":
        return (
            f"W{work} {when} comes to {dollars(spent + ahead)}{more}: {dollars(spent)} so far,"
            f" and about {dollars(ahead)} still due by {day(last)}"
        )
    return f"W{work} {when} will come to about {dollars(ahead)}{more}"


def open_repairs(repairs: Sequence[Repair]) -> tuple[str, Sequence[tuple[str, Decimal]]] | None:
    """What the open repairs are estimated to cost, in a sentence, and each one. None: there are
    no open repairs."""
    still = [one for one in repairs if not one.fixed]
    if not still:
        return None
    many = "1 repair is open" if len(still) == 1 else f"{len(still)} repairs are open"
    priced = [(one.title, one.estimate) for one in still if one.estimate is not None]
    if not priced:
        return f"{many}, with no estimate in the log", ()
    total = dollars(sum((amount for _, amount in priced), Decimal(0)))
    if len(priced) == len(still):
        return f"{many}, estimated at {total}", priced
    have = "has" if len(priced) == 1 else "have"
    return f"{many}. {len(priced)} of them {have} an estimate, {total} in all", priced


def add_up(house: House, period: Period, item: str = "") -> Costs:
    """What was paid in a period, and what the work due in the rest of it will come to."""
    today = house.today
    first, last = _span(period, today)
    spent = ahead = Decimal(0)
    parts: list[tuple[str, Decimal]] = []
    unknown: list[str] = []
    for job in house.jobs:
        if item and job.item != item:
            continue
        done = [
            cost
            for on, cost in zip(job.done, job.costs, strict=True)
            if first <= on <= min(last, today)
        ]
        paid = sum((cost for cost in done if cost is not None), Decimal(0))
        times = 0 if period in PAST else due_between(job, today, first, last)
        usual = usual_cost(job)
        due = Decimal(0) if usual is None else usual * times
        spent, ahead = spent + paid, ahead + due
        how = [f"done {_times(len(done))}"] if done else []
        if times:
            how.append(f"due {_times(times)}" + ("" if usual is None else f" at {dollars(usual)}"))
            # With no cost at all it is not $0.00. It is listed with what is not known.
        if any(cost is not None for cost in done) or (times and usual is not None):
            parts.append((f"{job.title}, {' and '.join(how)}", paid + due))
        if missing := done.count(None):
            unknown.append(f"{job.title}: done {_times(missing)} with no cost in the log")
        if times and usual is None:
            unknown.append(f"{job.title}: due {_times(times)}, and no cost is in the log")
    repairs = [one for one in house.repairs if not item or one.item == item]
    ahead_only = first > today or period == "next 12 months"
    for one in (each for each in repairs if each.fixed and not ahead_only):
        if one.fixed_on is None:
            paid = "" if one.cost is None else f" for {dollars(one.cost)}"
            unknown.append(f"{one.title}: fixed{paid} on a day that nobody knows")
        elif first <= one.fixed_on <= min(last, today):
            if one.cost is None:
                unknown.append(f"{one.title}: fixed with no cost in the log")
            else:
                spent += one.cost
                parts.append((f"{one.title}, fixed", one.cost))
    about = f" on the {item.lower()}" if item else ""
    said = _said(period, f"ork{about}", first, last, spent, ahead, bool(parts), bool(unknown))
    parts.sort(key=lambda part: -part[1])
    if period not in PAST:
        if waiting := open_repairs(repairs):
            unknown.append(f"{waiting[0]}, and no day is planned")
        unknown.append(UNPLANNED)
    return Costs(said, parts, unknown, spent + ahead)
