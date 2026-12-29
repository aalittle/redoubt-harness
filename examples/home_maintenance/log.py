"""What a person adds to the house log: something they noticed, or work that was done.

Each is a proposal, like the agent's reminder, so it is saved once a person approves it.
"""

import re
from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, ConfigDict, Field

from home_maintenance.house import day, dollars
from home_maintenance.reminders import Connection
from redoubt.app import ApplyContext, ApplyError, Change, ProposalKind
from redoubt.app.screens import Draft, FormField, SurfaceError

MOST = 1_000_000_00  # cents. More than this is a slip of the keyboard
LONGEST = 300  # letters in a note
NOTE = "note"
DONE = "work_done"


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


def _say_noticed(conn: Connection, payload: Noticed) -> Sequence[tuple[str, str]]:
    return [("About", payload.item), ("Noticed", payload.said), ("Day", day(payload.noticed_on))]


def _add_note(conn: Connection, context: ApplyContext, payload: Noticed) -> Sequence[Change]:
    row = conn.execute(
        "insert into noticed (item_id, noticed_on, said) select id, %s, %s from item"
        " where name = %s returning id",
        (payload.noticed_on, payload.said, payload.item),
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
    cents = payload.cost_cents
    return [
        ("Work", "not in the log any more" if row is None else row[0]),
        ("Done", day(payload.done_on)),
        ("Cost", "not known" if cents is None else dollars(Decimal(cents) / 100)),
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
    return [Change("work", str(row[0]), None, payload.model_dump(mode="json"))]


KINDS = {
    kind.name: kind
    for kind in (
        ProposalKind(NOTE, Noticed, "household", _add_note, _say_noticed),
        ProposalKind(DONE, WorkDone, "household", _add_work, _say_done),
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
