"""The household itself: made once in a database, with its first owner.

Every app needs one, so the harness makes it. An app whose first step brings in data can make it in
the same transaction, with `lock_household` and `create_household`. A person can make it first, with
`redoubt household create`. See docs/adr/0097-the-harness-makes-the-household.md.
"""

import argparse
import shlex
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, get_args
from uuid import UUID, uuid4

import psycopg
from psycopg.pq import TransactionStatus

from redoubt.agents import Registry
from redoubt.approvals import Connection, ProposalError, create_proposal
from redoubt.ask import one_line, trace_dir
from redoubt.db.command import command_connection
from redoubt.db.errors import database_errors_traced
from redoubt.db.settings import SettingsError
from redoubt.members import Member, MemberError, find_member
from redoubt.people import ADD_MEMBER, MAX_NAME, asked_for, plain_name
from redoubt.review import Commands, add_member_option
from redoubt.surface import SurfaceError
from redoubt.tools import Role
from redoubt.trace import Blocked, Notice, TraceError, TraceWriter, trace_path

NO_TRACE = "could not write the trace, so nothing was saved"

type Origin = Literal["real", "synthetic"]


class HouseholdError(Exception):
    """The household can't be made. The message is safe to show, and nothing was written."""


def lock_household(conn: Connection) -> Origin | None:
    """What kind of data the household holds, or None if there is none yet. Until this transaction
    ends nobody else can make one, so two first steps at once can't both find none."""
    if conn.info.transaction_status != TransactionStatus.INTRANS:
        raise RuntimeError("lock_household needs an open transaction")
    conn.execute("lock table household in exclusive mode")
    row = conn.execute("select data_origin from household").fetchone()
    return None if row is None else row[0]


def create_household(conn: Connection, name: str, owner: str, origin: Origin) -> UUID:
    """Make the household and its first owner, and return the owner's membership. The caller's
    transaction decides whether it stays.

    `origin` can't be changed from real to synthetic later: the database refuses it."""
    try:
        name, owner = plain_name(name), plain_name(owner)
    except ValueError:
        raise HouseholdError(f"a name is 1 to {MAX_NAME} visible characters on one line") from None
    if lock_household(conn) is not None:
        raise HouseholdError("this database already has a household, and it holds only one")
    row = conn.execute(
        "with home as (insert into household (name, data_origin) values (%s, %s) returning id),"
        " person as (insert into app_user (display_name) values (%s) returning id)"
        " insert into membership (household_id, user_id, role)"
        " select home.id, person.id, 'owner' from home, person returning id",
        (name, origin, owner),
    ).fetchone()
    assert row is not None  # it inserts one row, or raises
    return row[0]


def household_id(conn: Connection) -> UUID:
    """The one household, for an app's own rows to point at."""
    row = conn.execute("select id from household").fetchone()
    if row is None:
        raise HouseholdError("there is no household yet")
    return row[0]


def first_owner(conn: Connection) -> UUID | None:
    """An owner to act for when nobody says who they are, always the same one."""
    row = conn.execute(
        "select id from membership where role = 'owner' order by id limit 1"
    ).fetchone()
    return None if row is None else row[0]


def add_household_commands(commands: Commands) -> None:
    household = commands.add_parser("household", help="make the household, and add people to it")
    actions = household.add_subparsers(dest="action", required=True)
    create = actions.add_parser("create", help="make the household, with you as its first owner")
    create.add_argument("name", help="what to call the household")
    create.add_argument("--owner", required=True, metavar="PERSON", help="your name")
    create.add_argument(
        "--made-up",
        action="store_true",
        help="for data that is not real. Only then can the cloud model be turned on. Never put"
        " real data in it",
    )
    create.set_defaults(handler=run_create)
    add = actions.add_parser("add", help="propose a person; approve it to add them")
    add.add_argument("person", help="their name. It is not a login")
    add.add_argument("--role", choices=get_args(Role), default="viewer")
    add_member_option(add)
    add.set_defaults(handler=run_add)


def _new_trace(root: Path) -> TraceWriter:
    trace_id = uuid4()
    return TraceWriter(trace_path(root, trace_id, datetime.now(UTC).date()), trace_id)


def run_create(args: argparse.Namespace) -> int:
    root = trace_dir()
    origin: Origin = "synthetic" if args.made_up else "real"
    try:
        # The trace is written before the transaction ends: with no trace, nothing is made.
        with (
            command_connection("household", root) as conn,
            _new_trace(root) as trace,
            database_errors_traced(trace, "make the household"),
        ):
            try:
                with conn.transaction():
                    owner = create_household(conn, args.name, args.owner, origin)
                    # Ids only. Names are in the database.
                    text = f"household created for {origin} data, first owner {owner}"
                    trace.emit(Notice, text=text)
            except HouseholdError as error:
                trace.emit(Blocked, what="household", detail=str(error))
                raise
    except TraceError as error:
        print(f"error: {NO_TRACE}: {error.strerror}", file=sys.stderr)
        return 1
    except (HouseholdError, SettingsError, psycopg.Error) as error:
        print(f"error: {one_line(str(error))}", file=sys.stderr)
        return 1
    print("The household is ready, and you are its owner.")
    if args.made_up:
        print("It is for made-up data. Never put real data in it.")
    else:
        print("It is for real data, and can't be changed to made-up data later.")
    return 0


def _propose(conn: Connection, root: Path, member: Member, name: str, role: Role) -> UUID:
    with _new_trace(root) as trace, database_errors_traced(trace, "propose a person"):
        if member.role != "owner":
            why = "only an owner may add a person"
            trace.emit(Blocked, what="role", detail=why, by=member.id)
            raise MemberError(why)
        try:
            wanted = asked_for(conn, name, role)
        except SurfaceError:  # its message can hold a name
            why = "the name can't be used, or is already taken"
            trace.emit(Blocked, what="household", detail=why, by=member.id)
            raise
        return create_proposal(
            conn,
            Registry().proposal_kinds,  # the harness's own, whatever apps are installed
            trace,
            kind=ADD_MEMBER.name,
            payload=wanted.model_dump(mode="json"),
            reason="added by hand",
            proposed_by=member.id,
            source="command: household add",
            affected_rows=2,  # the person, and their place in the household
        )


def run_add(args: argparse.Namespace) -> int:
    root = trace_dir()
    try:
        with command_connection("household", root) as conn:
            member = find_member(conn, args.member)
            proposal = _propose(conn, root, member, args.person, args.role)
    except TraceError as error:
        print(f"error: {NO_TRACE}: {error.strerror}", file=sys.stderr)
        return 1
    except (MemberError, ProposalError, SettingsError, SurfaceError, psycopg.Error) as error:
        print(f"error: {one_line(str(error))}", file=sys.stderr)
        return 1
    who = "" if args.member is None else f" --as {shlex.quote(args.member)}"
    print(f"Proposed. To add them: redoubt approve {proposal}{who}")
    return 0
