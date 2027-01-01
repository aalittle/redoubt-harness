"""Which apps have a place in a database, and taking one's place away.

The first is written by the migration runner and read by the audit. The second needs the superuser,
because the schemas and roles were made by it. See docs/adr/0146-add-and-remove-an-app.md.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import LiteralString

import psycopg
from psycopg import errors, sql
from psycopg.rows import TupleRow

from redoubt.db.bootstrap import ensure_search_path
from redoubt.db.migrate import LOCK_KEY, PACK_MAY_REFERENCE
from redoubt.db.packs import PackDb
from redoubt.db.settings import SUPERUSER, DbSettings

LOCK_TIMEOUT = "10s"  # `redoubt web` can be using the app's tables


class RemovalError(Exception):
    """The app's data was left as it was. The message is safe to show."""


@dataclass(frozen=True)
class Holds:
    """What an app has in the database."""

    tables: int = 0
    rows: int = 0
    waiting: int = 0  # changes that nobody has decided on
    notes: int = 0  # of all members. These stay
    chats: int = 0  # of all members, about this app. No backup has them


def recorded_apps(conn: psycopg.Connection[TupleRow]) -> list[PackDb]:
    """The apps with a place here, installed or not. Enough of each to check it and to remove it."""
    if not _has(conn, "public.installed_app"):
        return []
    rows = conn.execute(
        "select name, read_role, read_schema from public.installed_app order by name"
    ).fetchall()
    return [PackDb(name, Path(), read_role, schema) for name, read_role, schema in rows]


# The chats that hold something of an app: a question was put to it, or one that was put to another
# app looked in it (ADR 0173).
ABOUT: LiteralString = (
    "(c.app = %(app)s or exists (select 1 from public.chat_turn t where t.chat_id = c.id"
    " and (t.came->>'app' = %(app)s or"
    " t.came->'steps' @> jsonb_build_array(jsonb_build_object('app', %(app)s::text)))))"
)


def what_it_holds(settings: DbSettings, pack: PackDb, harness_kinds: Sequence[str]) -> Holds:
    with settings.connect(SUPERUSER, autocommit=True) as conn:
        conn.execute("set search_path = pg_catalog")
        tables = _tables(conn, pack.schema)
        rows = 0
        for table in tables:
            row = conn.execute(
                sql.SQL("select count(*) from {}").format(sql.Identifier(pack.schema, table))
            ).fetchone()
            rows += 0 if row is None else row[0]
        row = conn.execute(
            "select (select count(*) from public.proposal where status = 'pending'"
            "        and expires_at > now() and kind <> all(%s)),"
            " (select count(*) from public.memory_entry where status = 'live')",
            (list(harness_kinds),),
        ).fetchone()
        assert row is not None
        said = None
        if _has(conn, "public.chat"):
            said = conn.execute(
                "select count(*) from public.chat c where " + ABOUT, {"app": pack.name}
            ).fetchone()
        return Holds(len(tables), rows, row[0], row[1], 0 if said is None else said[0])


def unsettled(settings: DbSettings, pack: PackDb) -> str | None:
    """Why this app can't be added now, or None. Asked before anything in the database changes."""
    with settings.connect(SUPERUSER, database="postgres") as conn:
        if not conn.execute(
            "select 1 from pg_database where datname = %s", (settings.database,)
        ).fetchone():
            return None
    with settings.connect(SUPERUSER) as conn:
        for one in recorded_apps(conn):
            if one.name == pack.name and (one.read_role, one.read_schema) != (
                pack.read_role,
                pack.read_schema,
            ):
                return (
                    f"this version of {pack.name} reads through another login or schema than the"
                    " one that is here, and adding can't move it. To keep the data, back it up, add"
                    " this version with REDOUBT_DATABASE set to a new name, and restore it there"
                )
        for schema in (pack.schema, pack.read_schema):
            if (owner := _owner(conn, schema)) not in (None, pack.owner_role):
                return f"{pack.name} wants the schema {schema}, which belongs to {owner}"
    return None


