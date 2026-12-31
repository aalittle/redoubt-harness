"""What a person adds to the house log: something they noticed, work that was done, or a repair.

Each is a proposal, like the agent's reminder, so it is saved once a person approves it.
"""

import re
from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Literal, cast

from psycopg import sql
from pydantic import BaseModel, ConfigDict, Field

from home_maintenance.house import day, dollars
from home_maintenance.often import in_words, often
from home_maintenance.reminders import Connection
from redoubt.app import ApplyContext, ApplyError, Change, ProposalKind, household_id
from redoubt.app.screens import Draft, FormField, SurfaceError

MOST = 1_000_000_00  # cents. More than this is a slip of the keyboard
LONGEST = 300  # letters in a note
DETAILS = 500  # letters about a repair
PRIORITIES = {"now": "Immediate", "soon": "Soon", "minor": "Minor"}  # the most pressing first
NOTE = "note"
DONE = "work_done"
REPAIR = "repair"
FIXED = "repair_fixed"
JOB = "job"
RISKS = ("danger", "damage", "cost", "comfort")
LONGEST_GAP = 20 * 365  # days between two times. More than this is a slip of the keyboard

# All work with its place, as the views have it: work that nobody has put in one comes last. What is
# fixed keeps its place, because it can turn out not to be.
PLACES = (
    "select 'R' || id as row, fixed, priority, coalesce(rank, 1000000 + id) as rank from repair"
    " union all select 'J' || id, false, priority, coalesce(rank, 2000000 + id) from job"
)


class Noticed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item: str = Field(min_length=1, max_length=80)
    said: str = Field(min_length=1, max_length=LONGEST)
    noticed_on: date


