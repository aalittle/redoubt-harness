"""Adding a person to the household, and changing what one of them may do. Both are the harness's
own: the same for every pack, and no tool of any agent can ask for one. Like every other change,
each is a proposal that an owner approves.

A person is not a login (ADR 0004). Whoever is at this computer can pick any name on the page."""

import unicodedata
from collections.abc import Sequence
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, ValidationError

from redoubt.approvals import ApplyContext, ApplyError, Change, Connection, NotNow, ProposalKind
from redoubt.injection import strip_controls
from redoubt.members import Member, list_members
from redoubt.surface import SurfaceError
from redoubt.tools import Role

MAX_NAME = 60
MAY: dict[Role, str] = {
    "viewer": "look and ask, and keep notes of their own",
    "owner": "do everything you can, also approve changes and add people",
}


def plain_name(name: str) -> str:
    """One visible line. A hidden character would make a second name that looks like the first."""
    name = unicodedata.normalize("NFC", name).strip()
    if name != strip_controls(name) or "\n" in name or not 1 <= len(name) <= MAX_NAME:
        raise ValueError(f"a name is 1 to {MAX_NAME} visible characters on one line")
    return name


class AddMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, AfterValidator(plain_name)]
    role: Role


def asked_for(conn: Connection, name: str, role: Role) -> AddMember:
    """What the page's form says, or a sentence about what is wrong with it."""
    try:
        wanted = AddMember(name=name, role=role)
        check_new(conn, wanted.name)
    except ValidationError:
        raise SurfaceError(f"a name is 1 to {MAX_NAME} visible characters on one line") from None
    except ApplyError as error:
        raise SurfaceError(str(error)) from None
    return wanted


def check_new(conn: Connection, name: str) -> None:
    """Names are how people tell each other apart in the list, so two can't differ only in case."""
    if plain_name(name).casefold() in {member.name.casefold() for member in list_members(conn)}:
        raise ApplyError(f"there is already a person named {plain_name(name)!r}")


def _apply(conn: Connection, context: ApplyContext, payload: AddMember) -> Sequence[Change]:
    # Lock first, so two approvals at once can't both add the same name.
    conn.execute("lock table membership in share row exclusive mode")
    check_new(conn, payload.name)
    # The household of whoever approves, and never one that the payload names. They were an owner
    # before the lock, and may have stopped being one while this waited for it.
    row = conn.execute(
        "with person as (insert into app_user (display_name) values (%s) returning id)"
        " insert into membership (household_id, user_id, role)"
        " select m.household_id, person.id, %s from person, membership m"
        " where m.id = %s and m.role = 'owner' returning id, user_id",
        (payload.name, payload.role, context.decided_by),
    ).fetchone()
    if row is None:
        raise NotNow("only an owner may add a person")
    return [
        Change("app_user", str(row[1]), None, {"display_name": payload.name}),
        Change("membership", str(row[0]), None, {"role": payload.role}),
    ]


def _describe(_: Connection, payload: AddMember) -> list[tuple[str, str]]:
    return [("They can", MAY[payload.role]), ("Not a login", "anyone at this computer can pick it")]


class ChangeRole(BaseModel):
    """`was` is what the person who asks saw, so a change made since is never undone unseen."""

    model_config = ConfigDict(extra="forbid")
    person: UUID  # their membership
    was: Role
    role: Role


def check_role(conn: Connection, wanted: ChangeRole) -> Member:
    """The person, if this change can be made to them as things are now."""
    members = list_members(conn)
    person = next((member for member in members if member.id == wanted.person), None)
    if person is None:
        raise ApplyError("that person is not in the household")
    if wanted.role == wanted.was:
        raise ApplyError(f"{person.name} may do that already")
    if person.role != wanted.was:
        raise ApplyError(f"what {person.name} may do was changed since. Look at it again")
    if person.role == "owner" and not any(
        member.role == "owner" and member.id != person.id for member in members
    ):
        raise ApplyError(
            f"{person.name} is the only owner, and nobody else could approve a change."
            " Make someone else an owner first"
        )
    return person


def role_asked_for(conn: Connection, person: UUID, was: Role, role: Role) -> ChangeRole:
    wanted = ChangeRole(person=person, was=was, role=role)
    try:
        check_role(conn, wanted)
    except ApplyError as error:
        raise SurfaceError(str(error)) from None
    return wanted


def _apply_role(conn: Connection, context: ApplyContext, payload: ChangeRole) -> Sequence[Change]:
    # Lock first, so two owners who each make the other a viewer can't leave nobody to approve.
    conn.execute("lock table membership in share row exclusive mode")
    check_role(conn, payload)
    # Again an owner of now, and their household.
    changed = conn.execute(
        "update membership m set role = %s from membership owner"
        " where m.id = %s and owner.id = %s and owner.role = 'owner'"
        " and m.household_id = owner.household_id",
        (payload.role, payload.person, context.decided_by),
    ).rowcount
    if changed != 1:
        raise NotNow("only an owner may change what a person may do")
    return [
        Change("membership", str(payload.person), {"role": payload.was}, {"role": payload.role})
    ]


def _describe_role(conn: Connection, payload: ChangeRole) -> list[tuple[str, str]]:
    names = [member.name for member in list_members(conn) if member.id == payload.person]
    return [
        ("Who", names[0] if names else "nobody in this household"),
        ("They can now", MAY[payload.was]),
        ("They could then", MAY[payload.role]),
    ]


ADD_MEMBER = ProposalKind("add_member", AddMember, "household", _apply, _describe)
CHANGE_ROLE = ProposalKind("change_role", ChangeRole, "household", _apply_role, _describe_role)
# What the harness itself can propose. No pack can redefine one, and no agent gets one.
KINDS = (ADD_MEMBER, CHANGE_ROLE)
