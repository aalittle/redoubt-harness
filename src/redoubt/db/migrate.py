"""`redoubt db migrate`: apply numbered .sql files, each exactly once.

The harness set runs first, because pack tables reference harness tables. Each pack set follows.
The harness's run as redoubt_owner. A pack's run on a login of their own, as the role that owns that
pack's tables and nothing else (ADR 0144): what a pack ships is not the harness's to trust. A
`set role` on the harness's connection would not do, because the file could take it back.

None of this needs the superuser's password, so a routine upgrade does not either.
"""

import hashlib
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import TupleRow

from redoubt.db.bootstrap import OWNER_ROLE
from redoubt.db.packs import PackDb
from redoubt.db.settings import SETUP_LOCK, DbSettings

logger = logging.getLogger(__name__)

HARNESS_SET = "harness"
HARNESS_MIGRATIONS = Path(__file__).parent / "migrations"
FILE_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")
# A pack may replace the text of a file that some databases already have. The file then names the
# text it replaces, so that those databases don't refuse it.
REPLACES = re.compile(r"^-- replaces sha256 ([0-9a-f]{64})$", re.MULTILINE)
# What a pack's table may point at. It lets a pack find out that an id exists, and nothing more.
PACK_MAY_REFERENCE = ("household", "import_batch")
LOCK_KEY = SETUP_LOCK  # an advisory lock
PACK_LOCK_TIMEOUT = "10s"  # a pack's file waits this long for a lock, and then stops


class MigrationError(Exception):
    """The migration files and the database disagree. Nothing further was applied."""


@dataclass(frozen=True)
class Migration:
    set_name: str
    version: int
    file_name: str
    text: str
    sha256: str
    replaces: tuple[str, ...] = ()


def migration_sets(packs: Sequence[PackDb]) -> list[tuple[str, Path]]:
    return [(HARNESS_SET, HARNESS_MIGRATIONS), *((p.name, p.migrations_dir) for p in packs)]


def load_migrations(set_name: str, directory: Path) -> list[Migration]:
    migrations: list[Migration] = []
    for path in sorted(directory.glob("*.sql")):
        match = FILE_NAME.match(path.name)
        if match is None:
            raise MigrationError(f"{path}: name must look like 0001_short_name.sql")
        text = path.read_text()
        migrations.append(
            Migration(
                set_name=set_name,
                version=int(match.group(1)),
                file_name=path.name,
                text=text,
                sha256=hashlib.sha256(text.encode()).hexdigest(),
                replaces=tuple(REPLACES.findall(text)),
            )
        )
    versions = [migration.version for migration in migrations]
    if versions != list(range(1, len(versions) + 1)):
        raise MigrationError(f"{directory}: versions must be 1, 2, 3... with no gaps: {versions}")
    return migrations


def run_migrations(settings: DbSettings, packs: Sequence[PackDb]) -> list[str]:
    """Apply what is new. Returns the names applied; [] is a no-op."""
    # Load every file first, so a badly named file stops the run before anything is applied.
    planned = [load_migrations(name, directory) for name, directory in migration_sets(packs)]
    owners = [None, *packs]
    applied: list[str] = []
    with settings.connect(OWNER_ROLE, autocommit=True) as conn:
        for migrations, (set_name, _), pack in zip(
            planned, migration_sets(packs), owners, strict=True
        ):
            if pack is not None and pack is packs[0]:
                # All of them before any app's file runs: if one fails, the others are known.
                with conn.transaction():
                    conn.execute("select pg_advisory_xact_lock(%s)", (LOCK_KEY,))
                    for one in packs:
                        _let_pack_reference(conn, one)
                        _record_app(conn, one)
            _check_no_missing_files(conn, set_name, migrations)
            for migration in migrations:
                if _apply_one(conn, migration, settings, pack):
                    name = f"{migration.set_name}/{migration.file_name}"
                    logger.info("migrate: applied %s", name)
                    applied.append(name)
    return applied


def _ensure_history_table(conn: psycopg.Connection[TupleRow]) -> None:
    """Create the history table if needed. Checked first so a second run runs no DDL.

    It must exist before the harness migration sets default privileges, or redoubt_app would be
    granted write access to it. Tests check that redoubt_app has none.
    """
    conn.execute("select pg_advisory_xact_lock(%s)", (LOCK_KEY,))
    row = conn.execute("select to_regclass('public.schema_migrations')").fetchone()
    if row is None or row[0] is None:
        conn.execute(
            """
            create table public.schema_migrations (
              migration_set text not null,
              version       int not null,
              file_name     text not null,
              sha256        text not null,
              applied_at    timestamptz not null default now(),
              primary key (migration_set, version)
            )
            """
        )


