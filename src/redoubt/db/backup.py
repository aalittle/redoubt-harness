"""A copy of the household's data in one file, and putting it into an empty database.

It is made over the app's own connection, so it needs no superuser, no Docker and no program next
to Python. Members' notes are left out: their text may be in one place only (rule 11 in CLAUDE.md),
and a note that someone erased must not live on in a file.
"""

import json
import os
import zipfile
from collections.abc import Generator, Sequence
from contextlib import ExitStack, contextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.pq import TransactionStatus
from psycopg.rows import TupleRow

from redoubt.db.settings import SUPERUSER, DbSettings

Connection = psycopg.Connection[TupleRow]
FORMAT = 1
ABOUT = "backup.json"
# The notes and the chats, each for one member alone, and the log of the notes, which would name
# notes that are not there. The other two say how this database was set up, and the one that a
# backup goes into has its own.
LEFT_OUT = (
    *("memory_entry", "memory_change", "chat", "chat_turn"),
    *("schema_migrations", "installed_app"),
)


class BackupError(Exception):
    """The backup was not saved, or not restored. The message is safe to show."""


def backup_dir(trace_root: Path) -> Path:
    """`backups`, beside the traces. REDOUBT_BACKUP_DIR names another place."""
    return Path(os.environ.get("REDOUBT_BACKUP_DIR", trace_root.parent / "backups"))


# The harness's schema and each pack's. No name is in two of them: the audit refuses that.
_OURS = " c.relkind = 'r' and (n.nspname = 'public' or starts_with(n.nspname, 'pack_'))"


def _places(conn: Connection) -> dict[str, tuple[str, str]]:
    """Which schema each table is in, and who owns it."""
    rows = conn.execute(
        "select c.relname, n.nspname, pg_get_userbyid(c.relowner) from pg_class c"
        " join pg_namespace n on n.oid = c.relnamespace where" + _OURS
    ).fetchall()
    if len({row[0] for row in rows}) != len(rows):
        raise BackupError("two tables have the same name")
    return {str(table): (str(schema), str(owner)) for table, schema, owner in rows}


def _tables(conn: Connection) -> dict[str, list[str]]:
    """Every table to copy, and its columns in order."""
    rows = conn.execute(
        "select c.relname, a.attname from pg_class c join pg_attribute a on a.attrelid = c.oid"
        " join pg_namespace n on n.oid = c.relnamespace where" + _OURS + ""
        " and a.attnum > 0 and not a.attisdropped and c.relname <> all(%s)"
        " and a.attgenerated = ''"  # the database works these out again, and takes no copy
        " order by c.relname, a.attnum",
        (list(LEFT_OUT),),
    ).fetchall()
    tables: dict[str, list[str]] = {}
    for table, column in rows:
        tables.setdefault(str(table), []).append(str(column))
    return tables


def _copy(schema: str, table: str, columns: Sequence[str], way: str) -> sql.Composed:
    return sql.SQL("copy {} ({}) " + way).format(  # pyright: ignore[reportArgumentType]
        sql.Identifier(schema, table), sql.SQL(", ").join(map(sql.Identifier, columns))
    )


def save_backup(conn: Connection, folder: Path) -> Path:
    """Write the file, read it back, and only then give it its name. `conn` must be idle."""
    if conn.info.transaction_status != TransactionStatus.IDLE:
        raise RuntimeError("a backup needs a connection with no open transaction")
    now = datetime.now(UTC)
    path = folder / f"redoubt-{now:%Y-%m-%d-%H%M%S}-{uuid4().hex[:6]}.zip"
    part = path.with_suffix(".part")
    try:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Only this user may read it: it is everything the household imported.
        with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
            with zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as saved, conn.transaction():
                # One moment for all tables, whatever else is being written.
                conn.execute("set transaction isolation level repeatable read, read only")
                tables, places = _tables(conn), _places(conn)
                counts: dict[str, int] = {}
                for table, columns in tables.items():
                    with (
                        conn.cursor() as cursor,
                        saved.open(f"{table}.copy", "w", force_zip64=True) as out,
                    ):
                        with cursor.copy(
                            _copy(places[table][0], table, columns, "to stdout")
                        ) as copy:
                            for block in copy:
                                out.write(block)
                        counts[table] = cursor.rowcount
                about = {"format": FORMAT, "made": now.isoformat(), "tables": tables}
                saved.writestr(ABOUT, json.dumps({**about, "rows": counts}, indent=1))
            file.flush()
            os.fsync(file.fileno())
        with zipfile.ZipFile(part) as written:
            if (bad := written.testzip()) is not None:
                raise BackupError(f"{bad} can't be read back")
        part.rename(path)
    except OSError as error:
        raise BackupError(f"{folder}: {error.strerror or error}") from error
    finally:
        with suppress(OSError):
            part.unlink(missing_ok=True)
    return path


