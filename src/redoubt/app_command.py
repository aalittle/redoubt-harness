"""`redoubt app`: add an app from a file, see which are here, and remove one with its data.

See docs/adr/0146-add-and-remove-an-app.md.
"""

import argparse
import shutil
import sys
import tempfile
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from uuid import uuid4

import psycopg

from redoubt.agents import Registry, RegistryError
from redoubt.app_file import (
    AppFile,
    installed_with_python,
    read_app,
    refuse_a_clash,
    unpack,
)
from redoubt.apps import PACK_NAME, AppError, added_apps, apps_dir
from redoubt.ask import one_line, trace_dir
from redoubt.db.apps import (
    Holds,
    RemovalError,
    recorded_apps,
    take_out,
    unsettled,
    what_it_holds,
)
from redoubt.db.audit import AuditError, audit_database
from redoubt.db.backup import BackupError
from redoubt.db.bootstrap import OWNER_ROLE, BootstrapError, bootstrap, role_specs
from redoubt.db.command import back_up_first
from redoubt.db.migrate import MigrationError, run_migrations
from redoubt.db.packs import PackDb, discover_packs
from redoubt.db.settings import SUPERUSER, DbSettings, SettingsError, load_settings
from redoubt.memory import KIND as MEMORY_KIND
from redoubt.review import Commands
from redoubt.trace import ErrorEvent, Notice, TraceError, TraceWriter, trace_path

type Handler = Callable[[argparse.Namespace], int]

RIGHTS = """\
An app has full access. It runs as you, so it can read, change and send your files, and everything
that Redoubt keeps. Redoubt can't check what it does. Add it only if you trust whoever made it."""
# What the harness itself can propose. Everything else that waits is an app's.
HARNESS_KINDS = (*Registry().proposal_kinds, MEMORY_KIND)


def add_app_commands(commands: Commands, check: Callable[[], object]) -> None:
    """`check` builds every command of every app, and raises AppError if two want the same one."""
    app = commands.add_parser("app", help="add an app, see which are here, or remove one")
    actions = app.add_subparsers(dest="action", required=True)
    add = actions.add_parser("add", help="add an app from its file, or put a newer one in place")
    add.add_argument("file", type=Path, help="one file that ends in .whl")
    add.set_defaults(handler=_said(partial(run_add, check)))
    remove = actions.add_parser("remove", help="remove an app and delete its data")
    remove.add_argument("name", help="as `redoubt app list` shows it")
    remove.set_defaults(handler=_said(run_remove))
    for one in (add, remove):
        one.add_argument("--yes", action="store_true", help="don't ask first")
    list_ = actions.add_parser("list", help="which apps are here")
    list_.set_defaults(handler=_said(run_list))


def _said(run: Handler) -> Handler:
    """Every way this can fail, in one place."""
    return lambda args: _told(run, args)


def _told(run: Handler, args: argparse.Namespace) -> int:
    try:
        return run(args)
    except TraceError as error:
        print(f"error: could not write the trace: {error.strerror}", file=sys.stderr)
    except (
        AppError,
        BackupError,
        BootstrapError,
        MigrationError,
        RegistryError,
        RemovalError,
        SettingsError,
        psycopg.Error,
        OSError,
    ) as error:
        print(f"error: {one_line(str(error))}", file=sys.stderr)
    except AuditError as error:
        print("\n".join(["error:", *map(one_line, str(error).splitlines())]), file=sys.stderr)
    return 1


@contextmanager
def _traced() -> Generator[TraceWriter]:
    """Opened first: if it can't be traced, it doesn't happen."""
    trace_id = uuid4()
    path = trace_path(trace_dir(), trace_id, datetime.now(UTC).date())
    with TraceWriter(path, trace_id) as trace:
        try:
            yield trace
        except Exception as error:
            # The kind of error only: its words can hold what is in the database.
            what = type(error).__name__
            trace.emit(ErrorEvent, where="redoubt app", message=what, recoverable=True)
            raise


def _agreed(args: argparse.Namespace) -> bool:
    if args.yes:
        return True
    print("Go on? Type yes: ", end="", flush=True)
    answer = sys.stdin.readline().strip().lower()
    if answer == "yes":
        return True
    print("Nothing was changed.")
    return False


class TablesAhead(AppError):
    """Some of a new version's migrations are in, so its files have to stay."""


