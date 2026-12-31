"""A backup holds every table but the members' notes, and an empty database takes it back whole."""

import json
import zipfile
from dataclasses import replace
from pathlib import Path

import psycopg
import pytest
from databases import Seeded, drop_database
from psycopg import sql
from psycopg.rows import TupleRow

from redoubt.db.backup import BackupError, restore_backup, save_backup
from redoubt.db.bootstrap import APP_ROLE, bootstrap
from redoubt.db.migrate import run_migrations
from redoubt.db.packs import discover_packs
from redoubt.db.settings import SUPERUSER, DbSettings

NOTES = ("memory_entry", "memory_change", "chat", "chat_turn")


def contents(settings: DbSettings) -> dict[str, list[tuple[object, ...]]]:
    with settings.connect(SUPERUSER) as conn:
        tables = conn.execute(
            "select nspname, relname from pg_class c join pg_namespace n on n.oid = relnamespace"
            " where relkind = 'r' and relname not in ('schema_migrations', 'installed_app')"
            " and (nspname = 'public' or starts_with(nspname, 'pack_'))"
        ).fetchall()
        return {
            str(name): conn.execute(
                sql.SQL("select x::text from {} x order by 1").format(sql.Identifier(schema, name))
            ).fetchall()
            for schema, name in tables
        }


@pytest.fixture
def saved(seeded: Seeded, tmp_path: Path) -> Path:
    with seeded.settings.connect(APP_ROLE, autocommit=True) as conn:
        return save_backup(conn, tmp_path / "backups")


def test_a_backup_comes_back_whole_in_an_empty_database(
    seeded: Seeded, saved: Path, built_settings: DbSettings
) -> None:
    before = contents(seeded.settings)
    assert sum(len(rows) > 0 for rows in before.values()) > 6
    count = restore_backup(built_settings, saved)
    after = contents(built_settings)
    assert after == {**before, **{name: [] for name in NOTES}}
    assert count == sum(len(rows) for name, rows in before.items() if name not in NOTES)
    # New rows go on from there, as the app.
    with built_settings.connect(APP_ROLE, autocommit=True) as conn:
        conn.execute("insert into crop (name) values ('New')")
        found = conn.execute("select count(*) from crop").fetchone()
        assert found == (len(before["crop"]) + 1,)


def test_no_note_is_in_the_file(seeded: Seeded, saved: Path) -> None:
    assert seeded.memory_rows > 0
    with zipfile.ZipFile(saved) as file:
        text = b"".join(file.read(name) for name in file.namelist())
        assert not {f"{name}.copy" for name in NOTES} & {*file.namelist()}
    assert b"RAW SECRET" in text  # it is a copy of the rest, so it is as private as the database
    assert b"a private" not in text and b"b private" not in text


def test_the_file_is_for_this_user_only(saved: Path) -> None:
    assert saved.stat().st_mode & 0o777 == 0o600
    assert saved.parent.stat().st_mode & 0o777 == 0o700
    assert [*saved.parent.iterdir()] == [saved]  # nothing half written beside it


def test_a_backup_never_goes_over_data(seeded: Seeded, saved: Path) -> None:
    before = contents(seeded.settings)
    with pytest.raises(BackupError, match="has data in it"):
        restore_backup(seeded.settings, saved)
    assert contents(seeded.settings) == before


def changed(saved: Path, to: Path, name: str, text: bytes) -> Path:
    with zipfile.ZipFile(saved) as old, zipfile.ZipFile(to, "w") as new:
        for one in old.namelist():
            new.writestr(one, text if one == name else old.read(one))
    return to


def test_a_file_that_isnt_right_restores_nothing(
    saved: Path, tmp_path: Path, built_settings: DbSettings
) -> None:
    empty = contents(built_settings)
    with zipfile.ZipFile(saved) as file:
        about = json.loads(file.read("backup.json"))
    other = {**about, "tables": {**about["tables"], "harvest": ["id"]}}
    cut = tmp_path / "cut.zip"
    cut.write_bytes(saved.read_bytes()[:500])
    for path, why in (
        (tmp_path / "none.zip", "no file"),
        (cut, "not a whole backup"),
        (changed(saved, tmp_path / "a.zip", "harvest.copy", b""), "another number of rows"),
        (
            changed(saved, tmp_path / "b.zip", "backup.json", json.dumps(other).encode()),
            "not the ones of this version",
        ),
        (
            changed(saved, tmp_path / "c.zip", "backup.json", b'{"format": 2}'),
            "another version",
        ),
    ):
        with pytest.raises(BackupError, match=why):
            restore_backup(built_settings, path)
    assert contents(built_settings) == empty


def test_a_backup_is_of_one_moment(seeded: Seeded, tmp_path: Path) -> None:
    """It must not be part of someone else's transaction, which could still be undone."""
    with seeded.settings.connect(APP_ROLE) as conn:
        conn.execute("select 1")
        with pytest.raises(RuntimeError, match="no open transaction"):
            save_backup(conn, tmp_path)


def test_the_commands_save_and_restore(
    seeded: Seeded,
    base_settings: DbSettings,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from redoubt.cli import main

    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(tmp_path / "traces"))
    monkeypatch.setenv("REDOUBT_DATABASE", seeded.settings.database)
    assert main(["db", "backup"]) == 0
    (file,) = (tmp_path / "backups").glob("*.zip")
    assert str(file) in capsys.readouterr().out
    assert main(["db", "restore", str(file)]) == 1
    assert "has data in it" in capsys.readouterr().err
    other = replace(base_settings, database="redoubt_test_restored")
    drop_database(base_settings, other.database)
    try:
        packs = discover_packs()
        bootstrap(other, packs)
        run_migrations(other, packs)
        monkeypatch.setenv("REDOUBT_DATABASE", other.database)
        assert main(["db", "restore", str(file)]) == 0
        assert contents(other)["harvest"] == contents(seeded.settings)["harvest"]
    finally:
        drop_database(base_settings, other.database)


def test_the_app_can_read_every_table_it_copies(seeded: Seeded) -> None:
    """Row-level security would leave rows out and say nothing. Only the notes have it."""

    def guarded(conn: psycopg.Connection[TupleRow]) -> set[str]:
        rows = conn.execute(
            "select relname from pg_class where relrowsecurity"
            " and relnamespace = 'public'::regnamespace"
        ).fetchall()
        return {str(row[0]) for row in rows}

    with seeded.settings.connect(SUPERUSER) as conn:
        assert guarded(conn) == {*NOTES}
