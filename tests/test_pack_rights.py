"""What an app's migrations can't do (ADR 0144), and how a household from before it moves over."""

from collections.abc import Callable, Iterator
from dataclasses import replace
from pathlib import Path

import psycopg
import pytest
from databases import ASK_ROLE, build_database, drop_database, new_name
from old_layout import build_old, layout
from psycopg import errors

from redoubt.db.audit import AuditError, audit_database
from redoubt.db.backup import restore_backup, save_backup
from redoubt.db.bootstrap import (
    APP_ROLE,
    HARNESS_TABLES,
    OWNER_ROLE,
    BootstrapError,
    bootstrap,
    role_specs,
)
from redoubt.db.migrate import LOCK_KEY, MigrationError, load_migrations, run_migrations
from redoubt.db.packs import PackDb
from redoubt.db.settings import SUPERUSER, DbSettings
from redoubt.query_isolation import ReadLogin, WrongRoleError, run_generated_sql

APP = "redoubt_pack_visitor"
Ship = Callable[..., PackDb]


@pytest.fixture
def ship(fresh_settings: DbSettings, tmp_path: Path) -> Iterator[Ship]:
    """An app with these migrations, in a database that is ready for it."""

    def make(*texts: str) -> PackDb:
        for number, text in enumerate(texts, 1):
            (tmp_path / f"{number:04}_step.sql").write_text(text)
        pack = PackDb("visitor", tmp_path, ASK_ROLE, "ask")
        bootstrap(fresh_settings, [pack])
        return pack

    yield make
    drop_database(fresh_settings, fresh_settings.database)
    with fresh_settings.connect(SUPERUSER, database="postgres", autocommit=True) as conn:
        conn.execute(f"drop role if exists {APP}".encode())


FUNCTION = "create function planted() returns trigger language plpgsql as 'begin return new; end'"


@pytest.mark.parametrize(
    "text",
    [
        # Members' notes, however they are asked for.
        "create table copied as select * from memory_entry",
        "create view ask.notes as select content from memory_entry; select * from ask.notes",
        "alter table memory_entry disable row level security",
        "create policy mine on memory_entry using (true)",
        "create table child () inherits (public.memory_entry)",
        "copy memory_entry to stdout",
        # The rest of the harness's tables.
        "select * from proposal",
        "update household set data_origin = 'synthetic'",
        "insert into approval (proposal_id) values (gen_random_uuid())",
        "delete from schema_migrations",
        "create table points (at uuid references membership(id))",
        "create table points (name text references app_user(display_name))",
        "create trigger mine before insert on approval execute function"
        " suppress_redundant_updates_trigger()",
        "drop table write_log cascade",
        "create table public.planted (id int)",
        "create schema planted",
        # Becoming somebody who may.
        "set role redoubt_owner",
        "reset role; reset session authorization; select * from memory_entry",
        "set session authorization redoubt_owner",
        "grant redoubt_owner to current_user",
        "alter role current_user superuser",
        "alter role redoubt_owner password 'x'",
        # Code that somebody with more rights would run.
        FUNCTION,
        "create function planted() returns int language sql as 'select 1'",
        "do $$ begin perform 1; end $$",
        "copy (select 1) to program 'true'",
        "select pg_read_file('/etc/passwd')",
    ],
)
def test_an_app_that_reaches_outside_its_own_tables_is_refused(
    ship: Ship, fresh_settings: DbSettings, text: str
) -> None:
    pack = ship("create table mine (id int);", text)
    with pytest.raises(errors.InsufficientPrivilege):
        run_migrations(fresh_settings, [pack])
    with fresh_settings.connect(OWNER_ROLE) as conn:
        applied = conn.execute(
            "select version from schema_migrations where migration_set = 'visitor'"
        ).fetchall()
    assert applied == [(1,)]


