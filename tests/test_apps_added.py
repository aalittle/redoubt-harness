"""`redoubt app`: an app goes in from one file, works, and comes out again with all it saved
(ADR 0146). The apps are made up, and are packed here by hand."""

import io
import sys
import tracemalloc
import zipfile
from collections.abc import Callable, Iterable, Iterator
from dataclasses import replace
from importlib.metadata import EntryPoint, distributions
from itertools import count
from pathlib import Path

import psycopg
import pytest
from databases import build_database, drop_database, new_name, one
from psycopg.rows import TupleRow

from redoubt.apps import INTERFACE, AppError, added_apps, apps_dir, entry_points
from redoubt.cli import main
from redoubt.db.apps import RemovalError, take_out
from redoubt.db.audit import AuditError, audit_database
from redoubt.db.backup import save_backup
from redoubt.db.bootstrap import APP_ROLE, OWNER_ROLE
from redoubt.db.migrate import LOCK_KEY
from redoubt.db.packs import PackDb, discover_packs
from redoubt.db.settings import SUPERUSER, DbSettings

NUMBERS = count()
FIRST = """
create table oar (id int generated always as identity primary key, length int not null,
                  batch uuid references import_batch(id));
create view ask.oars with (security_barrier) as select id, length from oar;
"""
PACK = """
from pathlib import Path
from redoubt.app import PackDb, PackSpec
from redoubt.app.screens import PackSurface

def build():
    return PackSpec(name={name!r}, read_schema={schema!r}, surface={surface})

DB = PackDb(name={name!r}, migrations_dir=Path(__file__).parent / "sql", read_role={role!r},
            read_schema={schema!r}, build=build)
"""
COMMAND = """
def configure(parser):
    parser.set_defaults(handler=lambda args: print("{version} sails") or 0)
"""
Pack = Callable[..., Path]


def wheel(path: Path, files: dict[str, str]) -> Path:
    with zipfile.ZipFile(path, "w") as made:
        for name, text in files.items():
            made.writestr(name, text)
    return path


@pytest.fixture
def pack_app(tmp_path: Path) -> Pack:
    """Make the file of an app. Each has a package of its own, because Python keeps the first."""

    def make(
        name: str = "boat",
        version: str = "1.0",
        sql: Iterable[str] = (FIRST,),
        surface: str = "PackSurface()",
        package: str | None = None,
        change: dict[str, str | None] | None = None,
        role: str = "redoubt_ask",
        schema: str = "ask",
        command: str | None = None,
    ) -> Path:
        package = package or f"{name}_{next(NUMBERS)}"
        about = f"{package}-{version}.dist-info"
        files: dict[str, str | None] = {
            f"{package}/__init__.py": f"REDOUBT_INTERFACE = {INTERFACE}\n",
            f"{package}/pack.py": PACK.format(name=name, surface=surface, role=role, schema=schema),
            f"{package}/command.py": COMMAND.format(version=version),
            f"{about}/METADATA": f"Metadata-Version: 2.1\nName: test-{package}\n"
            f"Version: {version}\nSummary: Counts oars\nRequires-Dist: redoubt-harness>=0.4\n",
            f"{about}/WHEEL": "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
            f"{about}/entry_points.txt": f"[redoubt.packs]\n{name} = {package}.pack:DB\n"
            f"[redoubt.commands]\n{command or name} = {package}.command:configure\n",
        }
        for number, text in enumerate(sql, 1):
            files[f"{package}/sql/{number:04}_step.sql"] = text
        for key, text in (change or {}).items():
            files[key.format(package=package, about=about)] = text
        folder = tmp_path / f"file{next(NUMBERS)}"
        folder.mkdir()
        return wheel(
            folder / f"{package}-{version}-py3-none-any.whl",
            {key: text for key, text in files.items() if text is not None},
        )

    return make


@pytest.fixture
def home(
    fresh_settings: DbSettings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[DbSettings]:
    """A person with Postgres and no app. What this Python has installed is left out."""
    monkeypatch.setenv("REDOUBT_DATABASE", fresh_settings.database)
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(tmp_path / "mine" / "traces"))
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.setattr(sys, "path", list(sys.path))

    def found(*, group: str) -> list[EntryPoint]:
        folders = [str(folder) for folder in added_apps().values()]
        every = [entry for one in distributions(path=folders) for entry in one.entry_points]
        list(entry_points(group=group))  # for what it does to Python's path
        return [entry for entry in every if entry.group == group]

    monkeypatch.setattr("redoubt.cli.entry_points", found)
    monkeypatch.setattr("redoubt.db.packs.entry_points", found)
    monkeypatch.setattr("redoubt.app_command.installed_with_python", dict[str, str])
    monkeypatch.setattr("redoubt.app_file.installed_with_python", dict[str, str])
    yield fresh_settings
    drop_database(fresh_settings, fresh_settings.database)
    with fresh_settings.connect(SUPERUSER, database="postgres", autocommit=True) as conn:
        for name in ("boat", "raft"):
            conn.execute(f"drop role if exists redoubt_pack_{name}".encode())


