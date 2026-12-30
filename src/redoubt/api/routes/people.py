"""Who is using this browser, and who is in the household."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from redoubt.api.bodies import ChooseMember, PersonBody, RoleBody
from redoubt.api.guard import csrf_token
from redoubt.api.replies import member_json
from redoubt.api.server import Here, Server
from redoubt.api.session import new_cookie
from redoubt.approvals import Connection, create_proposal
from redoubt.db.errors import database_errors_traced
from redoubt.members import Member, list_members
from redoubt.people import ADD_MEMBER, CHANGE_ROLE, asked_for, role_asked_for
from redoubt.trace import TraceWriter, trace_path

routes = APIRouter()


@routes.get("/api/session")
def get_session(here: Here, request: Request, response: Response) -> dict[str, Any]:
    cookie, session = here.session_of(request)
    with here.database() as conn:
        members = list_members(conn)
    chosen = None if session is None else session.member
    current = next((m for m in members if m.id == chosen), None)
    if cookie is None or session is None or (current is None and len(members) == 1):
        current = members[0] if len(members) == 1 else None  # only one person it could be
        cookie = new_cookie(here.cookie_key, None if current is None else current.id)
        here.set_cookie(response, cookie)
    return {
        "members": [member_json(m) for m in members],
        "member": None if current is None else member_json(current),
        "csrf": csrf_token(here.csrf_key, cookie),
    }


@routes.post("/api/session")
def choose_member(here: Here, body: ChooseMember, response: Response) -> dict[str, Any]:
    with here.database() as conn:
        member = next((m for m in list_members(conn) if m.id == body.member), None)
    if member is None:
        raise HTTPException(404, "no such member")
    here.log.switched(member)
    cookie = new_cookie(here.cookie_key, member.id)
    here.set_cookie(response, cookie)
    return {"member": member_json(member), "csrf": csrf_token(here.csrf_key, cookie)}


@routes.post("/api/people")
def add_person(here: Here, body: PersonBody, request: Request) -> dict[str, Any]:
    """Only asks. The person is added when an owner approves it, as with any other change."""
    with here.database() as conn:
        member = here.owner_of(conn, request, "add a person")
        wanted = asked_for(conn, body.name, body.role)
        # Two rows: the person, and their place in the household.
        return _of_people(here, conn, member, ADD_MEMBER.name, wanted, "added by hand", 2)


@routes.post("/api/people/role")
def change_role(here: Here, body: RoleBody, request: Request) -> dict[str, Any]:
    """Only asks, too. What each person may do is read from the database at every request, so
    the change counts for whoever they are as soon as it is approved."""
    with here.database() as conn:
        member = here.owner_of(conn, request, "change what a person may do")
        wanted = role_asked_for(conn, body.person, body.was, body.role)
        return _of_people(here, conn, member, CHANGE_ROLE.name, wanted, "changed by hand", 1)


def _of_people(
    here: Server,
    conn: Connection,
    member: Member,
    kind: str,
    wanted: BaseModel,
    reason: str,
    rows: int,
) -> dict[str, Any]:
    trace_id = uuid4()
    path = trace_path(here.services.trace_root, trace_id, datetime.now(UTC).date())
    with TraceWriter(path, trace_id) as trace, database_errors_traced(trace, f"propose {kind}"):
        proposal = create_proposal(
            conn,
            here.services.kinds,
            trace,
            kind=kind,
            payload=wanted.model_dump(mode="json"),
            reason=reason,
            proposed_by=member.id,
            source="web form: people",
            affected_rows=rows,
        )
    return {"proposal": str(proposal)}