# --- add ---


def run_add(check: Callable[[], object], args: argparse.Namespace) -> int:
    settings = load_settings()
    with settings.connect(SUPERUSER, database="postgres"):
        pass  # say so now if the database is off, and not after the question
    where = apps_dir()
    where.mkdir(mode=0o700, parents=True, exist_ok=True)
    added = added_apps()
    with tempfile.TemporaryDirectory(dir=where, prefix=".") as made:
        fresh, old = Path(made) / "new", Path(made) / "old"
        fresh.mkdir(mode=0o700)
        app = unpack(args.file, fresh)
        refuse_a_clash(app)
        before = _version(added[app.name]) if app.name in added else None
        _describe(app, before)
        if not _agreed(args):
            return 0
        with _traced() as trace:
            trace.emit(Notice, text=f"adding the app {app.name} {app.version}, sha256 {app.sha256}")
            home = where / app.name
            if home.exists():
                home.rename(old)
            fresh.rename(home)
            try:
                _set_up(settings, app, check)
            except TablesAhead:
                raise
            except BaseException:  # also Ctrl-C: the files and the tables have to agree
                home.rename(fresh)
                if old.exists():
                    old.rename(home)
                raise
            trace.emit(Notice, text=f"added the app {app.name}")
    print(f"{app.name} is ready.")
    if app.command is not None:
        print(f"Its commands: redoubt {app.command} --help")
    print("If `redoubt web` is running, stop it and start it again.")
    return 0


def _describe(app: AppFile, before: str | None) -> None:
    print(f"{app.name} {one_line(app.version)}: {one_line(app.summary)}")
    if before is not None:
        print(f"It takes the place of version {one_line(before)}, and keeps its data.")
    print(f"\n{RIGHTS}\n")


def _set_up(settings: DbSettings, app: AppFile, check: Callable[[], object]) -> None:
    """Load the app and give it its place in the database, or leave the database as it was."""
    try:
        packs = _loaded(check)
    except (AppError, BootstrapError, RegistryError):
        raise
    except Exception as error:  # whatever the app's own code does wrong
        raise AppError(
            f"{app.name} could not be started: {type(error).__name__}: {error}"
        ) from error
    pack = next((one for one in packs if one.name == app.name), None)
    if pack is None:
        raise AppError(f"the app says that it is {app.name}, and its tables say another name")
    _refuse_beside_a_gone_app(settings, packs)
    if (why := unsettled(settings, pack)) is not None:
        raise AppError(why)
    before = _applied(settings, pack.name)
    try:
        bootstrap(settings, packs, lambda: back_up_first("app add", trace_dir()))
        run_migrations(settings, packs)
        audit_database(settings, packs)
    except BaseException as error:
        after = _applied(settings, pack.name)
        if before is None:
            # It had nothing here, so nothing of anybody's is lost.
            if after is not None:
                take_out(settings, pack, HARNESS_KINDS)
        elif after != before:
            raise TablesAhead(
                f"the new version of {app.name} is in place, but not all of its tables are up to"
                f" date. Its data is as it was. What went wrong: {error}"
            ) from error
        raise


def _refuse_beside_a_gone_app(settings: DbSettings, packs: Sequence[PackDb]) -> None:
    """The audit would refuse at the end anyway, and the two could want the same schema."""
    try:
        with settings.connect(OWNER_ROLE) as conn:
            recorded = recorded_apps(conn)
    except psycopg.OperationalError:  # a new server: there is no such login or database yet
        return
    gone = sorted({one.name for one in recorded} - {one.name for one in packs})
    if gone:
        raise AppError(
            f"{gone[0]} has data here, and is not installed. Put it back with its own file, or"
            f" delete its data with `redoubt app remove {gone[0]}`. Then add this one"
        )


def _loaded(check: Callable[[], object]) -> list[PackDb]:
    """Every installed app, if they can all be used together."""
    packs = discover_packs()
    registry, screens = Registry(), list[str]()
    for pack in packs:
        if pack.build is not None:
            spec = pack.build()
            registry.add_pack(spec)
            if spec.surface is not None:
                screens.append(pack.name)
    if len(screens) > 1:
        raise AppError(
            f"{' and '.join(screens)} both have screens, and Redoubt shows one app. Remove one"
            " first with `redoubt app remove NAME`, which also deletes its data"
        )
    role_specs(packs)
    check()
    return packs


