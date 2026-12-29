"""Database fixtures. Tests log in as the real runtime roles, never through SET ROLE.

SET ROLE from a superuser would skip the role's login settings and its connection limit, so a
test could pass against a setup that does not hold for a real login.

Roles belong to the whole Postgres server, so these tests create and use the real redoubt_* roles
there, with the passwords in `.env`. Databases are throwaway: see databases.py.

The tests in this folder are the harness's own. The only app they see is the made-up one in garden/,
whatever is installed. Those in finance/ have fixtures of the same names with the finance app.
"""

import os
import time
from collections.abc import Callable, Iterator
from dataclasses import replace
from importlib.metadata import EntryPoint

import psycopg
import pytest
from databases import (
    ASK_ROLE,
    Seeded,
    build_database,
    drop_database,
    new_name,
    one,
    seeded_database,
    template_database,
)
from garden.pack import DB as GARDEN
from psycopg.rows import TupleRow

from redoubt.api import command
from redoubt.db.bootstrap import APP_ROLE, MAINT_ROLE, OWNER_ROLE
from redoubt.db.packs import ENTRY_POINT_GROUP, PackDb
from redoubt.db.settings import SUPERUSER, DbSettings, SettingsError, load_settings

TEST_RUN_LOCK = 0x7E57  # any number, the same for every run


def pytest_configure() -> None:
    """With `pytest -n 2`, give each worker a Postgres server of its own.

    Two test runs cannot share a server (see base_settings), so worker 0 uses the usual port and
    each one after it the next port up. It is set in the environment, before any test starts,
    because the commands under test read it from there too.
    """
    worker = os.environ.get("PYTEST_XDIST_WORKER", "gw0")
    if worker != "gw0":
        port = load_settings().port + int(worker.removeprefix("gw"))
        os.environ["REDOUBT_DB_PORT"] = str(port)


