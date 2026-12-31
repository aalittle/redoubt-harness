"""What was proposed, what was applied, and what the write log says changed.

For an app that takes a change back, or says what is new. The tables behind it belong to the
harness, and an app has no SQL of its own on them. See docs/adr/0103-no-app-sql.md.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import TupleRow

from redoubt.approvals import Change

Connection = psycopg.Connection[TupleRow]


@dataclass(frozen=True)
class Asked:
    """A proposal that waits for a decision, or that a person said no to."""

    id: UUID
    payload: dict[str, Any]
    waiting: bool  # False: rejected


@dataclass(frozen=True)
class TakenBackBy:
    """The kind of proposal that takes another one back, and the field of its payload that holds
    the other one's id."""

    kind: str
    field: str


@dataclass(frozen=True)
class Applied:
    id: UUID
    payload: dict[str, Any]
    at: datetime  # when it was approved
    by: str  # the name of who approved it
    changes: int  # rows it wrote


@dataclass(frozen=True)
class Written:
    change: Change
    by: UUID
    by_name: str


def asked(conn: Connection, kind: str) -> list[Asked]:
    """Proposals of this kind that wait or were rejected, oldest first. One that ran out of time is
    neither. For not asking a person the same thing again."""
    rows = conn.execute(
        "select id, payload, status = 'pending' from proposal where kind = %s"
        " and (status = 'rejected' or status = 'pending' and expires_at > now())"
        " order by created_at, id",
        (kind,),
    ).fetchall()
    return [Asked(*row) for row in rows]


_STANDS = (
    " p.kind = any(%(kinds)s) and p.status = 'applied' and not exists (select 1 from proposal t"
    " where t.kind = %(back)s and t.status = 'applied' and t.payload ->> %(field)s = p.id::text)"
)


def last_settled(conn: Connection, kinds: Sequence[str]) -> tuple[datetime, str] | None:
    """(when, by whom) the newest change of one of these kinds was approved, or None."""
    row = conn.execute(
        "select a.decided_at, u.display_name"
        " from proposal p join approval a on a.proposal_id = p.id"
        " join membership m on m.id = a.decided_by join app_user u on u.id = m.user_id"
        " where p.kind = any(%s) and p.status = 'applied'"
        " order by a.decided_at desc, p.id limit 1",
        (list(kinds),),
    ).fetchone()
    return None if row is None else (row[0], str(row[1]))


def last_applied(conn: Connection, kind: str, back: TakenBackBy) -> Applied | None:
    """The newest applied proposal of this kind that nobody has taken back."""
    row = conn.execute(
        "select p.id, p.payload, a.decided_at, u.display_name,"
        " (select count(*) from write_log w where w.proposal_id = p.id)"
        " from proposal p join approval a on a.proposal_id = p.id"
        " join membership m on m.id = a.decided_by join app_user u on u.id = m.user_id"
        f" where {_STANDS} order by a.decided_at desc, p.id limit 1".encode(),
        {"kinds": [kind], "back": back.kind, "field": back.field},
    ).fetchone()
    return None if row is None else Applied(*row)


def still_applied(
    conn: Connection, proposal: UUID, kinds: Sequence[str], back: TakenBackBy, *, hold: bool = False
) -> bool:
    """Whether it is of one of these kinds, was applied, and was not taken back.

    With `hold`, it is locked first until the transaction ends, so that two at once can't both find
    that it stands and both take it back."""
    if hold:
        conn.execute("select 1 from proposal where id = %s for update", (proposal,))
    row = conn.execute(
        f"select 1 from proposal p where p.id = %(id)s and {_STANDS}".encode(),
        {"id": proposal, "kinds": list(kinds), "back": back.kind, "field": back.field},
    ).fetchone()
    return row is not None


def taken_back(conn: Connection, proposal: UUID, back: TakenBackBy) -> bool:
    """Whether a person took back what this proposal did."""
    row = conn.execute(
        "select 1 from proposal where kind = %s and status = 'applied' and payload ->> %s = %s",
        (back.kind, back.field, str(proposal)),
    ).fetchone()
    return row is not None


def changes_of(conn: Connection, proposal: UUID) -> list[Change]:
    """Every row this proposal wrote, in the order it wrote them."""
    rows = conn.execute(
        "select target_table, target_id, before, after from write_log where proposal_id = %s"
        " order by id",
        (proposal,),
    ).fetchall()
    return [Change(*row) for row in rows]


def written_at(conn: Connection, proposal: UUID) -> datetime | None:
    """When its rows were written: the time of its transaction, which other rows written in it can
    have too. None if it wrote nothing."""
    row = conn.execute(
        "select max(applied_at) from write_log where proposal_id = %s", (proposal,)
    ).fetchone()
    return None if row is None else row[0]


def last_written(conn: Connection, table: str, row_id: str, field: str) -> datetime | None:
    """When this field of this row was last written, or None if the log has no such change."""
    row = conn.execute(
        "select max(applied_at) from write_log where target_table = %s and target_id = %s"
        " and jsonb_exists(after, %s)",
        (table, row_id, field),
    ).fetchone()
    return None if row is None else row[0]


def changed_since(
    conn: Connection,
    proposal: UUID,
    table: str,
    field: str,
    rows: Sequence[str],
    *,
    but_by: Sequence[str] = (),
) -> set[str]:
    """Which of these rows had this field written after the proposal was applied, even if it has the
    same value again. `but_by` names kinds of proposal that don't count."""
    found = conn.execute(
        "select distinct w.target_id from write_log w left join proposal p on p.id = w.proposal_id"
        " where w.target_table = %(table)s and w.target_id = any(%(rows)s)"
        " and jsonb_exists(w.after, %(field)s) and (p.kind is null or p.kind <> all(%(but)s))"
        " and w.id > (select max(id) from write_log where proposal_id = %(proposal)s)",
        {
            "table": table,
            "rows": list(rows),
            "field": field,
            "but": list(but_by),
            "proposal": proposal,
        },
    ).fetchall()
    return {str(row[0]) for row in found}


# What a member did in this visit is not news to them. Someone else's always is.
NEWS = "%(seen)s < {at} and ({by} <> %(member)s or {at} < %(started)s)"


def written_since(
    conn: Connection, member: UUID, seen: datetime, started: datetime, tables: Sequence[str]
) -> list[Written]:
    """Changes to these tables that are news to this member, oldest first. They last looked at
    `seen`, and this visit began at `started`."""
    rows = conn.execute(
        "select w.target_table, w.target_id, w.before, w.after, w.applied_by, u.display_name"
        " from write_log w join membership m on m.id = w.applied_by join app_user u on u.id ="
        f" m.user_id where w.target_table = any(%(tables)s)"
        f" and {NEWS.format(at='w.applied_at', by='w.applied_by')} order by w.id".encode(),
        {"tables": list(tables), "member": member, "seen": seen, "started": started},
    ).fetchall()
    return [Written(Change(*row[:4]), row[4], row[5]) for row in rows]