def _check_no_missing_files(
    conn: psycopg.Connection[TupleRow], set_name: str, migrations: Sequence[Migration]
) -> None:
    with conn.transaction():
        _ensure_history_table(conn)
        rows = conn.execute(
            "select version from public.schema_migrations where migration_set = %s", (set_name,)
        ).fetchall()
    known = {migration.version for migration in migrations}
    missing = sorted(row[0] for row in rows if row[0] not in known)
    if missing:
        raise MigrationError(f"{set_name}: applied versions have no file: {missing}")


def _let_pack_reference(conn: psycopg.Connection[TupleRow], pack: PackDb) -> None:
    """Granted here and not in a migration, because the harness's files can't know the packs."""
    row = conn.execute("select to_regnamespace(%s) is null", (pack.schema,)).fetchone()
    if row == (True,):
        raise MigrationError(f"{pack.name} has no place in this database. Run `redoubt db setup`")
    role = sql.Identifier(pack.owner_role)
    row = conn.execute(
        "select has_schema_privilege(%s, 'public', 'USAGE')", (pack.owner_role,)
    ).fetchone()
    if row != (True,):
        conn.execute(sql.SQL("grant usage on schema public to {}").format(role))
    for table in PACK_MAY_REFERENCE:
        row = conn.execute(
            "select has_column_privilege(%s, %s, 'id', 'REFERENCES')",
            (pack.owner_role, f"public.{table}"),
        ).fetchone()
        if row != (True,):
            conn.execute(
                sql.SQL("grant references (id) on public.{} to {}").format(
                    sql.Identifier(table), role
                )
            )


def _record_app(conn: psycopg.Connection[TupleRow], pack: PackDb) -> None:
    """For the audit, and for removing the app later, when its package may be gone."""
    wanted = (pack.read_role, pack.read_schema)
    row = conn.execute(
        "select read_role, read_schema from public.installed_app where name = %s", (pack.name,)
    ).fetchone()
    if row is None:
        conn.execute(
            "insert into public.installed_app (name, read_role, read_schema) values (%s, %s, %s)",
            (pack.name, *wanted),
        )
    elif row != wanted:  # writing the new names down would lose what there is to move
        raise MigrationError(
            f"{pack.name} reads through other names than this database has. Run `redoubt db setup`"
        )


def _connect_as_pack(settings: DbSettings, pack: PackDb) -> psycopg.Connection[TupleRow]:
    try:
        conn = settings.connect(pack.owner_role, autocommit=True)
    except psycopg.OperationalError as error:
        raise MigrationError(
            f"could not log in as {pack.owner_role}. Run `redoubt db setup`: {error}"
        ) from error
    # Its own schema first, so that `create table x` makes it there. Then the harness's.
    conn.execute(sql.SQL("set search_path = {}, public").format(sql.Identifier(pack.schema)))
    conn.execute(sql.SQL("set lock_timeout = {}").format(sql.Literal(PACK_LOCK_TIMEOUT)))
    return conn


def _apply_one(
    conn: psycopg.Connection[TupleRow],
    migration: Migration,
    settings: DbSettings,
    pack: PackDb | None,
) -> bool:
    # One transaction per file. Postgres can roll back DDL, so a failure halfway through a file
    # leaves nothing behind. The lock makes two runners take turns, not race.
    with conn.transaction():
        conn.execute("select pg_advisory_xact_lock(%s)", (LOCK_KEY,))
        row = conn.execute(
            """
            select sha256 from public.schema_migrations
            where migration_set = %s and version = %s
            """,
            (migration.set_name, migration.version),
        ).fetchone()
        if row is not None:
            if row[0] not in (migration.sha256, *migration.replaces):
                raise MigrationError(
                    f"{migration.set_name}/{migration.file_name} changed after it was applied. "
                    "Add a new migration instead."
                )
            return False
        # Passing bytes with no parameters uses Postgres's simple protocol, which runs several
        # statements from one string. That is what we want for a trusted file from the repo. It
        # is exactly what query isolation must avoid for generated SQL (technical-design §6.4).
        #
        # The row goes in first. A pack's file is on another connection, which can't write it, and
        # that one commits just before this one does.
        conn.execute(
            """
            insert into public.schema_migrations (migration_set, version, file_name, sha256)
            values (%s, %s, %s, %s)
            """,
            (migration.set_name, migration.version, migration.file_name, migration.sha256),
        )
        if pack is None:
            conn.execute(migration.text.encode())
        else:
            with _connect_as_pack(settings, pack) as theirs, theirs.transaction():
                _run_pack_file(theirs, migration)
    return True


def _run_pack_file(conn: psycopg.Connection[TupleRow], migration: Migration) -> None:
    # This is gone once the transaction ends, also when the file then starts another.
    conn.execute("set local redoubt.whole_file = 'yes'")
    conn.execute(migration.text.encode())
    row = conn.execute("select current_setting('redoubt.whole_file', true)").fetchone()
    if row != ("yes",):
        raise MigrationError(
            f"{migration.set_name}/{migration.file_name} ends its transaction by itself, with"
            " commit or rollback. Take that out. What it did before that may be in the database"
        )