def _about(saved: zipfile.ZipFile) -> dict[str, Any]:
    about = json.loads(saved.read(ABOUT))
    if about.get("format") != FORMAT:
        raise BackupError("it was made by another version of Redoubt")
    return about


@contextmanager
def _filling_as(settings: DbSettings, role: str) -> Generator[Connection]:
    """A login as the pack's role that doesn't check what points to what.

    A check that a pack wrote runs as whoever saves the row. On the superuser's login it could take
    back a `set role`, and then read and write files on the server. Only the superuser may turn the
    checking off, so it is stored for the role for as long as it takes to log in. If this is cut
    off there, the audit says so and `redoubt db setup` puts it right.
    """
    who, where = sql.Identifier(role), sql.Identifier(settings.database)
    with settings.connect(SUPERUSER, autocommit=True) as admin:
        admin.execute(
            sql.SQL("alter role {} in database {} set session_replication_role = replica").format(
                who, where
            )
        )
        try:
            conn = settings.connect(role)
        finally:
            admin.execute(
                sql.SQL("alter role {} in database {} reset session_replication_role").format(
                    who, where
                )
            )
    with conn, conn.transaction():
        yield conn


def restore_backup(settings: DbSettings, path: Path) -> int:
    """Put a backup into a database that has the tables and no household. Returns how many rows.

    The harness's tables as the superuser, because they point at each other, and no order of filling
    them would satisfy that. A pack's on a login of its own. Those are saved just before the
    harness's, so if this is cut off in between there is no household yet, and it can be run again.
    Nothing is ever overwritten.
    """
    try:
        with (
            zipfile.ZipFile(path) as saved,
            settings.connect(SUPERUSER) as conn,
            conn.transaction(),
            ExitStack() as logins,
        ):
            about = _about(saved)
            conn.execute("lock table household in exclusive mode")
            if conn.execute("select 1 from household").fetchone() is not None:
                raise BackupError(
                    f"the database {settings.database} has data in it. A backup goes into an empty"
                    " one; docs/runbook.md says how to make it"
                )
            if about["tables"] != _tables(conn):
                raise BackupError(
                    "its tables are not the ones of this version of Redoubt. Restore it with the"
                    " version that made it, and then update"
                )
            # No check of what points to what while the tables fill. They were right when saved.
            conn.execute("set local session_replication_role = replica")
            total = 0
            places = _places(conn)
            # The harness's tables, in `public`, are filled on this login.
            harness = places["household"][1]
            fillers = {harness: conn}
            for table, columns in about["tables"].items():
                schema, owner = places[table]
                if owner not in fillers:
                    fillers[owner] = logins.enter_context(_filling_as(settings, owner))
                filler = fillers[owner]
                filler.execute(sql.SQL("delete from {}").format(sql.Identifier(schema, table)))
                with (
                    filler.cursor() as cursor,
                    saved.open(f"{table}.copy") as given,
                ):
                    with cursor.copy(_copy(schema, table, columns, "from stdin")) as copy:
                        while block := given.read(1 << 16):
                            copy.write(block)
                    if cursor.rowcount != about["rows"][table]:
                        raise BackupError(f"{table} has another number of rows than it says")
                    total += cursor.rowcount
            for owner, filler in fillers.items():
                _continue_counting(filler, owner)
            return total
    except FileNotFoundError:
        raise BackupError(f"there is no file {path}") from None
    except (zipfile.BadZipFile, KeyError, ValueError) as error:
        raise BackupError(f"{path.name} is not a whole backup: {error}") from error
    except OSError as error:
        raise BackupError(f"{path}: {error.strerror or error}") from error


def _continue_counting(conn: Connection, owner: str) -> None:
    """A copied row has its number, and the next new one must get a higher one."""
    rows = conn.execute(
        "select n.nspname, c.relname, a.attname,"
        " pg_get_serial_sequence(quote_ident(n.nspname) || '.' || quote_ident(c.relname),"
        " a.attname)"
        " from pg_class c join pg_attribute a on a.attrelid = c.oid"
        " join pg_namespace n on n.oid = c.relnamespace where" + _OURS + " and a.attnum > 0"
        " and not a.attisdropped and pg_get_userbyid(c.relowner) = %s",
        (owner,),
    ).fetchall()
    for schema, table, column, sequence in rows:
        if sequence is not None:
            conn.execute(
                sql.SQL(
                    "select setval(%s, coalesce(max({column}), 0) + 1, false) from {table}"
                ).format(column=sql.Identifier(column), table=sql.Identifier(schema, table)),
                (sequence,),
            )