def take_out(
    settings: DbSettings,
    pack: PackDb,
    harness_kinds: Sequence[str],
    save: Callable[[], None] = lambda: None,
) -> list[str]:
    """Remove everything this app has in the database, all of it or nothing. Returns what is left
    on the server for another database to use.

    `save` makes the backup. It is called once nobody else can change what is about to go, so no
    row can be saved after the backup and deleted here.

    The record of what the app changed goes too. It holds the app's data, and an app that is added
    again would take an old row's number for its own.
    """
    try:
        with settings.connect(SUPERUSER) as conn:
            conn.execute("set local search_path = pg_catalog")
            conn.execute(sql.SQL("set local lock_timeout = {}").format(sql.Literal(LOCK_TIMEOUT)))
            conn.execute("select pg_advisory_xact_lock(%s)", (LOCK_KEY,))
            others = [one for one in recorded_apps(conn) if one.name != pack.name]
            _hold_still(conn, pack)
            save()
            conn.execute("create temp table gone_batch (id uuid primary key) on commit drop")
            conn.execute("create temp table gone_proposal (id uuid primary key) on commit drop")
            migrated = _has(conn, "public.installed_app")
            if migrated:
                _refuse_unknown_apps(conn, [pack, *others])
                _forget_changes(conn, pack, others, harness_kinds)
            _drop_schemas(conn, pack)
            if migrated:
                # The app's rows pointed at these, so not before now.
                conn.execute(
                    "delete from public.import_batch"
                    " where id in (select id from pg_temp.gone_batch)"
                )
                conn.execute(
                    "delete from public.schema_migrations where migration_set = %s", (pack.name,)
                )
                if _has(conn, "public.chat"):  # what was said about its data holds some of it
                    conn.execute("delete from public.chat c where " + ABOUT, {"app": pack.name})
                conn.execute("delete from public.installed_app where name = %s", (pack.name,))
            ensure_search_path(conn, settings.database, others)
            return [
                role
                for role in (pack.read_role, pack.owner_role)
                if not _drop_role(conn, settings.database, role)
            ]
    except (errors.LockNotAvailable, errors.DeadlockDetected):
        raise RemovalError(
            "something is using the app's tables. Stop `redoubt web` and try again"
        ) from None


def _has(conn: psycopg.Connection[TupleRow], table: str) -> bool:
    return conn.execute("select to_regclass(%s)", (table,)).fetchone() != (None,)


def _owner(conn: psycopg.Connection[TupleRow], schema: str) -> str | None:
    row = conn.execute(
        "select pg_get_userbyid(nspowner)::text from pg_namespace where nspname = %s", (schema,)
    ).fetchone()
    return None if row is None else row[0]


def _hold_still(conn: psycopg.Connection[TupleRow], pack: PackDb) -> None:
    """From here on others can read these tables and not write to them."""
    ours = ("import_batch", "proposal", "approval", "write_log")
    for schema, table in (
        *((pack.schema, one) for one in _tables(conn, pack.schema)),
        *(("public", one) for one in ours if _has(conn, f"public.{one}")),
    ):
        conn.execute(sql.SQL("lock table {} in share mode").format(sql.Identifier(schema, table)))


def _refuse_unknown_apps(conn: psycopg.Connection[TupleRow], known: Sequence[PackDb]) -> None:
    """What isn't another app's is taken for this one's. So every other app has to be known."""
    row = conn.execute(
        "select 1 from public.schema_migrations where migration_set <> all(%s)",
        (["harness", *(one.name for one in known)],),
    ).fetchone()
    if row is not None:
        raise RemovalError(
            "another app is in this database and is not written down yet. Run `redoubt db setup`"
        )


def _tables(conn: psycopg.Connection[TupleRow], schema: str) -> list[str]:
    rows = conn.execute(
        "select c.relname from pg_class c join pg_namespace n on n.oid = c.relnamespace"
        " where n.nspname = %s and c.relkind in ('r', 'p') order by 1",
        (schema,),
    ).fetchall()
    return [row[0] for row in rows]


