"""Build the throwaway databases that tests use, always named redoubt_test_*."""

import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace

import psycopg
from psycopg import sql
from psycopg.rows import TupleRow

from redoubt.db.bootstrap import APP_ROLE, OWNER_ROLE, bootstrap
from redoubt.db.migrate import run_migrations
from redoubt.db.packs import PackDb
from redoubt.db.settings import SUPERUSER, DbSettings

TEST_DATABASE_PREFIX = "redoubt_test_"
ASK_ROLE = "redoubt_ask"


def drop_database(settings: DbSettings, name: str) -> None:
    assert name.startswith(TEST_DATABASE_PREFIX), f"refusing to drop {name}"
    with settings.connect(SUPERUSER, database="postgres", autocommit=True) as conn:
        conn.execute(
            sql.SQL("drop database if exists {} with (force)").format(sql.Identifier(name))
        )


def new_name() -> str:
    return f"{TEST_DATABASE_PREFIX}{uuid.uuid4().hex[:12]}"


@contextmanager
def template_database(base: DbSettings, packs: Sequence[PackDb]) -> Iterator[str]:
    """One database, built once per run by the real bootstrap and migrations, for tests to copy.

    Nothing may connect to it afterwards: Postgres refuses to copy a database that is in use.
    """
    settings = replace(base, database=new_name())
    try:
        bootstrap(settings, packs)
        run_migrations(settings, packs)
        yield settings.database
    finally:
        drop_database(base, settings.database)


def build_database(settings: DbSettings, template: str, packs: Sequence[PackDb]) -> None:
    """Create settings.database with roles and migrations applied, by copying the template.

    A copy leaves out who may connect to the database, and an earlier test may have changed a role.
    Bootstrap runs again to put both right, as it would for a database it created itself.
    """
    with settings.connect(SUPERUSER, database="postgres", autocommit=True) as conn:
        conn.execute(
            sql.SQL("create database {} owner {} template {}").format(
                sql.Identifier(settings.database),
                sql.Identifier(OWNER_ROLE),
                sql.Identifier(template),
            )
        )
    bootstrap(settings, packs)


@dataclass(frozen=True)
class Seeded:
    settings: DbSettings
    member_a: str
    member_b: str
    memory_rows: int


@contextmanager
def seeded_database(
    base: DbSettings,
    template: str,
    packs: Sequence[PackDb],
    seed_app: Callable[[psycopg.Connection[TupleRow], str], None],
) -> Iterator[Seeded]:
    """A built database with synthetic rows, written through redoubt_app like the real app."""
    settings = replace(base, database=new_name())
    try:  # setup can fail too, and the database must not outlive the run either way
        build_database(settings, template, packs)
        with settings.connect(APP_ROLE, autocommit=True) as conn:
            member_a, member_b = _seed_people(conn)
            seed_app(conn, member_a)
            memory_rows = _seed_memory(conn, member_a, member_b)
        yield Seeded(settings, member_a, member_b, memory_rows)
    finally:
        drop_database(base, settings.database)


def one(conn: psycopg.Connection[TupleRow], query: bytes, *params: object) -> str:
    row = conn.execute(query, params).fetchone()
    assert row is not None
    return str(row[0])


def _seed_people(conn: psycopg.Connection[TupleRow]) -> tuple[str, str]:
    household = one(
        conn,
        b"insert into household (name, data_origin) values ('Test', 'synthetic') returning id",
    )
    members: list[str] = []
    for person in ("A", "B"):
        user = one(conn, b"insert into app_user (display_name) values (%s) returning id", person)
        members.append(
            one(
                conn,
                b"insert into membership (household_id, user_id, role)"
                b" values (%s, %s, 'owner') returning id",
                household,
                user,
            )
        )
    return members[0], members[1]


def _seed_memory(conn: psycopg.Connection[TupleRow], member_a: str, member_b: str) -> int:
    past = "2020-01-01"
    rows = [
        (member_a, "spend_analyst", "a private", None),
        (member_a, "categorizer", "a other agent", None),
        (member_a, None, "a shared", None),
        (member_b, "spend_analyst", "b private", None),
        (member_b, "categorizer", "b expired", past),  # for the retention job
    ]
    for member, agent, content, expires_at in rows:
        with conn.transaction():
            set_identity(conn, member, agent or "spend_analyst")
            row = conn.execute(
                "insert into memory_entry (membership_id, agent, type, status, content, expires_at)"
                " values (%s, %s, 'preference', 'live', %s, %s) returning id",
                (member, agent, content, expires_at),
            ).fetchone()
            assert row is not None
            conn.execute(
                "insert into memory_change (memory_id, membership_id, action, content_sha256)"
                " values (%s, %s, 'proposed', 'hash')",
                (row[0], member),
            )
    return len(rows)


def set_identity(conn: psycopg.Connection[TupleRow], member: str, agent: str) -> None:
    """Transaction-local, the way section 8 of the design says the harness must do it."""
    conn.execute("select set_config('app.membership_id', %s, true)", (member,))
    conn.execute("select set_config('app.agent', %s, true)", (agent,))