def ask(settings: DbSettings, query: str, *params: object) -> list[TupleRow]:
    with settings.connect(SUPERUSER, autocommit=True) as conn:
        return conn.execute(query.encode(), params).fetchall()


def use(settings: DbSettings) -> None:
    """A household, an import, a change that was approved and one that waits. As redoubt_app."""
    assert main(["household", "create", "Test", "--owner", "Ana"]) == 0
    with settings.connect(APP_ROLE, autocommit=True) as conn:
        member = one(conn, b"select id from membership")
        batch = one(
            conn,
            b"insert into import_batch (imported_by, file_sha256, profile, rows_seen, rows_added,"
            b" rows_superseded) values (%s, 'x', 'oars', 1, 1, 0) returning id",
            member,
        )
        conn.execute("insert into oar (length, batch) values (240, %s)", (batch,))
        conn.execute(
            "insert into write_log (import_batch, applied_by, target_table, target_id, after)"
            " values (%s, %s, 'oar', '1', '{}')",
            (batch, member),
        )
        for kind, status in (("cut_oar", "applied"), ("cut_oar", "pending"), ("add_member", "")):
            proposal = one(
                conn,
                b"insert into proposal (proposed_by, agent, kind, payload, reason, status,"
                b" expires_at) values (%s, 'x', %s, '{}', '', %s, now() + interval '1 day')"
                b" returning id",
                member,
                kind,
                status or "applied",
            )
            if status == "pending":
                continue
            approval = one(
                conn,
                b"insert into approval (proposal_id, decided_by, decision)"
                b" values (%s, %s, 'approved') returning id",
                proposal,
                member,
            )
            conn.execute(
                "insert into write_log (proposal_id, approval_id, applied_by, target_table,"
                " target_id) values (%s, %s, %s, %s, '1')",
                (proposal, approval, member, "oar" if status else "membership"),
            )


def test_an_app_is_added_used_and_removed(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    assert main(["app", "list"]) == 0
    assert "No app is installed" in capsys.readouterr().out
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    said = capsys.readouterr().out
    assert "boat 1.0: Counts oars" in said and "full access" in said and "boat is ready" in said
    assert main(["boat"]) == 0
    assert capsys.readouterr().out == "1.0 sails\n"
    assert main(["app", "list"]) == 0
    assert capsys.readouterr().out == "boat 1.0\n"
    audit_database(home, discover_packs())
    use(home)
    capsys.readouterr()

    assert main(["app", "remove", "boat", "--yes"]) == 0
    said = capsys.readouterr().out
    assert "1 rows in\n1 tables" in said and "1 proposed changes" in said
    # The backup has what is deleted next.
    [backup] = (tmp_path / "mine" / "backups").iterdir()
    assert zipfile.ZipFile(backup).read("oar.copy").startswith(b"1\t240\t")
    assert not list(apps_dir().iterdir())
    audit_database(home, [])
    assert main(["db", "setup"]) == 0
    assert "0 change(s)" in capsys.readouterr().out
    assert ask(home, "select count(*) from pg_namespace where nspname in ('ask', 'pack_boat')") == [
        (0,)
    ]
    assert ask(home, "select 1 from pg_roles where rolname = 'redoubt_pack_boat'") == []
    assert ask(home, "select migration_set from schema_migrations where version = 1") == [
        ("harness",)
    ]
    # What was the app's is gone from the harness's record too, and the rest is not.
    assert ask(home, "select count(*) from import_batch") == [(0,)]
    assert ask(home, "select kind from proposal") == [("add_member",)]
    assert ask(home, "select target_table from write_log") == [("membership",)]
    assert ask(home, "select count(*) from membership") == [(1,)]

    # And again, from nothing.
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    assert ask(home, "select count(*) from pack_boat.oar") == [(0,)]
    audit_database(home, discover_packs())


def test_both_are_in_the_trace(home: DbSettings, pack_app: Pack, tmp_path: Path) -> None:
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    assert main(["app", "remove", "boat", "--yes"]) == 0
    traces = "".join(one.read_text() for one in (tmp_path / "mine/traces").rglob("*.jsonl"))
    for text in (
        "adding the app boat 1.0, sha256 ",
        "added the app",
        "removing the",
        "removed the",
    ):
        assert text in traces


def test_nothing_happens_when_it_can_not_be_traced(
    home: DbSettings, pack_app: Pack, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "file").write_text("")
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(tmp_path / "file"))
    assert main(["app", "add", str(pack_app()), "--yes"]) == 1
    assert not list(apps_dir().iterdir())