@pytest.fixture(autouse=True)
def nothing_of_their_own(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Neither the model that the person running the tests chose for themselves, nor the apps that
    they added, are used here."""
    home = tmp_path_factory.mktemp("home")
    chosen = home / "model.json"
    monkeypatch.setenv("REDOUBT_APPS_DIR", str(home / "apps"))
    monkeypatch.setattr("redoubt.providers.choice.choice_file", lambda: chosen)


@pytest.fixture(autouse=True)
def a_port_of_its_own(monkeypatch: pytest.MonkeyPatch) -> None:
    """`redoubt web` holds its port, and a Redoubt of the person running the tests may have 8321."""
    take = command._take  # pyright: ignore[reportPrivateUsage]
    monkeypatch.setattr(command, "_take", lambda at: take(0 if at == command.DEFAULT_PORT else at))


@pytest.fixture(scope="session")
def base_settings() -> Iterator[DbSettings]:
    """Settings for a reachable server, or a skip that says why.

    Set REDOUBT_REQUIRE_DB=1 to turn the skip into a failure, so that an environment which is
    meant to run these security tests cannot pass by quietly not running them.
    """
    settings = load_settings()
    try:
        for role in (SUPERUSER, OWNER_ROLE, APP_ROLE, MAINT_ROLE, ASK_ROLE):
            settings.password_for(role)
        lock = settings.connect(SUPERUSER, database="postgres", autocommit=True)
    except (SettingsError, psycopg.OperationalError) as error:
        message = f"database tests need Postgres and .env: {error}"
        if os.environ.get("REDOUBT_REQUIRE_DB"):
            pytest.fail(message)
        pytest.skip(message)
    # Roles belong to the whole server, so two test runs on one server would reset each other's
    # passwords and use up the read role's two connections. The second one stops, and says so (#40).
    with lock:
        row = lock.execute("select pg_try_advisory_lock(%s)", (TEST_RUN_LOCK,)).fetchone()
        if row != (True,):
            pytest.exit("another test run is using this Postgres; wait, or use another", 1)
        yield settings


@pytest.fixture
def fresh_settings(base_settings: DbSettings) -> Iterator[DbSettings]:
    """Settings naming a database that does not exist yet, removed after the test."""
    name = new_name()
    yield replace(base_settings, database=name)
    drop_database(base_settings, name)


@pytest.fixture(autouse=True)
def installed_app(monkeypatch: pytest.MonkeyPatch) -> None:
    """As if the garden app were installed, and no other."""

    def installed(*, group: str) -> list[EntryPoint]:
        garden = EntryPoint("garden", "garden.pack:DB", ENTRY_POINT_GROUP)
        return [garden] if group == ENTRY_POINT_GROUP else []

    monkeypatch.setattr("redoubt.cli.entry_points", installed)
    monkeypatch.setattr("redoubt.db.packs.entry_points", installed)


@pytest.fixture(scope="session")
def packs() -> list[PackDb]:
    return [GARDEN]


@pytest.fixture(scope="session")
def template(base_settings: DbSettings, packs: list[PackDb]) -> Iterator[str]:
    with template_database(base_settings, packs) as name:
        yield name


@pytest.fixture
def built_settings(fresh_settings: DbSettings, template: str, packs: list[PackDb]) -> DbSettings:
    """A database with roles and migrations applied, and no rows."""
    build_database(fresh_settings, template, packs)
    return fresh_settings


@pytest.fixture(scope="module")
def seeded(base_settings: DbSettings, template: str, packs: list[PackDb]) -> Iterator[Seeded]:
    with seeded_database(base_settings, template, packs, seed_garden) as made:
        yield made


def seed_garden(conn: psycopg.Connection[TupleRow], member: str) -> None:
    household = one(conn, b"select id from household")
    bed = one(
        conn,
        b"insert into bed (household_id, name, kind) values (%s, 'North', 'raised') returning id",
        household,
    )
    crop = one(conn, b"insert into crop (name) values ('Beans') returning id")
    batch = one(
        conn,
        b"insert into import_batch"
        b" (imported_by, file_sha256, profile, rows_seen, rows_added, rows_superseded)"
        b" values (%s, 'x', 'test', 3, 3, 1) returning id",
        member,
    )
    add = (
        b"insert into harvest (bed_id, grams, raw_note, note, crop_id, import_batch, superseded_by)"
        b" values (%s, %s, %s, %s, %s, %s, %s) returning id"
    )
    kept = one(conn, add, bed, -1234, "RAW SECRET", "too old", crop, batch, None)
    one(conn, add, bed, 500, "RAW REFUND", "found later", crop, batch, None)
    one(conn, add, bed, -1234, "RAW PEND", "first weighing", crop, batch, kept)


@pytest.fixture
def as_role(seeded: Seeded) -> Iterator[Callable[[str], psycopg.Connection[TupleRow]]]:
    """Log in to the seeded database as a role. Connections close at the end of the test."""
    opened: list[psycopg.Connection[TupleRow]] = []

    def login(role: str) -> psycopg.Connection[TupleRow]:
        conn = seeded.settings.connect(role, autocommit=True)
        opened.append(conn)
        return conn

    yield login
    for conn in opened:
        conn.close()
    _wait_for_read_role_sessions_to_end(seeded.settings)


def _wait_for_read_role_sessions_to_end(settings: DbSettings) -> None:
    """A server process outlives its closed connection by a moment, and still counts against the
    read role's connection limit. Without this wait the next test can fail on the limit.
    """
    with settings.connect(SUPERUSER, autocommit=True) as conn:
        for _ in range(500):
            row = conn.execute(
                "select count(*) from pg_stat_activity where usename = %s", (ASK_ROLE,)
            ).fetchone()
            if row == (0,):
                return
            time.sleep(0.01)
    pytest.fail(f"{ASK_ROLE} still has open sessions; another process may be using the role")
