"""What a person decides in the work list: how soon work matters, its place, and what is in its row.

Each change is a proposal that the page approves on the press, because every form here names the
one that takes it back. No model can use a form, so none sets a priority. See ADR 0113 and 0160.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from psycopg import sql
from psycopg.errors import ForeignKeyViolation
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, model_validator

from home_maintenance.house import RISKS, day, dollars
from home_maintenance.log import (
    DETAILS,
    DONE,
    FIXED,
    JOB,
    LONGEST_GAP,
    MOST,
    NOTE,
    PLACES,
    PRIORITIES,
    REPAIR,
    JobForm,
    NoteForm,
    day_or_none,
    item_id,
    read_cost,
    read_day,
    row_of,
    short,
    thing,
)
from home_maintenance.reminders import REMIND, Connection
from redoubt.app import (
    ApplyContext,
    ApplyError,
    Change,
    ProposalKind,
    TakenBackBy,
    changes_of,
    still_applied,
)
from redoubt.app.screens import Draft, Form, FormField, SurfaceError

PLACED, EDITED, REOPENED, TAKEN_BACK = "work_placed", "work_edited", "work_reopened", "taken_back"
REMOVED = "repair_removed"
UNDOES = TakenBackBy(TAKEN_BACK, "change")
ADDS = (DONE, FIXED, REPAIR, JOB, NOTE, REMIND.name)  # what adds to the log, by hand or in the chat
CAN_UNDO = (PLACED, EDITED, REOPENED, REMOVED, *ADDS)

Priority = Literal["now", "soon", "minor"]
UNSET = "Not set"
WHO = {"us": "Ourselves", "hired": "Hire someone"}
NOBODY = "Not decided"
NO_DAY = "No date"
SEASONS = {5: "Spring", 8: "Summer", 11: "Fall"}  # by the month each ends in
TABLES = {"R": "repair", "J": "job", "W": "work"}
ROW = r"^[RJW][1-9][0-9]{0,8}$"
DIGITS = 200  # of a place in the list. A model's SQL can read 1,000
GONE = "This isn't in the log any more. Load the page again"
SINCE = "This was changed since, so nothing was undone. Change it in the list instead"


class Placed(BaseModel):
    """Work goes to a group, before another row in it or at its end."""

    model_config = ConfigDict(extra="forbid")

    row: str = Field(pattern=r"^[RJ][1-9][0-9]{0,8}$")
    priority: Priority | None
    before: str | None = Field(default=None, pattern=r"^[RJ][1-9][0-9]{0,8}$")


class Edited(BaseModel):
    """One thing about one row. `value` is as `_columns` reads it, and None is "nobody knows"."""

    model_config = ConfigDict(extra="forbid")

    row: str = Field(pattern=ROW)
    field: str  # one of `FIELDS` for its kind of row
    value: str | None

    @model_validator(mode="after")
    def _fits(self) -> "Edited":
        if self.field not in FIELDS[self.row[0]]:
            raise ValueError(f"this row has no {self.field}")
        if self.field == "item":
            if not self.value or len(self.value) > 80:
                raise ValueError("a thing has a name of 1 to 80 letters")
        else:
            _columns(self.row[0], self.field, self.value)
        return self


class Reopened(BaseModel):
    model_config = ConfigDict(extra="forbid")

    row: str = Field(pattern=r"^[RW][1-9][0-9]{0,8}$")


class Removed(BaseModel):
    """A repair that is a mistake, is there twice, or won't be done."""

    model_config = ConfigDict(extra="forbid")

    row: str = Field(pattern=r"^R[1-9][0-9]{0,8}$")


