"""An app that gets another read login and schema keeps its data, and can go back (ADR 0170)."""

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import psycopg
import pytest
from databases import ASK_ROLE, build_database, drop_database, new_name
from garden.pack import DB as GARDEN
from old_layout import layout

from redoubt.cli import main
from redoubt.db.audit import AuditError, audit_database
from redoubt.db.backup import restore_backup
from redoubt.db.bootstrap import APP_ROLE, OWNER_ROLE, BootstrapError, bootstrap, role_specs
from redoubt.db.migrate import MigrationError, run_migrations
from redoubt.db.packs import PackDb
from redoubt.db.settings import SETUP_LOCK, SUPERUSER, DbSettings, SettingsError
from redoubt.household import create_household

ROLE = "redoubt_read_garden"
OWN = replace(GARDEN, read_role=ROLE, read_schema="garden", build=None)
ROWS = b"select xmin::text, ctid::text, c.* from crop c order by id"


@pytest.fixture
def before(built_settings: DbSettings) -> Iterator[DbSettings]:
    """The garden under its old names, with two crops in it."""
    with built_settings.connect(APP_ROLE, autocommit=True) as conn, conn.transaction():
        create_household(conn, "Test", "Ana", "synthetic")
        conn.execute("insert into crop (name) values ('Kale'), ('Leek')")
    yield built_settings
    drop_database(built_settings, built_settings.database)
    with built_settings.connect(SUPERUSER, database="postgres", autocommit=True) as conn:
        conn.execute(f"drop role if exists {ROLE}".encode())


def rows(settings: DbSettings) -> list[tuple[object, ...]]:
    with settings.connect(APP_ROLE) as conn:
        return conn.execute(ROWS).fetchall()


def run(settings: DbSettings, *statements: str) -> None:
    with settings.connect(SUPERUSER, autocommit=True) as conn:
        for one in statements:
            conn.execute(one.encode())


def test_it_moves_and_comes_back_with_every_row_as_it_was(before: DbSettings) -> None:
    was, had = layout(before), rows(before)
    saved: list[object] = []

    def save() -> None:
        saved.append(layout(before))

    changes = bootstrap(before, [OWN], save)
    assert "renamed schema ask to garden" in changes
    assert f"garden reads through {ROLE}, and not {ASK_ROLE}" in changes
    assert saved == [was]  # once, and before anything moved
    assert run_migrations(before, [OWN]) == []
    audit_database(before, [OWN])
    assert rows(before) == had
    with before.connect(ROLE) as conn:
        assert conn.execute("select name from garden.crops order by 1").fetchall() == [
            ("Kale",),
            ("Leek",),
        ]
    with pytest.raises(psycopg.OperationalError, match="CONNECT privilege"):
        before.connect(ASK_ROLE)
    assert bootstrap(before, [OWN], save) == [] and len(saved) == 1

    bootstrap(before, [GARDEN], save)
    audit_database(before, [GARDEN])
    assert layout(before) == was and rows(before) == had


def test_the_result_is_like_a_new_database(before: DbSettings) -> None:
    bootstrap(before, [OWN])
    new = replace(before, database=new_name())
    try:
        bootstrap(new, [OWN])
        with new.connect(OWNER_ROLE) as conn:  # its files make the views under the old name
            assert conn.execute("select to_regnamespace('garden') is null").fetchone() == (False,)
        ours, fresh = layout(before), layout(new)
        for part in ("new ones", "settings"):
            assert [r for r in ours[part] if "redoubt_owner" not in r] == fresh[part]
        assert [r for r in ours["schemas"] if r[0] != "public"] == [
            r for r in fresh["schemas"] if r[0] != "public"
        ]
    finally:
        drop_database(before, new.database)


def test_an_older_version_that_ran_in_between_does_no_harm(before: DbSettings) -> None:
    """It makes its old schema again, with nothing in it, and writes its names down."""
    had = rows(before)
    bootstrap(before, [OWN])
    owner = GARDEN.owner_role
    run(
        before,
        f"create schema ask authorization {owner}",
        f"grant usage on schema ask to {ASK_ROLE}",
        f"alter default privileges for role {owner} in schema ask"
        f" grant select on tables to {ASK_ROLE}",
        f"grant connect on database {before.database} to {ASK_ROLE}",
        f"update installed_app set read_role = '{ASK_ROLE}', read_schema = 'ask'",
    )
    bootstrap(before, [OWN])
    audit_database(before, [OWN])
    assert rows(before) == had
    with before.connect(ROLE) as conn:
        assert conn.execute("select count(*) from garden.crops").fetchone() == (2,)