@pytest.mark.parametrize(("typed", "goes_on"), [("yes\n", True), ("y\n", False), ("", False)])
def test_it_asks_first(
    home: DbSettings,
    pack_app: Pack,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    typed: str,
    goes_on: bool,
) -> None:
    file = pack_app(change={"{package}/__init__.py": "raise SystemExit('it ran')\n"})
    monkeypatch.setattr("sys.stdin", io.StringIO(typed))
    if goes_on:
        with pytest.raises(SystemExit, match="it ran"):
            main(["app", "add", str(file)])
    else:
        assert main(["app", "add", str(file)]) == 0
        assert "Nothing was changed" in capsys.readouterr().out
    assert not list(apps_dir().iterdir())

    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    monkeypatch.setattr("sys.stdin", io.StringIO(typed))
    assert main(["app", "remove", "boat"]) == 0
    assert ("boat" in added_apps()) is not goes_on


def test_a_second_app_with_screens_is_added_beside_the_first(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    tables = FIRST.replace("ask", "raft").replace("oar", "paddle")
    raft = pack_app("raft", role="redoubt_read_raft", schema="raft", sql=[tables])
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    assert main(["app", "add", str(raft), "--yes"]) == 0
    assert set(added_apps()) == {"boat", "raft"}
    audit_database(home, discover_packs())


def test_an_app_with_no_screens_can_be_added_beside_one(
    home: DbSettings, pack_app: Pack, monkeypatch: pytest.MonkeyPatch
) -> None:
    """And each is removed without a change to what the other has."""
    monkeypatch.setenv("REDOUBT_RAFT_PASSWORD", "raft")
    raft = pack_app(
        "raft",
        surface="None",
        role="redoubt_raft",
        schema="raft",
        sql=["create table log (id int, batch uuid references import_batch(id));"],
    )
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    assert main(["app", "add", str(raft), "--yes"]) == 0
    use(home)
    assert main(["app", "remove", "raft", "--yes"]) == 0
    audit_database(home, discover_packs())
    assert ask(home, "select length from pack_boat.oar") == [(240,)]
    assert ask(home, "select count(*) from write_log") == [(3,)]
    assert main(["app", "add", str(raft), "--yes"]) == 0
    assert main(["app", "remove", "boat", "--yes"]) == 0
    audit_database(home, discover_packs())
    assert ask(home, "select target_table from write_log") == [("membership",)]
    assert ask(home, "select count(*) from import_batch") == [(0,)]
    assert main(["app", "remove", "raft", "--yes"]) == 0


def test_a_newer_file_takes_its_place_and_keeps_the_data(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    use(home)
    newer = pack_app(version="2.0", sql=[FIRST, "alter table oar add column wood text;"])
    capsys.readouterr()
    assert main(["app", "add", str(newer), "--yes"]) == 0
    assert "takes the place of version 1.0, and keeps its data" in capsys.readouterr().out
    assert main(["boat"]) == 0
    assert capsys.readouterr().out == "2.0 sails\n"
    assert ask(home, "select length, wood from pack_boat.oar") == [(240, None)]


@pytest.mark.parametrize(
    "sql", [["creat table x"], [FIRST, "creat table x"], [FIRST, "create table harness ();commit"]]
)
def test_an_app_that_fails_leaves_nothing(
    home: DbSettings, pack_app: Pack, sql: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["app", "add", str(pack_app(sql=sql)), "--yes"]) == 1
    assert capsys.readouterr().err.startswith("error: ")
    assert not list(apps_dir().iterdir())
    audit_database(home, [])
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0


def test_a_bad_first_app_in_a_new_database_leaves_nothing(home: DbSettings, pack_app: Pack) -> None:
    file = pack_app(change={"{package}/sql/9_wrong.sql": ""})
    assert main(["app", "add", str(file), "--yes"]) == 1
    assert ask(home, "select 1 from pg_namespace where nspname = 'pack_boat'") == []
    assert main(["db", "setup"]) == 0


def test_a_newer_file_that_fails_puts_the_older_one_back(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    use(home)
    newer = pack_app(version="2.0", sql=[FIRST, "creat table x"])
    assert main(["app", "add", str(newer), "--yes"]) == 1
    capsys.readouterr()
    assert main(["app", "list"]) == 0
    assert capsys.readouterr().out == "boat 1.0\n"
    audit_database(home, discover_packs())
    assert ask(home, "select length from pack_boat.oar") == [(240,)]


def test_a_newer_file_that_fails_halfway_stays_with_its_tables(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    use(home)
    newer = pack_app(version="2.0", sql=[FIRST, "create table hull ();", "creat table x"])
    assert main(["app", "add", str(newer), "--yes"]) == 1
    assert "not all of its tables are up to date. Its data is as it was" in capsys.readouterr().err
    assert ask(home, "select length from pack_boat.oar") == [(240,)]
    fixed = pack_app(version="2.1", sql=[FIRST, "create table hull ();", "create table x ();"])
    assert main(["app", "add", str(fixed), "--yes"]) == 0
    audit_database(home, discover_packs())


def test_an_app_whose_files_are_gone(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    """Such as after a new computer. It is not taken for something that somebody planted."""
    file = pack_app()
    assert main(["app", "add", str(file), "--yes"]) == 0
    use(home)
    (apps_dir() / "boat").rename(apps_dir().parent / "elsewhere")
    with pytest.raises(AuditError) as caught:
        audit_database(home, discover_packs())
    [problem] = caught.value.problems
    assert "the app boat has data here, and is not installed" in problem
    assert main(["db", "setup"]) == 1  # which leaves it alone
    with pytest.raises(AuditError) as caught:
        audit_database(home, discover_packs())
    assert caught.value.problems == [problem]
    capsys.readouterr()
    assert main(["app", "list"]) == 0
    assert capsys.readouterr().out == "boat  not installed, and its data is still here\n"
    # A file that fails must not take the data with it.
    assert main(["app", "add", str(pack_app(sql=[FIRST, "creat table x"])), "--yes"]) == 1
    assert ask(home, "select length from pack_boat.oar") == [(240,)]
    assert main(["app", "add", str(file), "--yes"]) == 0
    audit_database(home, discover_packs())
    assert ask(home, "select length from pack_boat.oar") == [(240,)]
    (apps_dir() / "boat").rename(apps_dir().parent / "elsewhere again")
    assert main(["app", "remove", "boat", "--yes"]) == 0
    audit_database(home, [])


def test_an_app_for_another_version_can_be_replaced_and_removed(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    """Every other command stops on it, so these two must not load it."""
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    [package] = (one for one in (apps_dir() / "boat").iterdir() if one.suffix != ".dist-info")
    (package / "__init__.py").write_text("raise SystemExit('it ran')\n")
    for name in [name for name in sys.modules if name.startswith(package.name)]:
        del sys.modules[name]
    with pytest.raises(SystemExit, match="it ran"):
        main(["proposals"])
    assert main(["app", "list"]) == 0
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    assert main(["boat"]) == 0
    assert main(["app", "remove", "boat", "--yes"]) == 0
    for text, why in (("", "doesn't say which version"), ("import nothing_here", "not be started")):
        file = pack_app(change={"{package}/__init__.py": text})
        assert main(["app", "add", str(file), "--yes"]) == 1
        assert why in capsys.readouterr().err


def test_a_view_that_somebody_built_on_the_tables_is_not_dropped(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    with home.connect(SUPERUSER, autocommit=True) as conn:
        conn.execute("create view public.mine as select * from pack_boat.oar")
    assert main(["app", "remove", "boat", "--yes"]) == 1
    assert "something outside the app is built on its tables" in capsys.readouterr().err
    assert ask(home, "select count(*) from mine") == [(0,)]
    assert "boat" in added_apps()
    assert ask(home, "select name from installed_app") == [("boat",)]


def test_tables_in_use_are_waited_for_and_then_left(
    home: DbSettings,
    pack_app: Pack,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("redoubt.db.apps.LOCK_TIMEOUT", "200ms")
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    with home.connect(APP_ROLE) as conn:
        conn.execute("select * from oar")
        assert main(["app", "remove", "boat", "--yes"]) == 1
    assert "Stop `redoubt web` and try again" in capsys.readouterr().err
    assert "boat" in added_apps()
    audit_database(home, discover_packs())


def test_a_role_that_another_database_uses_stays(
    home: DbSettings,
    pack_app: Pack,
    template: str,
    packs: list[PackDb],
    base_settings: DbSettings,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The other database keeps working: its app reads through the same login, redoubt_ask."""
    other = replace(base_settings, database=new_name())
    build_database(other, template, packs)
    try:
        assert main(["app", "add", str(pack_app()), "--yes"]) == 0
        assert main(["app", "remove", "boat", "--yes"]) == 0
        assert "The login redoubt_ask stays" in capsys.readouterr().out
        audit_database(home, [])
        audit_database(other, packs)
        with other.connect("redoubt_ask") as conn:
            conn.execute("select * from ask.harvests")
        with pytest.raises(psycopg.OperationalError):
            home.connect("redoubt_ask")
    finally:
        drop_database(base_settings, other.database)


def test_an_update_of_the_tables_that_is_going_on_is_waited_for(
    home: DbSettings,
    pack_app: Pack,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("redoubt.db.apps.LOCK_TIMEOUT", "200ms")
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    with home.connect(SUPERUSER) as conn:
        conn.execute("select pg_advisory_xact_lock(%s)", (LOCK_KEY,))
        assert main(["app", "remove", "boat", "--yes"]) == 1
    assert "try again" in capsys.readouterr().err


@pytest.mark.parametrize("statement", ["select * from", "delete from", "update"])
def test_the_app_role_can_not_touch_the_record(built_settings: DbSettings, statement: str) -> None:
    ending = " set name = 'x'" if statement == "update" else ""
    with (
        built_settings.connect(APP_ROLE) as conn,
        pytest.raises(psycopg.errors.InsufficientPrivilege),
    ):
        conn.execute(f"{statement} installed_app{ending}".encode())


def test_the_audit_reports_a_grant_on_the_record_and_an_app_that_was_not_set_up(
    built_settings: DbSettings, packs: list[PackDb]
) -> None:
    with built_settings.connect(OWNER_ROLE) as conn:
        conn.execute("grant select on installed_app to redoubt_app")
        conn.execute("delete from installed_app")
    with pytest.raises(AuditError) as caught:
        audit_database(built_settings, packs)
    said = str(caught.value)
    assert "redoubt_app has SELECT on public.installed_app" in said
    assert "the app garden is installed, and has no place here yet. Run `redoubt db setup`" in said


def lose_files(name: str) -> None:
    (apps_dir() / name).rename(apps_dir().parent / f"lost {name}")


@pytest.mark.parametrize("schema", ["ask", "pack_boat", "information_schema"])
def test_a_failed_add_never_touches_another_apps_data(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str], schema: str
) -> None:
    """Such as finance after `uv sync` took its files, and then the sample app: both want `ask`."""
    file = pack_app()
    assert main(["app", "add", str(file), "--yes"]) == 0
    use(home)
    lose_files("boat")
    assert main(["app", "add", str(pack_app("raft", schema=schema)), "--yes"]) == 1
    if schema != "information_schema":
        assert "boat has data here, and is not installed" in capsys.readouterr().err
    assert main(["app", "add", str(file), "--yes"]) == 0
    audit_database(home, discover_packs())
    assert ask(home, "select length from ask.oars") == [(240,)]
    assert ask(home, "select count(*) > 0 from information_schema.tables") == [(True,)]


def test_a_schema_that_is_not_the_apps_is_neither_taken_nor_dropped(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["db", "setup"]) == 0
    with home.connect(SUPERUSER, autocommit=True) as conn:
        conn.execute("create schema ask create table mine ()")
    assert main(["app", "add", str(pack_app()), "--yes"]) == 1
    assert "wants the schema ask, which belongs to postgres" in capsys.readouterr().err
    for schema in ("ask", "public", "pg_catalog"):
        with pytest.raises(RemovalError, match="does not belong to boat"):
            take_out(home, PackDb("boat", Path(), "redoubt_ask", schema), [])
    assert ask(home, "select count(*) from ask.mine") == [(0,)]


@pytest.mark.parametrize("role", ["postgres", "redoubt_app", "pg_read_all_data"])
def test_an_app_can_not_read_as_a_role_that_is_not_its_own(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str], role: str
) -> None:
    assert main(["app", "add", str(pack_app(role=role)), "--yes"]) == 1
    assert "each app needs its own" in capsys.readouterr().err
    server = replace(home, database="postgres")
    assert ask(server, "select rolsuper from pg_roles where rolname = 'postgres'") == [(True,)]


def test_an_update_that_reads_through_another_schema_takes_a_new_database(
    home: DbSettings,
    pack_app: Pack,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    assert main(["household", "create", "Ours", "--owner", "Ana"]) == 0
    moved = pack_app(version="2.0", schema="boats", sql=[FIRST.replace("ask", "boats")])
    assert main(["app", "add", str(moved), "--yes"]) == 1
    said = capsys.readouterr().err
    assert "another login or schema" in said and "REDOUBT_DATABASE set to a new name" in said
    audit_database(home, discover_packs())
    # What it says to do, and what the runbook says.
    with home.connect(APP_ROLE, autocommit=True) as conn:
        saved = save_backup(conn, tmp_path)
    beside = replace(home, database=f"{home.database}_new")
    monkeypatch.setenv("REDOUBT_DATABASE", beside.database)
    try:
        assert main(["app", "add", str(moved), "--yes"]) == 0
        assert main(["db", "restore", str(saved)]) == 0
        assert ask(beside, "select name from household") == [("Ours",)]
        audit_database(beside, discover_packs())
    finally:
        with home.connect(SUPERUSER, database="postgres", autocommit=True) as conn:
            conn.execute(f"drop database if exists {beside.database} with (force)".encode())


def test_removing_waits_until_every_app_is_written_down(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    """A database from before this version. What isn't boat's could otherwise be taken for its."""
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    use(home)
    with home.connect(SUPERUSER, autocommit=True) as conn:
        conn.execute("delete from installed_app")
        assert main(["app", "remove", "boat", "--yes"]) == 1
        assert "Run `redoubt db setup`" in capsys.readouterr().err
        assert "boat" in added_apps()
        assert main(["db", "setup"]) == 0
        conn.execute("insert into schema_migrations values ('raft', 1, 'x', 'x')")
        assert main(["app", "remove", "boat", "--yes"]) == 1
        assert "another app is in this database" in capsys.readouterr().err
        assert ask(home, "select count(*) from proposal") == [(3,)]
        conn.execute("delete from schema_migrations where migration_set = 'raft'")
    assert main(["app", "remove", "boat", "--yes"]) == 0


def test_every_app_is_written_down_before_one_of_them_fails(
    home: DbSettings, pack_app: Pack, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("REDOUBT_RAFT_PASSWORD", "raft")
    raft = pack_app("raft", surface="None", role="redoubt_raft", schema="raft", sql=[])
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    assert main(["app", "add", str(raft), "--yes"]) == 0
    with home.connect(SUPERUSER, autocommit=True) as conn:
        conn.execute("delete from installed_app")
        conn.execute("update schema_migrations set sha256 = 'x' where migration_set = 'boat'")
    assert main(["db", "setup"]) == 1
    assert ask(home, "select name from installed_app order by 1") == [("boat",), ("raft",)]


def test_nothing_can_be_saved_between_the_backup_and_the_removal(
    home: DbSettings, pack_app: Pack, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    use(home)
    tried: list[str] = []

    def backup(conn: psycopg.Connection[TupleRow], folder: Path) -> Path:
        made = save_backup(conn, folder)
        with home.connect(APP_ROLE, autocommit=True) as web:
            web.execute("set lock_timeout = '100ms'")
            for late in (
                "insert into oar (length) values (1)",
                "update proposal set status = 'rejected'",
            ):
                with pytest.raises(psycopg.errors.LockNotAvailable):
                    web.execute(late.encode())
                tried.append(late)
        return made

    monkeypatch.setattr("redoubt.db.command.save_backup", backup)
    assert main(["app", "remove", "boat", "--yes"]) == 0
    assert len(tried) == 2


def test_no_backup_means_no_removal(
    home: DbSettings, pack_app: Pack, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    (tmp_path / "file").write_text("")
    monkeypatch.setenv("REDOUBT_BACKUP_DIR", str(tmp_path / "file"))
    assert main(["app", "remove", "boat", "--yes"]) == 1
    assert "boat" in added_apps()
    audit_database(home, discover_packs())


@pytest.mark.parametrize(
    "built_on",
    [
        "alter table visit add column mine pack_boat.oar",
        "create policy mine on visit using (exists (select from pack_boat.oar))",
    ],
)
def test_a_column_or_a_policy_that_uses_the_tables_is_not_dropped(
    home: DbSettings, pack_app: Pack, built_on: str
) -> None:
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    with home.connect(SUPERUSER, autocommit=True) as conn:
        conn.execute(built_on.encode())
    with pytest.raises(RemovalError, match="something outside the app"):
        take_out(home, discover_packs()[0], [])


def test_rights_that_redoubt_did_not_give_are_left_for_a_person(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    with home.connect(SUPERUSER, autocommit=True) as conn:
        conn.execute("grant select on visit to redoubt_ask")
    assert main(["app", "remove", "boat", "--yes"]) == 1
    assert "has rights in this database that Redoubt did not give it" in capsys.readouterr().err
    assert ask(home, "select count(*) from pack_boat.oar") == [(0,)]


# --- the file ---


def test_a_small_file_that_unpacks_to_a_lot_is_refused(
    home: DbSettings,
    pack_app: Pack,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refused(file: Path, why: str) -> None:
        assert main(["app", "add", str(file)]) == 1
        assert why in capsys.readouterr().err
        assert not list(apps_dir().iterdir())

    big = "0" * 20_000_000
    for way in (zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA):  # these unpack all at once
        file = pack_app()
        with zipfile.ZipFile(file, "a", way) as opened:
            opened.writestr("boat/big", big)
        refused(file, "packed in a way")
    # It says that it is small.
    file = pack_app()
    with zipfile.ZipFile(file, "a", zipfile.ZIP_DEFLATED) as opened:
        opened.writestr(f"{file.name.split('-')[0]}/big", big)
    content = file.read_bytes()
    file.write_bytes(content.replace(len(big).to_bytes(4, "little"), (10).to_bytes(4, "little")))
    tracemalloc.start()
    refused(file, "is damaged")
    assert tracemalloc.get_traced_memory()[1] < 5_000_000
    tracemalloc.stop()
    for limit, value in (("MOST_BYTES", 500), ("MOST_FILES", 5), ("MOST_PACKED", 500)):
        with monkeypatch.context() as patch:
            patch.setattr(f"redoubt.app_file.{limit}", value)
            refused(pack_app(), "too big")


def test_a_file_that_the_mac_left_and_a_damaged_app_do_no_harm(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    (apps_dir() / "boat" / ".DS_Store").write_text("")
    capsys.readouterr()
    assert main(["app", "list"]) == 0
    assert capsys.readouterr().out == "boat 1.0\n"
    (apps_dir() / "boat" / "loose").write_text("")
    assert main(["app", "list"]) == 0
    assert capsys.readouterr().out == "boat ?\n"
    assert main(["app", "add", str(pack_app(version="2.0")), "--yes"]) == 0


def test_two_added_apps_can_not_share_a_package(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["app", "add", str(pack_app(package="shared_package")), "--yes"]) == 0
    assert main(["app", "add", str(pack_app("raft", package="shared_package"))]) == 1
    assert "that name is in use" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"../outside.py": ""}, "where none may be: ../outside.py"),
        ({"/tmp/outside.py": ""}, "where none may be"),
        ({"{package}/../../outside.py": ""}, "where none may be"),
        ({"{package}\\outside.py": ""}, "where none may be"),
        ({"loose.py": ""}, "where none may be: loose.py"),
        ({"json/__init__.py": ""}, "one package, and one only"),
        ({"{about}/METADATA": None}, "doesn't say what it is"),
        ({"{about}/entry_points.txt": None}, "has to name one app"),
        (
            {"{about}/entry_points.txt": "[redoubt.packs]\na = {package}.p:X\nb = {package}.p:X\n"},
            "name one",
        ),
        ({"{about}/entry_points.txt": "[redoubt.packs]\nboat = os:X\n"}, "not in its own package"),
        ({"{about}/entry_points.txt": "[redoubt.packs]\n../up = os:X\n"}, "can't be called"),
        ({"{about}/entry_points.txt": "[redoubt.packs]\nboat =\n"}, "can't be read"),
        ({"{package}/A.py": "", "{package}/a.py": ""}, "two files of one name"),
        ({"{about}/WHEEL": "Root-Is-Purelib: false\n"}, "one kind of computer"),
        (
            {"{about}/METADATA": "Name: a\nVersion: 1\nRequires-Dist: left-pad>1\n"},
            "needs left-pad",
        ),
    ],
)
def test_a_file_that_is_not_an_app_is_refused_before_it_asks(
    home: DbSettings,
    pack_app: Pack,
    capsys: pytest.CaptureFixture[str],
    change: dict[str, str | None],
    why: str,
    tmp_path: Path,
) -> None:
    assert main(["app", "add", str(pack_app(change=change))]) == 1
    out = capsys.readouterr()
    assert why in out.err and out.out == ""
    assert not list(apps_dir().iterdir())
    assert not list(tmp_path.rglob("outside.py"))


def test_what_an_app_asks_for_under_a_condition_is_not_missed(
    home: DbSettings, pack_app: Pack
) -> None:
    needs = "Requires-Dist: colorama; sys_platform == 'win32'\nRequires-Dist: x; extra=='dev'\n"
    file = pack_app(change={"{about}/METADATA": f"Name: a\nVersion: 1\n{needs}"})
    assert main(["app", "add", str(file), "--yes"]) == 0


def test_an_app_with_two_names_is_refused(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    text = "[redoubt.packs]\nraft = {package}.pack:DB\n"
    file = pack_app(
        package="two_names",
        change={"{about}/entry_points.txt": text.replace("{package}", "two_names")},
    )
    assert main(["app", "add", str(file), "--yes"]) == 1
    assert "says that it is raft, and its tables say another name" in capsys.readouterr().err
    assert not list(apps_dir().iterdir())


def test_a_link_in_the_file_is_refused(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    file = pack_app()
    link = zipfile.ZipInfo(f"{file.name.split('-')[0]}/link")
    link.external_attr = 0o120777 << 16
    with zipfile.ZipFile(file, "a") as opened:
        opened.writestr(link, "/etc/passwd")
    assert main(["app", "add", str(file)]) == 1
    assert "where none may be" in capsys.readouterr().err


def test_other_files_are_refused(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    damaged = pack_app()
    damaged.write_bytes(damaged.read_bytes()[:200])
    text = tmp_path / "notes.txt"
    text.write_text("x")
    for file, why in (
        (damaged, "is damaged"),
        (text, "ends in .whl"),
        (tmp_path / "none.whl", "there is no file"),
    ):
        assert main(["app", "add", str(file)]) == 1
        assert why in capsys.readouterr().err


@pytest.mark.parametrize("package", ["redoubt", "json", "psycopg"])
def test_an_app_can_not_take_the_name_of_a_package_that_is_here(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str], package: str
) -> None:
    assert main(["app", "add", str(pack_app(package=package))]) == 1
    assert f"called {package}, and that name is in use" in capsys.readouterr().err


def test_an_app_can_not_take_a_command_that_is_here(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["app", "add", str(pack_app(command="ask")), "--yes"]) == 1
    assert "wants the command `redoubt ask`" in capsys.readouterr().err
    assert not list(apps_dir().iterdir())


def test_what_an_app_says_about_itself_is_shown_as_plain_text(
    home: DbSettings,
    pack_app: Pack,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    said = "Name: a\nVersion: 1\x1b[2J\nSummary: Safe\x1b[31m.\x1b]0;x\x07\n"
    assert main(["app", "add", str(pack_app(change={"{about}/METADATA": said}))]) == 0
    out = capsys.readouterr().out
    assert "\x1b" not in out and "\x07" not in out


def test_an_app_that_came_with_python_is_left_to_that(
    home: DbSettings,
    pack_app: Pack,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for where in ("app_command", "app_file"):
        monkeypatch.setattr(f"redoubt.{where}.installed_with_python", lambda: {"boat": "1"})
    assert main(["app", "add", str(pack_app())]) == 1
    assert "installed in this Python already" in capsys.readouterr().err
    assert main(["app", "remove", "boat"]) == 1
    assert "uv pip uninstall" in capsys.readouterr().err


def test_a_folder_that_others_can_change_is_not_used(home: DbSettings) -> None:
    apps_dir().mkdir(parents=True)
    apps_dir().chmod(0o777)
    with pytest.raises(AppError, match="another account can change"):
        added_apps()


def test_removing_something_that_is_not_there(
    home: DbSettings, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["db", "setup"]) == 0
    for name in ("boat", "../apps", ""):
        assert main(["app", "remove", name, "--yes"]) == 1
        assert "there is no app called" in capsys.readouterr().err


HAS_BOATS, HAS_NONE, WENT_ON = (f"{n}1111111-1111-1111-1111-111111111111" for n in (2, 3, 4))


def test_notes_can_be_read_and_erased_with_no_app(
    home: DbSettings, pack_app: Pack, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["app", "add", str(pack_app()), "--yes"]) == 0
    use(home)
    note = "11111111-1111-1111-1111-111111111111"
    ask(
        home,
        "insert into memory_entry (id, membership_id, type, status, content)"
        " select %s, id, 'boats', 'live', 'likes oars' from membership returning 1",
        note,
    )
    ask(
        home,
        "insert into chat (id, membership_id, app)"
        " select %s, id, 'boat' from membership returning 1",
        note,
    )
    # Chats that began in another app. One looked in this one and one went on in it (ADR 0173), so
    # they hold some of its records.
    for id, looked, went_on in (
        (HAS_BOATS, "boat", "garden"),
        (WENT_ON, "", "boat"),
        (HAS_NONE, "", "garden"),
    ):
        ask(
            home,
            "insert into chat (id, membership_id, app)"
            " select %s, id, 'garden' from membership returning 1",
            id,
        )
        ask(
            home,
            "insert into chat_turn (chat_id, membership_id, at, asked, came)"
            " select id, membership_id, now(), 'How many?',"
            "  jsonb_build_object('app', %s::text, 'steps',"
            "   jsonb_build_array(jsonb_build_object('app', %s::text)))"
            " from chat where id = %s returning 1",
            went_on,
            looked,
            id,
        )
    capsys.readouterr()
    assert main(["app", "remove", "boat", "--yes"]) == 0
    # What was said about its data holds some of it.
    assert ask(home, "select id::text from chat") == [(HAS_NONE,)]
    said = capsys.readouterr().out
    assert "Members' notes stay (1)" in said and "deleted for good (3)" in said
    assert main(["memory", "list"]) == 0
    assert "likes oars" in capsys.readouterr().out
    assert main(["memory", "delete", note]) == 0
    assert ask(home, "select content from memory_entry") == [(None,)]