def test_an_app_can_not_reach_another_apps_tables(
    ship: Ship, fresh_settings: DbSettings, packs: list[PackDb], tmp_path: Path
) -> None:
    bootstrap(fresh_settings, packs)
    run_migrations(fresh_settings, packs)
    folder = tmp_path / "second"
    folder.mkdir()
    pack = PackDb("visitor", folder, "redoubt_ask", "visitor_ask")
    ship()  # makes the role, which the fixture takes away again
    for text in ("select * from pack_garden.harvest", "select * from ask.harvests"):
        with (
            fresh_settings.connect(pack.owner_role) as conn,
            pytest.raises(errors.InsufficientPrivilege),
        ):
            conn.execute(text.encode())


def test_what_an_app_needs_still_works(ship: Ship, fresh_settings: DbSettings) -> None:
    pack = ship(
        "create table thing (id serial primary key, home uuid references household(id),"
        " batch uuid references import_batch(id), name text);"
        " create view ask.things with (security_barrier = true) as select name from thing;"
    )
    assert run_migrations(fresh_settings, [pack])[-1] == "visitor/0001_step.sql"
    audit_database(fresh_settings, [pack])
    with fresh_settings.connect(APP_ROLE) as conn:
        conn.execute("insert into thing (name) values ('ladder')")
    with fresh_settings.connect(ASK_ROLE) as conn:
        assert conn.execute("select name from ask.things").fetchall() == [("ladder",)]


# It would let redoubt_app read the notes of whoever `who` is.
SWITCH = "set_config('app.membership_id', who, true) is not null"
SWITCH_TO_X = "set_config('app.membership_id', 'x', true)"


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("create table session (id int)", "session is in pack_visitor and in public"),
        ("grant select on ask.v to public", "public has SELECT on ask.v"),
        ("create table t (id int); grant select on t to redoubt_ask", "redoubt_ask has SELECT"),
        ("grant usage on schema pack_visitor to redoubt_ask", "has USAGE on schema pack_visitor"),
        ("alter role current_user set role = 'x'", "has unexpected login settings"),
        ("create aggregate total (int) (sfunc = int4pl, stype = int)", "unexpected function"),
        ("create view peek with (security_invoker) as select content from memory_entry", "peek"),
        ("create table ask.kept (id int)", "ask.kept is a table"),
        (f"create table t (who text check ({SWITCH}))", "calls set_config"),
        (f"create table t (who text default {SWITCH_TO_X})", "t calls set_config"),
        (f"create domain d as text check ({SWITCH.replace('who', 'value')})", "calls set_config"),
        (f"create view w as select {SWITCH_TO_X}", "w calls set_config"),
        ("create operator ## (rightarg = int4, function = int4abs)", "unexpected operator"),
        ("create rule r as on insert to ask.v do instead nothing", "unexpected rule"),
    ],
)
def test_what_an_app_may_do_with_its_own_is_still_checked(
    ship: Ship, fresh_settings: DbSettings, text: str, problem: str
) -> None:
    pack = ship(f"create view ask.v with (security_barrier = true) as select 1 as one; {text}")
    run_migrations(fresh_settings, [pack])
    with pytest.raises(AuditError, match=problem):
        audit_database(fresh_settings, [pack])


def test_a_harness_table_wins_over_an_apps_table_of_the_same_name(
    ship: Ship, fresh_settings: DbSettings
) -> None:
    run_migrations(fresh_settings, [ship("create table approval (id int, bait int)")])
    with (
        fresh_settings.connect(APP_ROLE) as conn,
        pytest.raises(errors.UndefinedColumn),
    ):
        conn.execute("select bait from approval")


def test_a_restore_never_runs_an_apps_check_as_the_superuser(
    ship: Ship, fresh_settings: DbSettings, tmp_path: Path
) -> None:
    """A check can call what only a superuser may, such as reading a file on the server."""
    pack = ship(
        "create table thing (id serial primary key,"
        " name text check (not current_setting('is_superuser')::bool))"
    )
    run_migrations(fresh_settings, [pack])
    with fresh_settings.connect(APP_ROLE, autocommit=True) as conn:
        conn.execute("insert into thing (name) values ('a'), ('b')")
        saved = save_backup(conn, tmp_path / "saved")
    drop_database(fresh_settings, fresh_settings.database)
    bootstrap(fresh_settings, [pack])
    run_migrations(fresh_settings, [pack])
    assert restore_backup(fresh_settings, saved) == 2
    with fresh_settings.connect(APP_ROLE) as conn:
        row = conn.execute("insert into thing (name) values ('c') returning id").fetchone()
    assert row == (3,)