@pytest.mark.parametrize(
    ("spoil", "why"),
    [
        (
            f"create schema garden authorization {GARDEN.owner_role}"
            " create view garden.mine as select 1 as one",
            "has views in ask and in garden",
        ),
        ("create schema garden", "wants the schema garden, which is postgres's"),
        ("alter schema ask owner to postgres", "wants the schema ask, which is postgres's"),
        ("alter schema ask rename to lost", "is not here"),
    ],
)
def test_what_it_can_not_tell_is_left_for_a_person(
    before: DbSettings, spoil: str, why: str
) -> None:
    run(before, spoil)
    was = layout(before)
    with pytest.raises(BootstrapError, match=why):
        bootstrap(before, [OWN])
    assert layout(before) == was
    with before.connect(OWNER_ROLE) as conn:
        kept = conn.execute("select read_role, read_schema from installed_app").fetchone()
    assert kept == (ASK_ROLE, "ask")


def test_it_is_all_or_nothing(before: DbSettings, monkeypatch: pytest.MonkeyPatch) -> None:
    was = layout(before)

    def failing() -> None:
        raise OSError("the disk is full")

    with pytest.raises(OSError, match="full"):  # no backup, no move
        bootstrap(before, [OWN], failing)
    assert layout(before) == was

    monkeypatch.setattr("redoubt.db.moving.LOCK_TIMEOUT", "100ms")
    with before.connect(SUPERUSER) as conn:
        conn.execute("select pg_advisory_xact_lock(%s)", (SETUP_LOCK,))
        with pytest.raises(BootstrapError, match="try again"):
            bootstrap(before, [OWN])
    assert layout(before) == was

    def cut_off(*_: object) -> None:
        raise RuntimeError("cut off")

    monkeypatch.setattr("redoubt.db.moving._hand_over", cut_off)  # after the schema's new name
    with pytest.raises(RuntimeError):
        bootstrap(before, [OWN])
    assert layout(before) == was


def test_a_role_that_nothing_uses_any_more_is_removed(before: DbSettings) -> None:
    first = replace(OWN, read_role="redoubt_read_before")
    bootstrap(before, [first])
    assert "removed role redoubt_read_before" in bootstrap(before, [OWN])
    audit_database(before, [OWN])


def test_nothing_but_setup_moves_it(before: DbSettings) -> None:
    was = layout(before)
    with pytest.raises(MigrationError, match="Run `redoubt db setup`"):
        run_migrations(before, [OWN])
    with pytest.raises(AuditError, match="garden reads through other names"):
        audit_database(before, [OWN])
    assert layout(before) == was


def test_views_from_before_apps_were_written_down_are_not_lost_sight_of(
    before: DbSettings,
) -> None:
    run(before, "delete from installed_app")
    with pytest.raises(BootstrapError, match="has data here, and its schema garden is not"):
        bootstrap(before, [OWN])
    with before.connect(OWNER_ROLE) as conn:
        assert conn.execute("select to_regnamespace('garden')").fetchone() == (None,)


def test_the_command_saves_a_backup_that_can_be_put_back(
    before: DbSettings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    template: str,
) -> None:
    monkeypatch.setenv("REDOUBT_DATABASE", before.database)
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(tmp_path / "traces"))
    monkeypatch.setattr("redoubt.db.packs.load_part", lambda _: OWN)
    assert main(["db", "setup"]) == 0
    said = capsys.readouterr().out
    (file,) = (tmp_path / "backups").iterdir()
    assert f"Saved a backup: {file}" in said and "renamed schema ask to garden" in said
    assert main(["db", "setup"]) == 0
    assert "Saved a backup" not in capsys.readouterr().out

    older = replace(before, database=new_name())  # as the version before made it
    try:
        build_database(older, template, [GARDEN])
        restore_backup(older, file)
        audit_database(older, [GARDEN])
        with older.connect(ASK_ROLE) as conn:
            assert conn.execute("select count(*) from ask.crops").fetchone() == (2,)
    finally:
        drop_database(before, older.database)


# --- Two apps that want the same --------------------------------------------------------------


@pytest.mark.parametrize(
    ("role", "schema", "what"),
    [
        (ASK_ROLE, "ask", "the login redoubt_ask and the schema ask"),
        (ASK_ROLE, "boats", "the login redoubt_ask"),
        ("redoubt_read_boat", "ask", "the schema ask"),
    ],
)
def test_two_apps_that_clash_are_both_named(role: str, schema: str, what: str) -> None:
    boat = PackDb("boat", Path(), role, schema)
    with pytest.raises(BootstrapError) as caught:
        role_specs([boat, GARDEN])
    said = "boat and garden can't be in one Redoubt: both read through"
    assert str(caught.value).startswith(f"{said} {what}.")


def test_the_password_of_a_read_login_is_worked_out() -> None:
    settings = DbSettings("", 0, "", {"REDOUBT_OWNER_PASSWORD": "one"})
    mine, boats = (settings.password_for(f"redoubt_read_{n}") for n in ("garden", "boat"))
    assert mine != boats and len(mine) == 64 and "one" not in mine
    assert mine != settings.password_for("redoubt_pack_garden")
    with pytest.raises(SettingsError, match="REDOUBT_ASK_PASSWORD"):
        settings.password_for(ASK_ROLE)