class WorkDone(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: int
    done_on: date
    cost_cents: int | None = Field(default=None, ge=0, le=MOST)


class NewRepair(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=80)
    details: str = Field(default="", max_length=DETAILS)
    noticed_on: date | None = None
    estimate_cents: int | None = Field(default=None, ge=0, le=MOST)
    priority: Literal["now", "soon", "minor"] | None = None


class RepairFixed(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repair_id: int
    fixed_on: date | None = None
    cost_cents: int | None = Field(default=None, ge=0, le=MOST)


class NewJob(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=1, max_length=80)
    every_days: int = Field(ge=1, le=LONGEST_GAP)
    risk: Literal["danger", "damage", "cost", "comfort"]
    last_done: date | None = None


def _known(cents: int | None) -> str:
    return "not known" if cents is None else dollars(Decimal(cents) / 100)


def _say_noticed(conn: Connection, payload: Noticed) -> Sequence[tuple[str, str]]:
    return [("About", payload.item), ("Noticed", payload.said), ("Day", day(payload.noticed_on))]


def _add_note(conn: Connection, context: ApplyContext, payload: Noticed) -> Sequence[Change]:
    row = conn.execute(
        "insert into noticed (item_id, noticed_on, said) select id, %s, %s from item"
        " where lower(name) = lower(%s) order by name = %s desc limit 1 returning id",
        (payload.noticed_on, payload.said, payload.item, payload.item),
    ).fetchone()
    if row is None:
        raise ApplyError(f"{payload.item} is not in the log any more")
    return [Change("noticed", str(row[0]), None, payload.model_dump(mode="json"))]


def _say_done(conn: Connection, payload: WorkDone) -> Sequence[tuple[str, str]]:
    """What the card says, from the data as it is now."""
    row = conn.execute(
        "select i.name || ': ' || j.name from job j join item i on i.id = j.item_id"
        " where j.id = %s",
        (payload.job_id,),
    ).fetchone()
    return [
        ("Work", "not in the log any more" if row is None else row[0]),
        ("Done", day(payload.done_on)),
        ("Cost", _known(payload.cost_cents)),
    ]


def _add_work(conn: Connection, context: ApplyContext, payload: WorkDone) -> Sequence[Change]:
    row = conn.execute(
        "insert into work (job_id, done_on, cost_cents, recorded_at)"
        " select id, %(on)s, %(cost)s, clock_timestamp() from job where id = %(job)s"
        " and not exists (select from work where job_id = %(job)s and done_on = %(on)s)"
        " returning id",
        {"job": payload.job_id, "on": payload.done_on, "cost": payload.cost_cents},
    ).fetchone()
    if row is None:
        raise ApplyError("this work is in the log for that day already, or there is no such work")
    return [Change("work", str(row[0]), None, row_of(conn, "work", row[0]))]


def row_of(
    conn: Connection, table: str, id: int | str, hold: bool = False
) -> dict[str, Any] | None:
    """All of one row, as the write log keeps it. `rank` is text, so that no digit is lost. With
    `hold`, nobody else can change the row until this transaction ends."""
    query = "select to_jsonb(t), to_jsonb(t) ->> 'rank' from {} t where id = %s"
    found = conn.execute(
        sql.SQL(f"{query} for update" if hold else query).format(sql.Identifier(table)), (id,)
    ).fetchone()
    if found is None:
        return None
    row, rank = found
    return {**row, "rank": rank} if "rank" in row else row


def thing(conn: Connection, name: str) -> tuple[int, str] | None:
    row = conn.execute(
        "select id, name from item where lower(name) = lower(%s) order by id limit 1", (name,)
    ).fetchone()
    return None if row is None else (row[0], row[1])


def _say_repair(conn: Connection, payload: NewRepair) -> Sequence[tuple[str, str]]:
    there = thing(conn, payload.item)
    return [
        ("About", f"{payload.item}, new in the log" if there is None else there[1]),
        ("What is wrong", payload.name),
        *([("More about it", payload.details)] if payload.details else []),
        ("Noticed", "not known" if payload.noticed_on is None else day(payload.noticed_on)),
        ("Estimate", _known(payload.estimate_cents)),
        *([("Priority", PRIORITIES[payload.priority])] if payload.priority else []),
    ]


def item_id(conn: Connection, name: str) -> tuple[int, list[Change]]:
    """The thing with this name. One that is not in the log yet is added."""
    if (there := thing(conn, name)) is not None:
        return there[0], []
    row = conn.execute(
        "insert into item (household_id, name, place) values (%s, %s, '') returning id",
        (household_id(conn), name),
    ).fetchone()
    assert row is not None  # it inserts one row, or raises
    return row[0], [Change("item", str(row[0]), None, row_of(conn, "item", row[0]))]


def _same_job(conn: Connection, payload: NewJob) -> bool:
    row = conn.execute(
        "select from job j join item i on i.id = j.item_id"
        " where lower(i.name) = lower(%s) and lower(j.name) = lower(%s)",
        (payload.item, payload.name),
    ).fetchone()
    return row is not None


def _say_job(conn: Connection, payload: NewJob) -> Sequence[tuple[str, str]]:
    there = thing(conn, payload.item)
    never = "never, or not known, so it is due now"
    return [
        ("About", f"{payload.item}, new in the log" if there is None else there[1]),
        ("Work", payload.name),
        ("How often", in_words(payload.every_days)),
        ("If it waits", payload.risk),
        ("Last done", never if payload.last_done is None else day(payload.last_done)),
    ]


def _add_job(conn: Connection, context: ApplyContext, payload: NewJob) -> Sequence[Change]:
    if _same_job(conn, payload):
        raise ApplyError("this job is on the list already")
    item, changes = item_id(conn, payload.item)
    row = conn.execute(
        "insert into job (item_id, name, every_days, risk) values (%s, %s, %s, %s) returning id",
        (item, payload.name, payload.every_days, payload.risk),
    ).fetchone()
    assert row is not None
    after = payload.model_dump(mode="json", exclude={"last_done"})
    changes.append(Change("job", str(row[0]), None, after))
    if payload.last_done is not None:
        done = WorkDone(job_id=row[0], done_on=payload.last_done)
        changes += _add_work(conn, context, done)
    return changes


def _add_repair(conn: Connection, context: ApplyContext, payload: NewRepair) -> Sequence[Change]:
    """It comes last in the work list."""
    item, changes = item_id(conn, payload.item)
    made = conn.execute(
        "insert into repair (item_id, name, details, noticed_on, estimate_cents, priority, rank)"
        " values (%s, %s, %s, %s, %s, %s,"
        f" (select coalesce(max(rank), 0) + 1 from ({PLACES}) p)) returning id".encode(),
        (
            item,
            payload.name,
            payload.details,
            payload.noticed_on,
            payload.estimate_cents,
            payload.priority,
        ),
    ).fetchone()
    assert made is not None
    return [*changes, Change("repair", str(made[0]), None, row_of(conn, "repair", made[0]))]


def _say_fixed(conn: Connection, payload: RepairFixed) -> Sequence[tuple[str, str]]:
    row = conn.execute(
        "select i.name || ': ' || r.name from repair r join item i on i.id = r.item_id"
        " where r.id = %s",
        (payload.repair_id,),
    ).fetchone()
    return [
        ("Repair", "not in the log any more" if row is None else row[0]),
        ("Fixed", "day not known" if payload.fixed_on is None else day(payload.fixed_on)),
        ("Cost", _known(payload.cost_cents)),
    ]


def _fix(conn: Connection, context: ApplyContext, payload: RepairFixed) -> Sequence[Change]:
    row = conn.execute(
        "update repair set fixed = true, fixed_on = %s, cost_cents = %s"
        " where id = %s and not fixed returning id",
        (payload.fixed_on, payload.cost_cents, payload.repair_id),
    ).fetchone()
    if row is None:
        raise ApplyError("this repair is marked as fixed already, or there is no such repair")
    after = {"fixed": True, **payload.model_dump(mode="json", exclude={"repair_id"})}
    before = {"fixed": False, "fixed_on": None, "cost_cents": None}
    return [Change("repair", str(row[0]), before, after)]


KINDS = {
    kind.name: kind
    for kind in (
        ProposalKind(NOTE, Noticed, "household", _add_note, _say_noticed),
        ProposalKind(DONE, WorkDone, "household", _add_work, _say_done),
        ProposalKind(REPAIR, NewRepair, "household", _add_repair, _say_repair),
        ProposalKind(FIXED, RepairFixed, "household", _fix, _say_fixed),
        ProposalKind(JOB, NewJob, "household", _add_job, _say_job),
    )
}


def read_day(text: str, today: date) -> date:
    """A day as people type it. Without a year, it is the last time there was such a day."""
    said = " ".join(text.replace(",", " ").split())
    if said.lower() in ("today", "yesterday"):
        return today - timedelta(days=said.lower() == "yesterday")
    for form in ("%Y-%m-%d", "%B %d %Y", "%b %d %Y", "%d %B %Y", "%d %b %Y"):
        for with_year in (said, f"{said} {today.year}", f"{said} {today.year - 1}"):
            try:
                found = datetime.strptime(with_year, form).date()
            except ValueError:
                continue
            if found <= today:
                return found
            if with_year == said:
                raise SurfaceError(f"{day(found)} has not come yet")
    raise SurfaceError(f"Type the day like this: {day(today)}")


def read_cost(text: str) -> int | None:
    """In cents. Nothing typed means that nobody knows, which is not the same as 0."""
    plain = text.strip().removeprefix("$").strip()
    if not plain:
        return None
    if re.fullmatch(r"[0-9]{1,3}(,[0-9]{3})+(\.[0-9]{1,2})?|[0-9]+(\.[0-9]{1,2})?", plain):
        try:
            cents = int(Decimal(plain.replace(",", "")) * 100)
        except InvalidOperation:
            cents = MOST + 1
        if cents <= MOST:
            return cents
        raise SurfaceError(f"The cost can be {dollars(Decimal(MOST) / 100)} at most")
    raise SurfaceError("Type the cost like this: 85 or 85.50")


def _chosen(values: Mapping[str, str], name: str, known: Collection[str], what: str) -> str:
    """The page offers a list, and anything can be sent."""
    if (value := values.get(name, "")) not in known:
        raise SurfaceError(f"Choose {what} from the list")
    return value


def note_fields(items: Sequence[str], today: date) -> list[FormField]:
    return [
        FormField("item", "About", options=tuple(items)),
        FormField("said", "What you noticed", example="It makes a new noise"),
        FormField("on", "Day", default=day(today)),
    ]


def work_fields(jobs: Sequence[str], today: date) -> list[FormField]:
    return [
        FormField("job", "Work", options=tuple(jobs)),
        FormField("on", "Day it was done", default=day(today)),
        FormField(
            "cost",
            "What it cost",
            "Leave it empty if you don't know.",
            required=False,
            example="85",
        ),
    ]


def repair_fields() -> list[FormField]:
    return [
        FormField("item", "About", example="Roof"),
        FormField("name", "What is wrong", example="Two shingles are missing"),
        FormField("details", "More about it", required=False, example="On the north side"),
        FormField("on", "Day you noticed it", "Leave it empty if you don't know.", required=False),
        FormField(
            "estimate",
            "What it could cost",
            "Leave it empty if you don't know.",
            required=False,
            example="400",
        ),
    ]


def job_fields() -> list[FormField]:
    return [
        FormField("item", "About", example="Chimney"),
        FormField("name", "Work", example="Have it swept"),
        FormField("every", "How often", example="every 6 months"),
        FormField("risk", "What is at risk if it waits", options=RISKS),
        FormField(
            "on",
            "Day it was last done",
            "Leave it empty if you don't know. The work is then due now.",
            required=False,
        ),
    ]


def fixed_fields(repairs: Sequence[str], today: date) -> list[FormField]:
    return [
        FormField("repair", "Repair", options=tuple(repairs)),
        FormField(
            "on",
            "Day it was fixed",
            "Empty it if you don't know.",
            default=day(today),
            required=False,
        ),
        FormField(
            "cost",
            "What it cost",
            "Leave it empty if you don't know.",
            required=False,
            example="85",
        ),
    ]


def day_or_none(text: str, today: date) -> str | None:
    return read_day(text, today).isoformat() if text.strip() else None


def short(values: Mapping[str, str], name: str, most: int, what: str, least: int = 1) -> str:
    said = " ".join(values.get(name, "").split())
    if not least <= len(said) <= most:
        raise SurfaceError(f"Say {what}, in {most} letters at most")
    return said


class NoteForm:
    name = NOTE
    title = "Something I noticed"

    def __init__(self, today: Callable[[], date]) -> None:
        self._today = today

    def fields(self, conn: Connection) -> Sequence[FormField]:
        rows = conn.execute("select name from item order by id").fetchall()
        return note_fields([row[0] for row in rows], self._today()) if rows else []

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        items = {row[0] for row in conn.execute("select name from item").fetchall()}
        said = " ".join(values.get("said", "").split())
        if not 0 < len(said) <= LONGEST:
            raise SurfaceError(f"Say what you noticed, in {LONGEST} letters at most")
        payload = {
            "item": _chosen(values, "item", items, "a thing"),
            "said": said,
            "noticed_on": read_day(values.get("on", ""), self._today()).isoformat(),
        }
        return Draft(NOTE, payload, affected_rows=1)


class WorkForm:
    name = DONE
    title = "Work I did"

    def __init__(self, today: Callable[[], date]) -> None:
        self._today = today

    def _jobs(self, conn: Connection) -> dict[str, int]:
        rows = conn.execute(
            "select i.name || ': ' || j.name, j.id from job j join item i on i.id = j.item_id"
            " order by j.id desc"
        ).fetchall()
        return {title: id for title, id in reversed(rows)}

    def fields(self, conn: Connection) -> Sequence[FormField]:
        jobs = self._jobs(conn)
        return work_fields([*jobs], self._today()) if jobs else []

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        jobs = self._jobs(conn)
        payload = {
            "job_id": jobs[_chosen(values, "job", jobs, "the work")],
            "done_on": read_day(values.get("on", ""), self._today()).isoformat(),
            "cost_cents": read_cost(values.get("cost", "")),
        }
        return Draft(DONE, payload, affected_rows=1)


class RepairForm:
    name = REPAIR
    title = "Something to repair"

    def __init__(self, today: Callable[[], date]) -> None:
        self._today = today

    def fields(self, conn: Connection) -> Sequence[FormField]:
        return repair_fields()

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        about = short(values, "item", 80, "what it is about")
        payload = {
            "item": about,
            "name": short(values, "name", 80, "what is wrong"),
            "details": short(values, "details", DETAILS, "more about it", least=0),
            "noticed_on": day_or_none(values.get("on", ""), self._today()),
            "estimate_cents": read_cost(values.get("estimate", "")),
        }
        # A new thing is a row of its own, and the card says so.
        rows = 1 if thing(conn, about) else 2
        return Draft(REPAIR, payload, affected_rows=rows)


class JobForm:
    name = JOB
    title = "Work that comes back"

    def __init__(self, today: Callable[[], date]) -> None:
        self._today = today

    def fields(self, conn: Connection) -> Sequence[FormField]:
        return job_fields()

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        found = often(values.get("every", ""))
        if found is None or found[1].strip() or not 1 <= found[0] <= LONGEST_GAP:
            raise SurfaceError("Type how often like this: every 6 months")
        last = values.get("on", "").strip()
        payload = NewJob(
            item=short(values, "item", 80, "what it is about"),
            name=short(values, "name", 80, "what the work is"),
            every_days=found[0],
            risk=cast(Any, _chosen(values, "risk", RISKS, "what is at risk")),
            last_done=read_day(last, self._today()) if last else None,
        )
        if _same_job(conn, payload):
            raise SurfaceError("This job is on the list already")
        rows = 1 + (thing(conn, payload.item) is None) + (payload.last_done is not None)
        return Draft(JOB, payload.model_dump(mode="json"), affected_rows=rows)


class FixedForm:
    name = FIXED
    title = "A repair that is fixed"

    def __init__(self, today: Callable[[], date]) -> None:
        self._today = today

    def _open(self, conn: Connection) -> dict[str, int]:
        rows = conn.execute(
            "select r.id, i.name || ': ' || r.name from repair r join item i on i.id = r.item_id"
            " where not r.fixed order by r.id"
        ).fetchall()
        return dict(
            zip(labels([(id, title) for id, title in rows]), [id for id, _ in rows], strict=True)
        )

    def fields(self, conn: Connection) -> Sequence[FormField]:
        still = self._open(conn)
        return fixed_fields([*still], self._today()) if still else []

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        still = self._open(conn)
        payload = {
            "repair_id": still[_chosen(values, "repair", still, "the repair")],
            "fixed_on": day_or_none(values.get("on", ""), self._today()),
            "cost_cents": read_cost(values.get("cost", "")),
        }
        return Draft(FIXED, payload, affected_rows=1)


def labels(repairs: Sequence[tuple[int, str]]) -> list[str]:
    """What the list of open repairs calls each. Two can have the same words, so the second then
    has its number too."""
    seen: set[str] = set()
    named: list[str] = []
    for id, title in repairs:
        named.append(f"{title} (number {id})" if title in seen else title)
        seen.add(title)
    return named
