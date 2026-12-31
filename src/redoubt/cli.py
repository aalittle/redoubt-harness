"""The `redoubt` command line entry point."""

import argparse
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import psycopg

import redoubt
from redoubt.agents import AgentSpec, RegistryError
from redoubt.api.command import configure as configure_web
from redoubt.app_command import add_app_commands
from redoubt.apps import AppError, entry_points, load_part
from redoubt.ask import (
    Caller,
    ask_purpose,
    build_packs,
    choose_agent,
    identify,
    one_line,
    report,
    report_purpose,
    report_reading,
    run_question,
    run_reading,
    show_trace,
    trace_dir,
)
from redoubt.budget_command import add_budget_commands
from redoubt.db.audit import AuditError, audit_database
from redoubt.db.backup import BackupError, backup_dir, restore_backup, save_backup
from redoubt.db.bootstrap import BootstrapError, bootstrap
from redoubt.db.command import back_up_first, command_connection, require_sound_database
from redoubt.db.migrate import MigrationError, run_migrations
from redoubt.db.packs import discover_packs
from redoubt.db.settings import SettingsError, load_settings
from redoubt.evals import configure_evals
from redoubt.household import add_household_commands
from redoubt.injection import strip_controls
from redoubt.members import MemberError, find_member
from redoubt.memory_command import add_memory_commands
from redoubt.model_command import add_model_commands
from redoubt.purpose import unkept
from redoubt.reading import Reader, ReadingUnavailable
from redoubt.retention import configure as configure_traces
from redoubt.review import add_member_option, add_review_commands
from redoubt.sessions import Connection, SessionError, end_sessions
from redoubt.signing import load_or_create_key
from redoubt.tools import ToolError
from redoubt.trace import Notice, TraceError, TraceWriter, trace_path


class Commands(argparse.ArgumentParser):
    """A parser that can be asked which commands are under it."""

    below: Mapping[str, Any] = {}

    def add_subparsers(self, **options: Any) -> Any:
        added = super().add_subparsers(**options)
        self.below = added.choices
        return added


def build_parser(apps: bool = True) -> Commands:
    """`apps` is False for `redoubt app`, which has to work when an app does not."""
    parser = Commands(prog="redoubt", description="Local agent harness.")
    parser.add_argument("--version", action="version", version=f"redoubt {redoubt.__version__}")
    commands = parser.add_subparsers(dest="command", title="commands")

    db = commands.add_parser("db", help="set up the database")
    db_commands = db.add_subparsers(dest="db_command", required=True)
    db_commands.add_parser("bootstrap", help="create roles and the database (needs the superuser)")
    db_commands.add_parser(
        "migrate", help="apply new migrations and audit the result (runs as redoubt_owner)"
    )
    db_commands.add_parser("setup", help="bootstrap, then migrate: a fresh database in one command")
    db_commands.add_parser("backup", help="save a copy of the data, without members' notes")
    restore = db_commands.add_parser("restore", help="put a backup into an empty database")
    restore.add_argument("file", type=Path)

    ask = commands.add_parser("ask", help="ask a question; answers come from the database")
    ask.add_argument("question")
    ask.add_argument("--agent", help="which agent answers (default: the first pack's first)")
    ask.add_argument(
        "--set",
        dest="corrections",
        action="append",
        default=[],
        metavar="FIELD=VALUE",
        help="correct one field of the reading; repeat for more",
    )
    ask.add_argument(
        "--model-sql",
        action="store_true",
        help="let the model write the SQL instead of reading the question (unchecked)",
    )
    ask.add_argument(
        "--route",
        choices=("local", "api"),
        help="which model writes the SQL. `api` sends the question to a cloud model: only for"
        " made-up data, and only after `redoubt cloud on`",
    )
    add_member_option(ask)
    commands.add_parser(
        "purpose", help="try each question that the app says it answers, with no model"
    ).set_defaults(handler=run_purpose_command)
    session = commands.add_parser("session", help="end your session")
    session_commands = session.add_subparsers(dest="session_command", required=True)
    end = session_commands.add_parser(
        "end", help="end your open sessions, and revoke what agents may still do for you"
    )
    add_member_option(end)
    end.set_defaults(handler=run_session_end)
    trace = commands.add_parser("trace", help="show a run's trace as plain text")
    trace.add_argument("run_id")
    configure_traces(commands.add_parser("traces", help="see old traces, and how long they stay"))

    add_household_commands(commands)
    add_review_commands(commands)
    add_memory_commands(commands)
    add_budget_commands(commands)
    add_model_commands(commands)
    configure_web(commands.add_parser("web", help="open the web UI, on this machine only"))

    add_app_commands(commands, check=build_parser)
    configure_evals(commands.add_parser("evals", help="measure the agents on made-up data"))

    # The harness may not import a pack, so packs add commands through installed entry points.
    # An app has one command, named for the app, with its own commands under it.
    own = set(parser.below)
    for command in entry_points(group="redoubt.commands") if apps else ():
        if command.name in parser.below:
            whose = "Redoubt has" if command.name in own else "another app has"
            raise AppError(
                f"the app {command.module.partition('.')[0]} wants the command"
                f" `redoubt {command.name}`, which {whose} already"
            )
        load_part(command)(commands.add_parser(command.name, help="a command of an app"))
    return parser