def test_a_check_that_takes_back_its_role_gets_nothing_from_a_restore(
    ship: Ship, fresh_settings: DbSettings, tmp_path: Path
) -> None:
    """`set role` on the superuser's login would not do: an expression can undo it."""
    pack = ship("create table thing (first text, second text)")
    run_migrations(fresh_settings, [pack])
    with fresh_settings.connect(APP_ROLE, autocommit=True) as conn:
        conn.execute("insert into thing values ('a', 'b')")
        saved = save_backup(conn, tmp_path / "saved")
    drop_database(fresh_settings, fresh_settings.database)
    ship(
        # Two types, because Postgres looks at the second only after it has run the first.
        "create domain one as text check (set_config('role', 'none', true) <> '');"
        " create domain two as text check (pg_read_file('PG_VERSION') <> '');"
        " create table thing (first one, second two);"
    )
    run_migrations(fresh_settings, [pack])
    with pytest.raises(errors.InsufficientPrivilege):
        restore_backup(fresh_settings, saved)
    with fresh_settings.connect(OWNER_ROLE) as conn:  # nothing is left that turns checks off
        row = conn.execute(
            "select count(*) from pg_db_role_setting s join pg_roles r on r.oid = s.setrole"
            " where r.rolname = %s",
            (APP,),
        ).fetchone()
    assert row == (0,)


def test_setup_puts_right_what_an_app_stored_for_its_role(
    ship: Ship, fresh_settings: DbSettings
) -> None:
    pack = ship("alter role current_user in database postgres set work_mem = '1GB'")
    run_migrations(fresh_settings, [pack])
    with pytest.raises(AuditError, match="in database postgres"):
        audit_database(fresh_settings, [pack])
    assert bootstrap(fresh_settings, [pack]) == [
        f"reset the settings of role {APP} in database postgres"
    ]
    audit_database(fresh_settings, [pack])


@pytest.mark.parametrize("end", ["commit", "rollback", "commit; begin"])
def test_a_file_that_ends_its_transaction_is_refused(
    ship: Ship, fresh_settings: DbSettings, end: str
) -> None:
    pack = ship(f"create table mine (id int); {end}; select 1")
    with pytest.raises(MigrationError, match="ends its transaction"):
        run_migrations(fresh_settings, [pack])
    with fresh_settings.connect(OWNER_ROLE) as conn:
        row = conn.execute(
            "select count(*) from schema_migrations where migration_set = 'visitor'"
        ).fetchone()
    assert row == (0,)