class TakenBack(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change: UUID


FIELDS = {
    "R": {
        *("name", "item", "details", "noticed_on", "estimate_cents", "do_by", "who"),
        *("done_on", "cost_cents"),
    },
    "J": {"name", "item", "details", "every_days", "risk", "who"},
    "W": {"done_on", "cost_cents"},
}


def _columns(kind: str, field: str, value: str | None) -> dict[str, Any]:
    """The columns that a value is stored in. Raises ValueError for one that can't be right."""
    if field == "do_by":
        if value is None:
            return {"do_by": None, "do_by_span": None}
        span, _, on = value.partition(" ")
        last = date.fromisoformat(on)
        next_day = last + timedelta(days=1)
        ends = {"month": True, "season": last.month in SEASONS, "year": last.month == 12}
        if next_day.day != 1 or not ends.get(span):
            raise ValueError("no month, season or year ends on that day")
        return {"do_by": on, "do_by_span": span}
    column = "fixed_on" if (kind, field) == ("R", "done_on") else field
    if value is None:
        # The next day of work that comes back is worked out from the last one.
        if field in ("name", "every_days", "risk") or column == "done_on":
            raise ValueError(f"{field} can't be empty")
        return {column: "" if field == "details" else None}
    if field in ("noticed_on", "done_on"):
        return {column: date.fromisoformat(value).isoformat()}
    if field in ("estimate_cents", "cost_cents", "every_days"):
        least, most = (1, LONGEST_GAP) if field == "every_days" else (0, MOST)
        if not re.fullmatch("[0-9]{1,12}", value) or not least <= int(value) <= most:
            raise ValueError(f"{field} is from {least} to {most}")
        return {column: int(value)}
    known = {"who": tuple(WHO), "risk": RISKS}.get(field)
    if known is not None and value not in known:
        raise ValueError(f"{field} is one of {', '.join(known)}")
    if field in ("name", "details") and not 0 < len(value) <= (80 if field == "name" else DETAILS):
        raise ValueError(f"{field} is empty or too long")
    return {column: value}


def span_label(span: str, last: date) -> str:
    """January 2027, Spring 2027, or 2027."""
    if span == "year":
        return str(last.year)
    return f"{SEASONS[last.month] if span == 'season' else f'{last:%B}'} {last.year}"


def spans(today: date) -> dict[str, str]:
    """The days to choose from, as a person says them, and how each is stored. This month is one
    until its last week."""

    def last_of(year: int, month: int) -> date:
        year, month = year + month // 12, month % 12 + 1
        return date(year, month, 1) - timedelta(days=1)

    first = today.year, today.month
    months = [last_of(*first)] if (last_of(*first) - today).days >= 7 else []
    months.append(last_of(today.year + today.month // 12, today.month % 12 + 1))
    ahead = [last_of(year, month) for year in (first[0], first[0] + 1) for month in SEASONS]
    seasons = [one for one in ahead if one > today][:3]
    found = [("month", one) for one in months] + [("season", one) for one in seasons]
    year = seasons[-1].year + (seasons[-1].month == 11)  # after a fall, that year is over
    found += [("year", date(one, 12, 31)) for one in (year, year + 1)]
    return {span_label(span, last): f"{span} {last.isoformat()}" for span, last in found}


def _split(row: str) -> tuple[str, int]:
    return TABLES[row[0]], int(row[1:])


def _title(conn: Connection, row: str) -> str | None:
    table, id = _split(row)
    joined = "work w join job t on t.id = w.job_id" if table == "work" else f"{table} t"
    found = conn.execute(
        f"select i.name || ': ' || t.name from {joined} join item i on i.id = t.item_id"
        f" where {'w' if table == 'work' else 't'}.id = %s".encode(),
        (id,),
    ).fetchone()
    return None if found is None else str(found[0])


def _write(conn: Connection, table: str, id: int, values: Mapping[str, Any]) -> list[Change]:
    """Set these columns of one row. What was in them is in the change, so it can be taken back."""
    now = row_of(conn, table, id, hold=True)
    if now is None:
        raise ApplyError(GONE)
    put = sql.SQL("update {} set {} where id = %s").format(
        sql.Identifier(table),
        sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(name)) for name in values),
    )
    conn.execute(put, (*values.values(), id))
    after = row_of(conn, table, id) or {}
    if after == now:
        return []  # approving what changes nothing is refused
    return [
        Change(table, str(id), {name: now[name] for name in values}, {n: after[n] for n in values})
    ]


# --- where work stands ---


def _say_placed(conn: Connection, payload: Placed) -> Sequence[tuple[str, str]]:
    said = [
        ("Work", _title(conn, payload.row) or "not in the log any more"),
        ("Priority", PRIORITIES.get(payload.priority or "", UNSET)),
    ]
    if payload.before is not None:
        said.append(("Before", _title(conn, payload.before) or "not in the log any more"))
    return said


def _new_ranks(conn: Connection, payload: Placed) -> dict[str, str]:
    """The place of each row that has to be written. A place is a number between two others, so
    that is one row, unless there is no room: two rows can have the same place once a change was
    taken back, and each move into the same spot adds a digit. Then all are numbered again."""
    places = {
        str(row): (bool(fixed), group, rank)
        for row, fixed, group, rank in conn.execute(PLACES.encode()).fetchall()
    }
    if payload.row not in places:
        raise ApplyError(GONE)
    if places.pop(payload.row)[0]:
        raise ApplyError("This is done, so it has no place in the list")
    order = sorted(places, key=lambda row: (places[row][2], row))  # as the work list sorts them
    if payload.before is None:
        last = places[order[-1]][2] if order else Decimal(0)
        return {payload.row: f"{last.to_integral_value() + 1:f}"}
    if places.get(payload.before, (True, None))[:2] != (False, payload.priority):
        raise ApplyError("The list was changed since. Load the page again")
    at = order.index(payload.before)
    high = places[payload.before][2]
    if at == 0:
        return {payload.row: f"{high.to_integral_value() - 1:f}"}
    low = places[order[at - 1]][2]
    # The database keeps every digit, where Python would round.
    found = conn.execute("select ((%s::numeric + %s) * 0.5)::text", (low, high)).fetchone()
    assert found is not None
    if low < high and len(found[0]) <= DIGITS:
        return {payload.row: found[0]}
    order.insert(at, payload.row)
    ranks = {row: str(number) for number, row in enumerate(order, 1)}
    return {
        row: rank for row, rank in ranks.items() if row not in places or places[row][2] != int(rank)
    }


def _place(conn: Connection, context: ApplyContext, payload: Placed) -> Sequence[Change]:
    changes: list[Change] = []
    for row, rank in _new_ranks(conn, payload).items():
        chosen = {"priority": payload.priority} if row == payload.row else {}
        changes += _write(conn, *_split(row), {**chosen, "rank": rank})
    return changes


# --- what is in a row ---


def _known(field: str, value: str | None) -> str:
    if value is None:
        return "not known"
    if field in ("estimate_cents", "cost_cents"):
        return dollars(Decimal(value) / 100)
    if field == "do_by":
        span, _, on = value.partition(" ")
        return span_label(span, date.fromisoformat(on))
    if field in ("noticed_on", "done_on"):
        return day(date.fromisoformat(value))
    return f"{value} days" if field == "every_days" else WHO.get(value, value)


CALLED = {
    "name": "What it is called",
    "item": "Thing in the house",
    "details": "More about it",
    "noticed_on": "Noticed",
    "estimate_cents": "Estimate",
    "do_by": "Do by",
    "who": "Who does it",
    "every_days": "Comes back every",
    "risk": "If it waits",
    "done_on": "Done",
    "cost_cents": "Cost",
}


def _say_edited(conn: Connection, payload: Edited) -> Sequence[tuple[str, str]]:
    return [
        ("Work", _title(conn, payload.row) or "not in the log any more"),
        (CALLED[payload.field], _known(payload.field, payload.value)),
    ]


def _edit(conn: Connection, context: ApplyContext, payload: Edited) -> Sequence[Change]:
    table, id = _split(payload.row)
    now = row_of(conn, table, id, hold=True)
    if now is None:
        raise ApplyError(GONE)
    if payload.field == "item":
        item, made = item_id(conn, payload.value or "")
        return [*made, *_write(conn, table, id, {"item_id": item})]
    if table == "repair" and payload.field in ("done_on", "cost_cents") and not now["fixed"]:
        raise ApplyError("This isn't done, so it has no day and no cost yet")
    if table == "work" and payload.field == "done_on":
        _only_time(conn, int(now["job_id"]), payload.value or "", but=id)
    return _write(conn, table, id, _columns(payload.row[0], payload.field, payload.value))


def _only_time(conn: Connection, job: int, on: str, but: int = 0) -> None:
    twice = "select from work where job_id = %s and done_on = %s and id <> %s"
    if conn.execute(twice, (job, on, but)).fetchone() is not None:
        raise ApplyError("This work is in the log for that day already")


# --- not done after all, and Undo ---


def _say_reopened(conn: Connection, payload: Reopened) -> Sequence[tuple[str, str]]:
    return [("Work", _title(conn, payload.row) or "not in the log any more"), ("Now", "not done")]


def _reopen(conn: Connection, context: ApplyContext, payload: Reopened) -> Sequence[Change]:
    table, id = _split(payload.row)
    if table == "repair":
        return _write(conn, table, id, {"fixed": False, "fixed_on": None, "cost_cents": None})
    now = row_of(conn, table, id, hold=True)
    if now is None:
        raise ApplyError(GONE)
    conn.execute("delete from work where id = %s", (id,))
    return [Change(table, str(id), now, None)]


REMINDERS = "select id::text from reminder where repair_id = %s order by id"


def _say_removed(conn: Connection, payload: Removed) -> Sequence[tuple[str, str]]:
    many = len(conn.execute(REMINDERS, (int(payload.row[1:]),)).fetchall())
    said = [("Remove", _title(conn, payload.row) or "not in the log any more")]
    if many:
        said.append(("With it", "1 reminder" if many == 1 else f"{many} reminders"))
    return said


def _remove(conn: Connection, context: ApplyContext, payload: Removed) -> Sequence[Change]:
    """The row goes, and all of it is in the write log. Its reminders go too, as they are about
    nothing without it. The thing in the house stays, with what was noticed about it."""
    id = int(payload.row[1:])
    now = row_of(conn, "repair", id, hold=True)  # held first, so no reminder can be added meanwhile
    if now is None:
        raise ApplyError(GONE)
    if now["fixed"]:
        raise ApplyError("This is done, so it stays in the log")
    named = conn.execute("select name from item where id = %s", (now["item_id"],)).fetchone()
    assert named is not None
    changes: list[Change] = []
    for [reminder] in conn.execute(REMINDERS, (id,)).fetchall():
        changes.append(Change("reminder", reminder, row_of(conn, "reminder", reminder), None))
    conn.execute("delete from reminder where repair_id = %s", (id,))
    conn.execute("delete from repair where id = %s", (id,))
    # The name too: once nothing is about the thing, an Undo of what added it can take it away.
    return [*changes, Change("repair", str(id), {**now, "item": named[0]}, None)]


def _say_taken_back(conn: Connection, payload: TakenBack) -> Sequence[tuple[str, str]]:
    many = len(changes_of(conn, payload.change))
    return [("Undo", "1 change in the work list" if many == 1 else f"{many} changes")]


def _can_take_back(conn: Connection, change: UUID, hold: bool = False) -> list[Change]:
    """What has to be put back. Raises ApplyError if any of it is not as the change left it."""
    if not still_applied(conn, change, CAN_UNDO, UNDOES, hold=hold):
        raise ApplyError("This was undone already, or it can't be undone")
    changes = changes_of(conn, change)
    for one in changes:
        if one.table not in ("item", "reminder", "noticed", *TABLES.values()):
            raise ApplyError("This can't be undone")
        now = row_of(conn, one.table, one.row_id, hold)
        if one.after is None:
            if now is not None:
                raise ApplyError(SINCE)
        elif now is None or any(now.get(name) != value for name, value in one.after.items()):
            raise ApplyError(SINCE)
        elif one.before is None and set(now) != set(one.after):
            raise ApplyError(SINCE)  # added before there was an Undo, or before a new column
    return changes


def _take_back(conn: Connection, context: ApplyContext, payload: TakenBack) -> Sequence[Change]:
    done: list[Change] = []
    for one in reversed(_can_take_back(conn, payload.change, hold=True)):
        if one.after is None:
            assert one.before is not None
            if one.table == "work":
                _only_time(conn, one.before["job_id"], one.before["done_on"])
            before = dict(one.before)
            if "item" in before:
                before["item_id"], made = item_id(conn, before.pop("item"))
                done += made
            conn.execute(
                sql.SQL(
                    "insert into {0} select * from jsonb_populate_record(null::{0}, %s)"
                ).format(sql.Identifier(one.table)),
                (Jsonb(before),),
            )
            done.append(Change(one.table, one.row_id, None, before))
            continue
        id: Any = one.row_id if one.table == "reminder" else int(one.row_id)
        if one.before is not None:
            if one.table == "work" and "done_on" in one.before:
                job = (row_of(conn, "work", id) or {})["job_id"]
                _only_time(conn, job, one.before["done_on"], but=id)
            try:
                with conn.transaction():
                    done += _write(conn, one.table, id, one.before)
            except ForeignKeyViolation:
                raise ApplyError("The thing it was about is not in the log any more") from None
        else:
            try:
                with conn.transaction():
                    gone = sql.SQL("delete from {} where id = %s").format(sql.Identifier(one.table))
                    conn.execute(gone, (id,))
            except ForeignKeyViolation:
                if one.table == "item":
                    continue  # something else is about this thing by now, so it stays
                raise ApplyError(
                    "There is a reminder for this, or something else in the log that needs it"
                ) from None
            done.append(Change(one.table, one.row_id, one.after, None))
    return done


KINDS = {
    kind.name: kind
    for kind in (
        ProposalKind(PLACED, Placed, "household", _place, _say_placed),
        ProposalKind(EDITED, Edited, "household", _edit, _say_edited),
        ProposalKind(REOPENED, Reopened, "household", _reopen, _say_reopened),
        ProposalKind(REMOVED, Removed, "household", _remove, _say_removed),
        ProposalKind(TAKEN_BACK, TakenBack, "household", _take_back, _say_taken_back),
    )
}


# --- the forms, which only the work list fills in ---


def _key(names: Mapping[str, str], label: str, what: str) -> str | None:
    """The page sends what it shows, and anything can be sent."""
    for key, name in names.items():
        if name == label:
            return key
    raise SurfaceError(f"Choose {what} from the list")


def _row(conn: Connection, values: Mapping[str, str], kinds: str = "RJ") -> tuple[str, str]:
    """The row and its title."""
    row = values.get("row", "")
    if not re.fullmatch(ROW, row) or row[0] not in kinds:
        raise SurfaceError(GONE)
    if (title := _title(conn, row)) is None:
        raise SurfaceError(GONE)
    return row, title


def _priority(label: str) -> str | None:
    return None if label == UNSET else _key(PRIORITIES, label, "a priority")


class _Unlisted:
    """A form of the work list. The page has a place for it there, and in no list of forms."""

    title = "Work list"

    def __init__(self, today: Callable[[], date]) -> None:
        self._today = today

    def fields(self, conn: Connection) -> Sequence[FormField]:
        return []


class PlaceForm(_Unlisted):
    name = PLACED

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        row, title = _row(conn, values)
        priority = _priority(values.get("group", ""))
        before = values.get("before") or None
        if before is not None:
            before, _ = _row(conn, {"row": before})
        if before == row:
            raise SurfaceError("It stands there already.")
        table, id = _split(row)
        if (row_of(conn, table, id) or {}).get("priority") == priority:
            said = f"{title} has a new place in the list."
        elif priority is None:
            said = f"{title} has no priority now."
        else:
            said = f"{title} is under {PRIORITIES[priority]}."
        payload = {"row": row, "priority": priority, "before": before}
        try:
            writes = len(_new_ranks(conn, Placed.model_validate(payload)))
        except ApplyError as error:
            raise SurfaceError(str(error)) from None
        return Draft(PLACED, payload, writes, undo=TAKEN_BACK, said=said, mendable=True)


class EditForm(_Unlisted):
    name = EDITED

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        row, title = _row(conn, values, "RJW")
        field, typed = values.get("field", ""), values.get("value", "")
        if field not in FIELDS[row[0]]:
            raise SurfaceError("That can't be changed here.")
        value, said = self._read(field, typed, title, comes_back=row[0] != "R")
        if field == "item":
            assert value is not None
            there = thing(conn, value)
            table, id = _split(row)
            if there is not None and there[0] == (row_of(conn, table, id) or {}).get("item_id"):
                raise SurfaceError(f"It is under {there[1]} already.")
            said = f"{title.removeprefix(title.split(': ')[0] + ': ')} is under {value} now."
            return Draft(
                EDITED,
                {"row": row, "field": field, "value": value if there is None else there[1]},
                1 if there else 2,
                undo=TAKEN_BACK,
                said=said,
                mendable=True,
            )
        if field == "done_on" and row[0] == "W" and value is not None:
            self._no_other(conn, int(row[1:]), value)
        table, id = _split(row)
        now = row_of(conn, table, id) or {}
        if all(now.get(name) == one for name, one in _columns(row[0], field, value).items()):
            raise SurfaceError("That is what it says already")
        payload = {"row": row, "field": field, "value": value}
        # What was written about it is long, and gone once it is written over. A date that
        # has passed can't be chosen again.
        was = f"{now.get('do_by_span')} {now['do_by']}" if now.get("do_by") else None
        passed = was is not None and was not in spans(self._today()).values()
        mendable = field != "details" and not (field == "do_by" and passed)
        return Draft(EDITED, payload, 1, undo=TAKEN_BACK, said=said, mendable=mendable)

    def _no_other(self, conn: Connection, id: int, on: str) -> None:
        try:
            _only_time(conn, int((row_of(conn, "work", id) or {}).get("job_id", 0)), on, id)
        except ApplyError as error:
            raise SurfaceError(str(error)) from None

    def _read(self, field: str, typed: str, title: str, comes_back: bool) -> tuple[str | None, str]:
        """What was typed or chosen, as it is stored, and what is so once it is saved."""
        today = self._today()
        if field == "name":
            return short({field: typed}, field, 80, "what it is"), f"{title} has a new name."
        if field == "item":
            return short({field: typed}, field, 80, "which thing it is"), ""
        if field == "details":
            said = short({field: typed}, field, DETAILS, "more about it", least=0)
            return said or None, f"What there is to know about {title} is saved."
        if field in ("estimate_cents", "cost_cents"):
            cents = read_cost(typed)
            what = "estimate" if field == "estimate_cents" else "cost"
            if cents is None:
                return None, f"{title} has no {what} now."
            amount = dollars(Decimal(cents) / 100)
            verb = f"could cost about {amount}" if what == "estimate" else f"cost {amount}"
            return str(cents), f"{title} {verb}."
        if field == "noticed_on":
            on = day_or_none(typed, today)
            when = (
                "on a day that nobody knows" if on is None else f"on {day(date.fromisoformat(on))}"
            )
            return on, f"{title} was noticed {when}."
        if field == "done_on":
            if not comes_back and not typed.strip():
                return None, f"{title} was done on a day that nobody knows."
            done = read_day(typed, today)
            return done.isoformat(), f"{title} was done on {day(done)}."
        if field == "do_by":
            if typed == NO_DAY:
                return None, f"{title} has no date now."
            if typed not in (known := spans(today)):
                raise SurfaceError("Choose a day from the list")
            return known[typed], f"{title} is to be done by {typed}."
        if field == "who":
            if typed == NOBODY:
                return None, f"Nobody is chosen for {title} now."
            return _key(WHO, typed, "who does it"), f"Who does it, for {title}: {typed.lower()}."
        if field == "risk":
            risk = _key({one: one.capitalize() for one in RISKS}, typed, "what is at risk")
            return risk, f"If {title} waits, the risk is {risk}."
        count = re.fullmatch(r"\s*([0-9]{1,5})\s*(days?)?\s*", typed)
        if count is None or not 1 <= int(count[1]) <= LONGEST_GAP:
            raise SurfaceError(f"Type a number of days, from 1 to {LONGEST_GAP:,}")
        return str(int(count[1])), f"{title} comes back every {int(count[1])} days."


class DoneForm(_Unlisted):
    """Done today, with a cost that nobody has said yet. Both can be changed under Done."""

    name = "work_list_done"

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        row, title = _row(conn, values)
        today, (table, id) = self._today(), _split(row)
        now = row_of(conn, table, id) or {}
        if table == "repair":
            if now.get("fixed"):
                raise SurfaceError("This is done already.")
            payload = {"repair_id": id, "fixed_on": today.isoformat(), "cost_cents": None}
            said = f"{title} is done. You can add what it cost under Done."
            return Draft(FIXED, payload, 1, undo=TAKEN_BACK, said=said, mendable=True)
        try:
            _only_time(conn, id, today.isoformat())
        except ApplyError as error:
            raise SurfaceError(str(error)) from None
        next_time = day(today + timedelta(days=int(now["every_days"])))
        payload = {"job_id": id, "done_on": today.isoformat(), "cost_cents": None}
        said = f"{title} is done. It comes back on {next_time}."
        return Draft(DONE, payload, 1, undo=TAKEN_BACK, said=said, mendable=True)


class ReopenForm(_Unlisted):
    name = REOPENED

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        row, title = _row(conn, values, "RW")
        said = f"{title} is no longer marked as done."
        return Draft(REOPENED, {"row": row}, 1, undo=TAKEN_BACK, said=said)


class RemoveForm(_Unlisted):
    name = REMOVED

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        row, title = _row(conn, values, "R")
        id = int(row[1:])
        if (row_of(conn, "repair", id) or {}).get("fixed"):
            raise SurfaceError("This is done, so it stays in the log")
        reminders = len(conn.execute(REMINDERS, (id,)).fetchall())
        said = f"{title} is removed{', with its reminder' if reminders else ''}."
        return Draft(REMOVED, {"row": row}, 1 + reminders, undo=TAKEN_BACK, said=said)


class NewWorkForm(_Unlisted):
    """A repair, with a priority, from the list itself."""

    name = "work_list_add"

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        about = short(values, "item", 80, "which thing in the house it is")
        there = thing(conn, about)
        name = short(values, "name", 80, "what is wrong")
        payload = {
            "item": about,
            "name": name,
            "noticed_on": self._today().isoformat(),
            "estimate_cents": read_cost(values.get("estimate", "")),
            "priority": _priority(values.get("priority", UNSET)),
        }
        said = f"{about if there is None else there[1]}: {name} is on the list."
        writes = 1 if there else 2
        return Draft(REPAIR, payload, writes, undo=TAKEN_BACK, said=said, mendable=True)


class NewJobForm(JobForm):
    """Work that comes back, from the list itself. What a model drafts goes through `JobForm`, and
    waits in Review."""

    name = "work_list_add_job"

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        asked = super().draft(conn, values)
        last = asked.payload["last_done"]
        due = self._today()
        if last is not None:
            due = date.fromisoformat(last) + timedelta(days=asked.payload["every_days"])
        when = "due now" if due <= self._today() else f"due on {day(due)}"
        said = f"{asked.payload['item']}: {asked.payload['name']} is on the list. It is {when}."
        return replace(asked, undo=TAKEN_BACK, said=said)


class NewNoteForm(NoteForm):
    """Something that a person noticed. It is in the log at once, and the agents read it."""

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        asked = super().draft(conn, values)
        said = f"The note about {asked.payload['item']} is in the log."
        return replace(asked, undo=TAKEN_BACK, said=said)


class TakeBackForm(_Unlisted):
    name = TAKEN_BACK

    def draft(self, conn: Connection, values: Mapping[str, str]) -> Draft:
        try:
            change = UUID(values.get("change", ""))
            _can_take_back(conn, change)
        except (ValueError, ApplyError) as error:
            why = str(error) if isinstance(error, ApplyError) else "There is no such change"
            raise SurfaceError(why) from None
        return Draft(TAKEN_BACK, {"change": str(change)})


def add_fields() -> list[FormField]:
    return [
        FormField("item", "Thing in the house", example="Roof"),
        FormField("name", "What is wrong", example="Two shingles are missing"),
        FormField("priority", "Priority", options=(UNSET, *PRIORITIES.values()), default=UNSET),
        FormField("estimate", "Estimate", required=False, example="400"),
    ]


def forms(today: Callable[[], date]) -> list[Form]:
    return [
        PlaceForm(today),
        EditForm(today),
        DoneForm(today),
        ReopenForm(today),
        RemoveForm(today),
        NewWorkForm(today),
        NewJobForm(today),
        NewNoteForm(today),
        TakeBackForm(today),
    ]
