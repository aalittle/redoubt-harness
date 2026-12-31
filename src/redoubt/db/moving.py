"""Give an app that is here already another read login and read schema, and keep its data.

Runs as the superuser, inside `redoubt db bootstrap`. Only names and grants change: the schema is
renamed with its views in it, and no row is written. See docs/adr/0170-names-of-its-own.md.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

import psycopg
from psycopg import errors, sql
from psycopg.rows import TupleRow

from redoubt.db.packs import PackDb
from redoubt.db.settings import SETUP_LOCK

LOCK_TIMEOUT = "10s"  # a query can be reading the views


class MovingError(Exception):
    """The app reads through its old names as before. The message is safe to show."""


@dataclass(frozen=True)
class Move:
    pack: PackDb  # as it is installed now
    role: str  # what the database has
    schema: str


def to_move(conn: psycopg.Connection[TupleRow], packs: Sequence[PackDb]) -> list[Move]:
    """The apps that this database knows by other names than they have now."""
    if conn.execute("select to_regclass('public.installed_app')").fetchone() == (None,):
        return []
    rows = conn.execute("select name, read_role, read_schema from public.installed_app").fetchall()
    here = {name: (role, schema) for name, role, schema in rows}
    return [
        Move(pack, *here[pack.name])
        for pack in packs
        if here.get(pack.name, (pack.read_role, pack.read_schema))
        != (pack.read_role, pack.read_schema)
    ]


def move(conn: psycopg.Connection[TupleRow], one: Move, wanted: Collection[str]) -> list[str]:
    """All of it or nothing. `wanted` are the read roles of every app that is installed now."""
    pack, changes = one.pack, list[str]()
    try:
        with conn.transaction():
            conn.execute(sql.SQL("set local lock_timeout = {}").format(sql.Literal(LOCK_TIMEOUT)))
            conn.execute("select pg_advisory_xact_lock(%s)", (SETUP_LOCK,))
            if one.schema != pack.read_schema:
                changes.append(_rename(conn, one))
            if one.role != pack.read_role:
                _hand_over(conn, one)
                changes.append(f"{pack.name} reads through {pack.read_role}, and not {one.role}")
            conn.execute(
                "update public.installed_app set read_role = %s, read_schema = %s where name = %s",
                (pack.read_role, pack.read_schema, pack.name),
            )
    except errors.LockNotAvailable:
        raise MovingError(
            f"something is using the data of {pack.name}. Stop `redoubt web` and try again"
        ) from None
    if one.role not in wanted and _drop(conn, one.role):
        changes.append(f"removed role {one.role}")
    return changes


def _rename(conn: psycopg.Connection[TupleRow], one: Move) -> str:
    old, new, owner = one.schema, one.pack.read_schema, one.pack.owner_role
    for schema in (old, new):
        if (whose := _owner(conn, schema)) not in (None, owner):
            raise MovingError(f"{one.pack.name} wants the schema {schema}, which is {whose}'s")
    # An older version of the app, run in between, makes its old schema again with nothing in it.
    if _owner(conn, new) is not None:
        spare = next((schema for schema in (old, new) if _is_empty(conn, schema)), None)
        if spare is None:
            raise MovingError(
                f"{one.pack.name} has views in {old} and in {new}. A person has to look"
            )
        # Without `cascade`: Postgres refuses if there is anything in it after all.
        conn.execute(sql.SQL("drop schema if exists {}").format(sql.Identifier(spare)))
        if spare == old:
            return f"removed the empty schema {old}"
    if _owner(conn, old) is None:
        raise MovingError(f"the schema {old} of {one.pack.name} is not here. Restore a backup")
    conn.execute(
        sql.SQL("alter schema {} rename to {}").format(sql.Identifier(old), sql.Identifier(new))
    )
    return f"renamed schema {old} to {new}"


def _hand_over(conn: psycopg.Connection[TupleRow], one: Move) -> None:
    """What the views let the old role do, the new one may, and the old one no longer. Bootstrap
    gives the new one the rest, as for a new app."""
    schema, owner = sql.Identifier(one.pack.read_schema), sql.Identifier(one.pack.owner_role)
    new = sql.Identifier(one.pack.read_role)
    conn.execute(sql.SQL("grant select on all tables in schema {} to {}").format(schema, new))
    if conn.execute("select 1 from pg_roles where rolname = %s", (one.role,)).fetchone() is None:
        return
    old = sql.Identifier(one.role)
    conn.execute(sql.SQL("revoke all on all tables in schema {} from {}").format(schema, old))
    conn.execute(sql.SQL("revoke all on schema {} from {}").format(schema, old))
    conn.execute(
        sql.SQL(
            "alter default privileges for role {} in schema {} revoke all on tables from {}"
        ).format(owner, schema, old)
    )


def _drop(conn: psycopg.Connection[TupleRow], name: str) -> bool:
    """Shut the old role out of this database, and remove it unless another database on this server
    uses it. If somebody gave it more here, it stays, and the audit names what it has."""
    found = conn.execute("select 1 from pg_roles where rolname = %s", (name,)).fetchone()
    if found is None:
        return False
    row = conn.execute("select current_database()").fetchone()
    assert row is not None
    role, database = sql.Identifier(name), sql.Identifier(row[0])
    with conn.transaction():
        conn.execute(sql.SQL("alter role {} in database {} reset all").format(role, database))
        conn.execute(sql.SQL("revoke all on database {} from {}").format(database, role))
    try:
        conn.execute(sql.SQL("drop role {}").format(role))
    except errors.DependentObjectsStillExist:
        return False
    return True


def _owner(conn: psycopg.Connection[TupleRow], schema: str) -> str | None:
    row = conn.execute(
        "select pg_get_userbyid(nspowner)::text from pg_namespace where nspname = %s", (schema,)
    ).fetchone()
    return None if row is None else row[0]


def _is_empty(conn: psycopg.Connection[TupleRow], schema: str) -> bool:
    row = conn.execute(
        "select count(*) from pg_class c join pg_namespace n on n.oid = c.relnamespace"
        " where n.nspname = %s",
        (schema,),
    ).fetchone()
    return row == (0,)