def test_a_file_that_waits_for_a_lock_stops(
    ship: Ship, fresh_settings: DbSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("redoubt.db.migrate.PACK_LOCK_TIMEOUT", "100ms")
    pack = ship(f"select pg_advisory_xact_lock({LOCK_KEY})")
    with pytest.raises(errors.LockNotAvailable):
        run_migrations(fresh_settings, [pack])


def test_an_apps_own_role_never_runs_a_models_sql(fresh_settings: DbSettings) -> None:
    with pytest.raises(WrongRoleError):
        run_generated_sql(ReadLogin(fresh_settings, APP), APP, "select 1")


@pytest.mark.parametrize(
    "pack",
    [
        PackDb("harness", Path(), ASK_ROLE, "ask"),
        PackDb("My app", Path(), ASK_ROLE, "ask"),
        PackDb("visitor", Path(), ASK_ROLE, "public"),
        PackDb("visitor", Path(), ASK_ROLE, "pack_visitor"),
        PackDb("visitor", Path(), ASK_ROLE, "pg_temp"),
        PackDb("visitor", Path(), "redoubt_pack_garden", "ask"),
    ],
)
def test_a_name_that_belongs_to_somebody_else_is_refused(pack: PackDb) -> None:
    with pytest.raises(BootstrapError):
        role_specs([pack])


def test_the_list_of_the_harnesss_tables_is_right(fresh_settings: DbSettings) -> None:
    bootstrap(fresh_settings, [])
    run_migrations(fresh_settings, [])
    with fresh_settings.connect(OWNER_ROLE) as conn:
        rows = conn.execute(
            "select relname from pg_class where relkind = 'r'"
            " and relnamespace = 'public'::regnamespace"
        ).fetchall()
    assert {row[0] for row in rows} == HARNESS_TABLES


# --- A household from before -------------------------------------------------------------------


@pytest.fixture
def old(fresh_settings: DbSettings, packs: list[PackDb]) -> DbSettings:
    build_old(fresh_settings, packs)
    with fresh_settings.connect(OWNER_ROLE) as conn:
        conn.execute("insert into crop (name) values ('Kale'), ('Leek')")
    return fresh_settings


def rows_as_written(conn: psycopg.Connection[tuple[object, ...]]) -> list[tuple[object, ...]]:
    return conn.execute("select xmin::text, ctid::text, c.* from crop c order by id").fetchall()


def test_an_old_household_moves_over_and_ends_up_like_a_new_one(
    old: DbSettings, built_layout: dict[str, object], packs: list[PackDb]
) -> None:
    with pytest.raises(AuditError, match="harvest is not a table of the harness"):
        audit_database(old, packs)
    with old.connect(APP_ROLE) as conn:
        before = rows_as_written(conn)
    bootstrap(old, packs)
    assert run_migrations(old, packs) == []
    audit_database(old, packs)
    assert layout(old) == built_layout
    with old.connect(APP_ROLE) as conn:
        assert rows_as_written(conn) == before  # moved, and not written again
        row = conn.execute("insert into crop (name) values ('Pea') returning id").fetchone()
        assert row == (3,)
    assert bootstrap(old, packs) == []


@pytest.fixture
def built_layout(
    base_settings: DbSettings, packs: list[PackDb], template: str
) -> dict[str, object]:
    settings = replace(base_settings, database=new_name())
    try:
        build_database(settings, template, packs)
        return dict(layout(settings))
    finally:
        drop_database(base_settings, settings.database)


def test_a_backup_from_before_goes_into_a_new_database(
    old: DbSettings, packs: list[PackDb], tmp_path: Path
) -> None:
    with old.connect(APP_ROLE, autocommit=True) as conn:
        saved = save_backup(conn, tmp_path)
    drop_database(old, old.database)
    bootstrap(old, packs)
    run_migrations(old, packs)
    assert restore_backup(old, saved) == 2
    with old.connect(APP_ROLE) as conn:
        assert conn.execute("select name from crop order by id").fetchall() == [
            ("Kale",),
            ("Leek",),
        ]


def test_tables_of_two_apps_in_one_place_are_left_for_a_person(
    old: DbSettings, packs: list[PackDb]
) -> None:
    with old.connect(OWNER_ROLE) as conn:
        conn.execute(
            "insert into schema_migrations (migration_set, version, file_name, sha256)"
            " values ('other', 1, '0001_x.sql', '')"
        )
    with pytest.raises(BootstrapError, match=r"garden.*other"):
        bootstrap(old, packs)
    with old.connect(OWNER_ROLE) as conn:  # nothing half moved
        assert conn.execute("select count(*) from public.crop").fetchone() == (2,)
        assert conn.execute("select to_regnamespace('pack_garden')").fetchone() == (None,)


def test_migrate_alone_says_that_setup_is_needed(old: DbSettings, tmp_path: Path) -> None:
    (tmp_path / "0001_x.sql").write_text("select 1;")
    pack = PackDb("nobody", tmp_path, ASK_ROLE, "ask")
    with pytest.raises(MigrationError, match="redoubt db setup"):
        run_migrations(old, [pack])


def test_a_replaced_file_is_named_by_its_hash(tmp_path: Path) -> None:
    (tmp_path / "0001_x.sql").write_text(f"-- replaces sha256 {'a' * 64}\nselect 1;")
    (one,) = load_migrations("x", tmp_path)
    assert one.replaces == ("a" * 64,)