def _applied(settings: DbSettings, name: str) -> int | None:
    """How many of the app's migrations this database has. None: the app has no place in it."""
    with settings.connect(SUPERUSER, database="postgres") as conn:
        if not conn.execute(
            "select 1 from pg_database where datname = %s", (settings.database,)
        ).fetchone():
            return None
    with settings.connect(SUPERUSER) as conn:
        if conn.execute("select to_regnamespace(%s)", (f"pack_{name}",)).fetchone() == (None,):
            return None
        if conn.execute("select to_regclass('public.schema_migrations')").fetchone() == (None,):
            return 0
        row = conn.execute(
            "select count(*) from public.schema_migrations where migration_set = %s", (name,)
        ).fetchone()
        return 0 if row is None else row[0]


def _version(folder: Path) -> str:
    try:
        return read_app(folder).version
    except AppError:  # damaged, and still one to replace or remove
        return "?"


# --- list ---


def run_list(_: argparse.Namespace) -> int:
    with_python, added = installed_with_python(), added_apps()
    for name, version in sorted(with_python.items()):
        print(f"{one_line(name)} {one_line(version)}  installed with Python's own tools")
    for name, folder in added.items():
        if name not in with_python:
            print(f"{name} {one_line(_version(folder))}")
    here = {*with_python, *added}
    try:
        with load_settings().connect(OWNER_ROLE) as conn:
            recorded = {one.name for one in recorded_apps(conn)}
    except (SettingsError, psycopg.Error):
        print("The database can't be read, so an app that left data there is not shown.")
        recorded = set[str]()
    for name in sorted(recorded - here):
        print(f"{name}  not installed, and its data is still here")
    if not here | recorded:
        print("No app is installed. Add one with: redoubt app add FILE")
    return 0


# --- remove ---


def run_remove(args: argparse.Namespace) -> int:
    name: str = args.name
    settings = load_settings()
    if name in installed_with_python():
        raise AppError(
            f"{name} was installed with Python's own tools. Remove it with those first, such as"
            " `uv pip uninstall`. Then this command deletes its data"
        )
    folder = added_apps().get(name) if PACK_NAME.fullmatch(name) else None
    with settings.connect(OWNER_ROLE) as conn:
        pack = next((one for one in recorded_apps(conn) if one.name == name), None)
        unwritten = conn.execute("select 1 from pg_namespace where nspname = %s", (f"pack_{name}",))
        if pack is None and unwritten.fetchone() is not None:
            # From before Redoubt wrote its apps down, or an `add` that was cut off.
            raise AppError(
                f"{name} has a place here that isn't written down. Run `redoubt db setup`"
            )
    if folder is None and pack is None:
        raise AppError(f"there is no app called {name}. See `redoubt app list`")
    if pack is None:
        print(f"This removes {name}. It has no data here.")
    else:
        _warn(name, what_it_holds(settings, pack, HARNESS_KINDS))
    if not _agreed(args):
        return 0

    with _traced() as trace:
        trace.emit(Notice, text=f"removing the app {name}")
        if pack is not None:
            for role in take_out(
                settings, pack, HARNESS_KINDS, lambda: back_up_first("app remove", trace_dir())
            ):
                print(f"The login {role} stays, because another database on this server uses it.")
        if folder is not None:
            shutil.rmtree(folder)
        trace.emit(Notice, text=f"removed the app {name}")
    print(f"{name} is removed.")
    if pack is not None:
        _check_again(settings)
    return 0


def _warn(name: str, holds: Holds) -> None:
    print(f"This removes {name}, and deletes everything it saved: {holds.rows} rows in")
    print(f"{holds.tables} tables, and the record of who changed them.")
    if holds.waiting:
        print(f"{holds.waiting} proposed changes that nobody has decided on are deleted too.")
    print("A backup of all of Redoubt's data is saved first, and is not encrypted.")
    if holds.chats:
        print(
            f"Members' chats about it are deleted for good ({holds.chats}). The backup doesn't have"
        )
        print("them, so they can't be brought back.")
    if holds.notes:
        print(f"Members' notes stay ({holds.notes}). Each member can see and erase their own with")
        print("`redoubt memory`. The backup doesn't have them.")


def _check_again(settings: DbSettings) -> None:
    left: Sequence[PackDb] = discover_packs()
    audit_database(settings, left)