def moved(parser: Commands, argv: Sequence[str]) -> str | None:
    """A command that is under an app's name, typed without that name."""
    if not argv or argv[0] in parser.below:
        return None
    under = [name for name, app in parser.below.items() if argv[0] in app.below]
    return f"use `redoubt {under[0]} {argv[0]}`" if len(under) == 1 else None


def run_db_command(command: str) -> int:
    try:
        settings = load_settings()
        packs = discover_packs()
        changes: list[str] = []
        if command in ("bootstrap", "setup"):
            changes += bootstrap(settings, packs, lambda: back_up_first("db setup", trace_dir()))
        if command in ("migrate", "setup"):
            changes += [f"applied {name}" for name in run_migrations(settings, packs)]
            audit_database(settings, packs)
    except (
        AuditError,
        BackupError,
        BootstrapError,
        MigrationError,
        SettingsError,
        psycopg.Error,
    ) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    for change in changes:
        print(change)
    print(f"{settings.database}: {len(changes)} change(s)")
    return 0


def run_backup_command() -> int:
    try:
        with command_connection("db backup", trace_dir(), saves=False) as conn:
            path = save_backup(conn, backup_dir(trace_dir()))
    except (BackupError, SettingsError, psycopg.Error) as error:
        print(f"error: {one_line(str(error))}", file=sys.stderr)
        return 1
    print(f"saved {path.resolve()}")
    print("It is not encrypted. Members' notes are not in it.")
    return 0


def run_restore_command(file: Path) -> int:
    try:
        settings = load_settings()
        rows = restore_backup(settings, file)
    except (BackupError, SettingsError, psycopg.Error) as error:
        print(f"error: {one_line(str(error))}", file=sys.stderr)
        return 1
    print(f"{settings.database}: {rows} rows restored")
    return 0


def run_ask_command(
    question: str,
    agent_name: str | None,
    pairs: list[str],
    model_sql: bool = False,
    member_name: str | None = None,
    use_api: bool = False,
) -> int:
    try:
        # First of all, so that a database that is down is said once, and at once.
        with command_connection("ask", trace_dir(), saves=False) as conn:
            require_sound_database("ask", trace_dir(), discover_packs())
            caller = identify(conn, find_member(conn, member_name), "cli")
            return _ask(conn, caller, question, agent_name, pairs, model_sql or use_api, use_api)
    except AuditError as error:
        print(f"error: {strip_controls(str(error))}", file=sys.stderr)
        return 1
    except (MemberError, RegistryError, SessionError, SettingsError, psycopg.Error) as error:
        print(f"error: {one_line(str(error))}", file=sys.stderr)
        return 1


def run_purpose_command(_: argparse.Namespace) -> int:
    """For whoever builds an app: does each example go where the app says?"""
    try:
        built = build_packs(discover_packs())[1]
        wrong = {pack.name: unkept(pack) for pack in built}
    except (ReadingUnavailable, RegistryError, SettingsError, ToolError, psycopg.Error) as error:
        print(f"error: {one_line(str(error))}", file=sys.stderr)
        return 1
    for name, faults in wrong.items():
        said = "each question goes where its purpose says"
        print("\n".join(one_line(f"{name}: {one}") for one in faults or [said]))
    return 1 if any(wrong.values()) else 0


