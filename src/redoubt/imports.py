"""The record of each import. A person who runs one has approved it, so its writes are logged
against the import and not against a proposal. See docs/adr/0103-no-app-sql.md.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import TupleRow
from psycopg.types.json import Jsonb

from redoubt.approvals import Change
from redoubt.history import NEWS

Connection = psycopg.Connection[TupleRow]


@dataclass(frozen=True)
class Imported:
    id: UUID
    by: UUID
    by_name: str


def start_import(
    conn: Connection, by: UUID, file_sha256: str, profile: str, rows_seen: int
) -> UUID:
    """Record an import before its rows go in, so that they can point at it. `profile` is the app's
    name for how the file was read."""
    row = conn.execute(
        "insert into import_batch"
        " (imported_by, file_sha256, profile, rows_seen, rows_added, rows_superseded)"
        " values (%s, %s, %s, %s, 0, 0) returning id",
        (by, file_sha256, profile, rows_seen),
    ).fetchone()
    assert row is not None  # it inserts one row, or raises
    return row[0]


def log_import(conn: Connection, batch: UUID, change: Change) -> None:
    """Log one row that this import wrote, as by the person who runs it."""
    logged = conn.execute(
        "insert into write_log (import_batch, applied_by, target_table, target_id, before, after)"
        " select id, imported_by, %s, %s, %s, %s from import_batch where id = %s",
        (
            change.table,
            change.row_id,
            None if change.before is None else Jsonb(change.before),
            None if change.after is None else Jsonb(change.after),
            batch,
        ),
    )
    if logged.rowcount != 1:  # a write that is not in the log must not stay
        raise RuntimeError("there is no such import to log a change of")


def finish_import(
    conn: Connection,
    batch: UUID,
    *,
    added: int,
    superseded: int,
    summary: Mapping[str, Any] | None = None,
) -> None:
    """Record what came of it. The summary goes in the write log: counts and names, no rows."""
    conn.execute(
        "update import_batch set rows_added = %s, rows_superseded = %s where id = %s",
        (added, superseded, batch),
    )
    if summary is not None:
        log_import(conn, batch, Change("import_batch", str(batch), None, dict(summary)))


def files_added(conn: Connection, hashes: Collection[str]) -> set[str]:
    """Which of these files have been imported, by the SHA-256 of what they hold. One that the write
    log says was taken out again is not among them, unless it was added once more after that."""
    rows = conn.execute(
        "select distinct b.file_sha256 from import_batch b where b.file_sha256 = any(%s)"
        " and not exists (select 1 from write_log o where o.target_table = 'import_batch'"
        " and o.target_id = b.id::text and o.proposal_id is not null)",
        (list(hashes),),
    )
    return {str(row[0]) for row in rows}


def changes_of_import(conn: Connection, batch: UUID) -> list[Change]:
    """Every change that was logged for this import, in the order it was made."""
    rows = conn.execute(
        "select target_table, target_id, before, after from write_log where import_batch = %s"
        " order by id",
        (batch,),
    ).fetchall()
    return [Change(*row) for row in rows]


def written_after_import(conn: Connection, batch: UUID, table: str) -> dict[str, set[str]]:
    """Each row of this table that was written after the import: its id, and which of its fields.
    For taking an import back without losing what came after it."""
    rows = conn.execute(
        "select target_id, before, after from write_log where target_table = %s"
        " and id > (select max(id) from write_log where import_batch = %s)",
        (table, batch),
    ).fetchall()
    found: dict[str, set[str]] = {}
    for row_id, before, after in rows:
        found.setdefault(str(row_id), set()).update(before or {}, after or {})
    return found


def skipped_later(conn: Connection, batch: UUID) -> list[UUID]:
    """Later imports that left rows of their file out, because those were in already. They may
    be rows of this one. One that the write log says was taken out again does not count."""
    rows = conn.execute(
        "select b.id from import_batch b join write_log w on w.import_batch = b.id"
        " and w.target_table = 'import_batch' where b.rows_added < b.rows_seen"
        " and w.id > (select max(id) from write_log where import_batch = %s)"
        " and not exists (select 1 from write_log o where o.target_table = 'import_batch'"
        " and o.target_id = b.id::text and o.proposal_id is not null) order by w.id",
        (batch,),
    ).fetchall()
    return [row[0] for row in rows]


def import_profiles(conn: Connection) -> dict[UUID, str]:
    """How the file of each import was read."""
    return {row[0]: row[1] for row in conn.execute("select id, profile from import_batch")}


def imports_since(
    conn: Connection, member: UUID, seen: datetime, started: datetime
) -> list[Imported]:
    """Imports that are news to this member, oldest first, as `written_since` has it."""
    rows = conn.execute(
        "select b.id, b.imported_by, u.display_name from import_batch b"
        " join membership m on m.id = b.imported_by join app_user u on u.id = m.user_id"
        f" where {NEWS.format(at='b.imported_at', by='b.imported_by')}"
        " order by b.imported_at, b.id".encode(),
        {"member": member, "seen": seen, "started": started},
    ).fetchall()
    return [Imported(*row) for row in rows]
