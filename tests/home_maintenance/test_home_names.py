"""A house log from before ADR 0170 is read through the login `redoubt_ask` and the schema `ask`."""

import hashlib
import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from databases import ASK_ROLE, drop_database
from home_maintenance.house import as_read_role
from home_maintenance.pack import DB
from home_world import Home

from redoubt.db.audit import audit_database
from redoubt.db.bootstrap import APP_ROLE, bootstrap
from redoubt.db.migrate import run_migrations
from redoubt.db.packs import PackDb
from redoubt.db.settings import DbSettings

ADDED = re.compile(r"(--\n)?-- The read schema was `ask` before ADR 0170\.\n")


def before_0170(text: str) -> str:
    """The file as it was, so that its hash is the one that the file of today says it replaces."""
    *_, last = re.finditer(r"-- replaces sha256 [0-9a-f]{64}\n", text)
    text = text[: last.start()] + text[last.end() :]
    text = ADDED.sub("", text).replace(
        "the read schema and its grants. Redoubt does that now. That\n"
        "-- schema was `ask` before ADR 0170.\n",
        "the schema `ask` and its grants. Redoubt does that now.\n",
    )
    return re.sub(r"\bhome\.(jobs|work|noticed|repairs)\b", r"ask.\1", text)


@pytest.fixture
def older(tmp_path: Path) -> PackDb:
    folder = tmp_path / "older"
    folder.mkdir()
    for file in sorted(DB.migrations_dir.glob("*.sql")):
        (folder / file.name).write_text(before_0170(file.read_text()))
    return PackDb(DB.name, folder, ASK_ROLE, "ask")


def test_only_the_name_of_the_schema_changed_in_its_files(older: PackDb) -> None:
    files = sorted(DB.migrations_dir.glob("*.sql"))
    assert len(files) >= 4
    for file in files[:4]:
        was = (older.migrations_dir / file.name).read_text()
        named = re.findall(r"^-- replaces sha256 (\w+)$", file.read_text(), re.MULTILINE)
        assert hashlib.sha256(was.encode()).hexdigest() == named[-1], file.name


@pytest.fixture
def settings(fresh_settings: DbSettings, older: PackDb) -> Iterator[DbSettings]:
    bootstrap(fresh_settings, [older])
    run_migrations(fresh_settings, [older])
    yield fresh_settings
    drop_database(fresh_settings, fresh_settings.database)


def test_a_house_log_from_before_is_all_there(
    settings: DbSettings, older: PackDb, tmp_path: Path
) -> None:
    with settings.connect(APP_ROLE, autocommit=True) as conn:
        Home(settings, conn, tmp_path / "traces").load()
    views = ("jobs", "work", "noticed", "repairs")
    with settings.connect(ASK_ROLE) as conn:
        had = {v: conn.execute(f"select * from ask.{v}".encode()).fetchall() for v in views}
    assert all(had[view] for view in ("jobs", "work", "noticed"))

    bootstrap(settings, [DB])
    assert run_migrations(settings, [DB]) == []  # and it takes the files as the same ones
    audit_database(settings, [DB])
    with settings.connect(DB.read_role) as conn:
        now = {v: conn.execute(f"select * from home.{v}".encode()).fetchall() for v in views}
    assert now == had
    found = as_read_role(settings, "SELECT count(*) FROM home.jobs").table
    assert found is not None and found.rows[0][0] == str(len(had["jobs"]))

    back = replace(DB, read_role=ASK_ROLE, read_schema="ask", migrations_dir=older.migrations_dir)
    bootstrap(settings, [back])
    audit_database(settings, [back])
    with settings.connect(ASK_ROLE) as conn:
        assert conn.execute("select * from ask.jobs").fetchall() == had["jobs"]