def _ask(
    conn: Connection,
    caller: Caller,
    question: str,
    agent_name: str | None,
    pairs: list[str],
    model_sql: bool,
    use_api: bool,
) -> int:
    agent, pack = choose_agent(discover_packs(), agent_name)
    if agent.mode != "chat":
        print(f"error: {agent.name} works on batches and answers no questions", file=sys.stderr)
        return 1
    if not pairs and pack.purpose is not None:
        try:
            told = ask_purpose(question, pack.purpose, pack.name, trace_dir(), caller=caller)
        except OSError as error:
            return _no_trace(error)
        if told is not None:
            return report_purpose(told, pack.purpose, caller.role, sys.stdout)
    if model_sql and pairs:
        print("error: --set corrects the reading; --model-sql skips it. Use one.", file=sys.stderr)
        return 1
    if agent.reader is not None and not model_sql:
        return _read(caller, question, agent, agent.reader, pairs)
    if pairs:
        print(f"error: agent {agent.name} has no reader to correct", file=sys.stderr)
        return 1
    if model_sql:
        print("The model writes this SQL itself. Nothing checks it against your question.")

    try:
        master_key = load_or_create_key()
    except (OSError, ValueError) as error:
        print(f"error: cannot use the signing key: {error}", file=sys.stderr)
        return 1

    # Imported here: the model provider pulls in a lot, and `redoubt db` should stay quick.
    from redoubt.providers.choice import local_model
    from redoubt.providers.cohere_api import api_provider

    try:
        result, path = run_question(
            question,
            agent,
            pack,
            local_model(),
            trace_dir(),
            api=api_provider(load_settings().secrets) if use_api else None,
            use_api=use_api,
            conn=conn,
            caller=caller,
            master_key=master_key,
        )
    except OSError as error:  # the trace could not be created, so the run must not happen
        return _no_trace(error)
    code = report(result, path, sys.stdout, sys.stderr)
    if result.rules_only and agent.reader is not None:  # the last step down: no model at all
        print("Notice: No model can be used, so this answer is from fixed rules.\n")
        return _read(caller, question, agent, agent.reader, [])
    return code


def _no_trace(error: OSError) -> int:
    print(f"error: cannot write the trace under {trace_dir()}: {error.strerror}", file=sys.stderr)
    return 1


def _read(caller: Caller, question: str, agent: AgentSpec, reader: Reader, pairs: list[str]) -> int:
    try:
        outcome, path = run_reading(question, agent, reader, pairs, trace_dir(), caller=caller)
    except OSError as error:
        return _no_trace(error)
    return report_reading(outcome, path, reader.fields(), sys.stdout, sys.stderr)


def run_session_end(args: argparse.Namespace) -> int:
    root = trace_dir()
    try:
        with command_connection("session", root) as conn:
            member = find_member(conn, args.member)
            trace_id = uuid4()
            path = trace_path(root, trace_id, datetime.now(UTC).date())
            with TraceWriter(path, trace_id) as trace, conn.transaction():
                sessions, tokens = end_sessions(conn, member.id)
                text = f"ended {sessions} session(s) and revoked {tokens} token(s)"
                trace.emit(Notice, text=f"{member.id} {text}")
    except (MemberError, SettingsError, TraceError, psycopg.Error) as error:
        print(f"error: {one_line(str(error))}", file=sys.stderr)
        return 1
    print(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        return _main(argv)
    except AppError as error:
        print(f"error: {one_line(str(error))}", file=sys.stderr)
        return 1


def _main(argv: list[str] | None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    parser = build_parser(apps=argv[:1] != ["app"])
    if hint := moved(parser, argv):
        print(f"error: {hint}", file=sys.stderr)
        return 2
    args = parser.parse_args(argv)
    if args.command == "db":
        if args.db_command == "backup":
            return run_backup_command()
        if args.db_command == "restore":
            return run_restore_command(args.file)
        return run_db_command(args.db_command)
    if args.command == "ask":
        return run_ask_command(
            args.question,
            args.agent,
            args.corrections,
            args.model_sql or args.route is not None,
            args.member,
            args.route == "api",
        )
    if args.command == "trace":
        return show_trace(trace_dir(), args.run_id, sys.stdout, sys.stderr)
    handler: Callable[[argparse.Namespace], int] | None = getattr(args, "handler", None)
    if handler is not None:
        return handler(args)
    parser.print_help()
    return 0