def _forget_changes(
    conn: psycopg.Connection[TupleRow],
    pack: PackDb,
    others: Sequence[PackDb],
    harness_kinds: Sequence[str],
) -> None:
    """Delete what the harness wrote down about this app's tables: changes, imports, proposals.

    A proposal names its kind and not its app. So with another app here, one that never changed
    anything can't be told apart, and stays.
    """
    names = {"tables": _tables(conn, pack.schema), "kinds": list(harness_kinds)}
    if others:
        conn.execute(
            "insert into pg_temp.gone_batch select distinct import_batch from public.write_log"
            " where import_batch is not null and target_table = any(%(tables)s)",
            names,
        )
        conn.execute(
            "insert into pg_temp.gone_proposal select distinct w.proposal_id"
            " from public.write_log w join public.proposal p on p.id = w.proposal_id"
            " where w.target_table = any(%(tables)s) and p.kind <> all(%(kinds)s)",
            names,
        )
    else:
        conn.execute("insert into pg_temp.gone_batch select id from public.import_batch")
        conn.execute(
            "insert into pg_temp.gone_proposal select id from public.proposal"
            " where kind <> all(%(kinds)s)",
            names,
        )
    conn.execute(
        "delete from public.write_log w where w.import_batch in (select id from pg_temp.gone_batch)"
        " or w.proposal_id in (select id from pg_temp.gone_proposal)"
    )
    conn.execute(
        "delete from public.approval where proposal_id in (select id from pg_temp.gone_proposal)"
    )
    conn.execute("delete from public.proposal where id in (select id from pg_temp.gone_proposal)")


def _others_objects(conn: psycopg.Connection[TupleRow], pack: PackDb) -> set[tuple[str, str]]:
    """Everything that isn't this app's and could be built on something of its."""
    rows = conn.execute(
        """
        -- A table's long values are in a schema of Postgres's own, and go with the table.
        with mine as (select oid from pg_namespace where nspname = any(%s)),
             kept as (select oid from pg_class where relnamespace not in (select oid from mine))
        select 'table', oid::text from kept
        union all select 'column', attrelid || '.' || attnum from pg_attribute
          where attrelid in (select oid from kept) and not attisdropped
        union all select 'policy', oid::text from pg_policy where polrelid in (select oid from kept)
        union all select 'rule', oid::text from pg_rewrite where ev_class in (select oid from kept)
        union all select 'default', oid::text from pg_attrdef
          where adrelid in (select oid from kept)
        union all select 'trigger', oid::text from pg_trigger
          where tgrelid in (select oid from kept) and not tgisinternal
        union all select 'constraint', oid::text from pg_constraint
          where connamespace not in (select oid from mine)
        union all select 'function', oid::text from pg_proc
          where pronamespace not in (select oid from mine)
        """,
        ([pack.schema, pack.read_schema, "pg_toast"],),
    ).fetchall()
    return {(kind, which) for kind, which in rows}


def _drop_schemas(conn: psycopg.Connection[TupleRow], pack: PackDb) -> None:
    for schema in (pack.read_schema, pack.schema):
        if _owner(conn, schema) not in (None, pack.owner_role):
            raise RemovalError(f"the schema {schema} does not belong to {pack.name}")
    before = _others_objects(conn, pack)
    for schema in (pack.read_schema, pack.schema):
        conn.execute(sql.SQL("drop schema if exists {} cascade").format(sql.Identifier(schema)))
    # `cascade` also drops what somebody else built on these tables, wherever it is.
    if before - _others_objects(conn, pack):
        raise RemovalError(
            "something outside the app is built on its tables, and would go too. Run"
            " `redoubt db setup` to see what is not as Redoubt set it up"
        )


def _drop_role(conn: psycopg.Connection[TupleRow], database: str, name: str) -> bool:
    """Take away what this role may do here, and the role itself unless another database on this
    server uses it. `drop owned` would take away its rights there too."""
    found = conn.execute("select oid from pg_roles where rolname = %s", (name,)).fetchone()
    if found is None:
        return True
    role, db = sql.Identifier(name), sql.Identifier(database)
    conn.execute(sql.SQL("alter role {} in database {} reset all").format(role, db))
    conn.execute(sql.SQL("revoke all on database {} from {}").format(db, role))
    conn.execute(sql.SQL("revoke all on schema public from {}").format(role))
    for table in PACK_MAY_REFERENCE:
        if _has(conn, f"public.{table}"):
            conn.execute(
                sql.SQL("revoke all (id) on public.{} from {}").format(sql.Identifier(table), role)
            )
    left = conn.execute(
        """
        select count(*) from pg_shdepend s where s.refobjid = %s
          and (s.dbid = (select oid from pg_database where datname = current_database())
               or s.classid = 'pg_database'::regclass and s.objid =
                  (select oid from pg_database where datname = current_database()))
        """,
        found,
    ).fetchone()
    if left != (0,):
        raise RemovalError(
            f"{name} has rights in this database that Redoubt did not give it. Run"
            " `redoubt db setup` to see them"
        )
    try:
        with conn.transaction():
            conn.execute(sql.SQL("drop role {}").format(role))
    except errors.DependentObjectsStillExist:
        return False
    return True
