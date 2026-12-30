"""Changes that wait for a person, and what changed since they last looked."""

from dataclasses import asdict
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from redoubt.api.bodies import Decision
from redoubt.api.promises import report, start_of_today
from redoubt.api.replies import outcome_reply, proposal_json
from redoubt.api.server import Here
from redoubt.approvals import approve, decided_by, list_pending, reject
from redoubt.history import last_settled
from redoubt.injection import strip_controls, strip_controls_value
from redoubt.visits import look

routes = APIRouter()


@routes.get("/api/proposals")
def proposals(here: Here, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        member = here.member_of(conn, request)
        pending = list_pending(conn, here.services.kinds, member.id)
    return {"proposals": [proposal_json(p) for p in pending]}


@routes.get("/api/proposals/{proposal_id}")
def who_decided(here: Here, proposal_id: UUID, request: Request) -> dict[str, Any]:
    """For a page that finds something newer than it had, to say whose it is."""
    with here.database() as conn:
        member = here.member_of(conn, request)
        found = decided_by(conn, here.services.kinds, proposal_id, member.id)
    if found is None:
        raise HTTPException(404, "no such change")
    return {"by": found.name, "at": found.at.isoformat(), "mine": found.themselves}


@routes.post("/api/proposals/{proposal_id}/{action}")
def decide(
    here: Here,
    proposal_id: UUID,
    action: Literal["approve", "reject"],
    body: Decision,
    request: Request,
) -> JSONResponse:
    run = approve if action == "approve" else reject
    with here.database() as conn:
        member = here.member_of(conn, request)
        root = here.services.trace_root
        return outcome_reply(
            run(conn, here.services.kinds, proposal_id, member.id, root, body.note)
        )


@routes.post("/api/visit")
def visit(here: Here, request: Request) -> dict[str, Any]:
    """What changed since this member last looked. It also notes that they are looking now, so
    it is a post: opening an address must change nothing."""
    with here.database() as conn:
        member = here.member_of(conn, request)
        this = look(conn, member.id)
        if this.since is None or here.surface.news is None:
            return {"since": None, "items": []}
        items = here.surface.news.since(conn, member.id, this.since, this.started)
    found = {"since": this.since.isoformat(), "items": [asdict(item) for item in items]}
    return strip_controls_value(found)


@routes.get("/api/needs")
def needs(here: Here, request: Request) -> dict[str, Any]:
    """How much waits for a person: one number for every place that shows it. None when a part
    of it can't be told, because a part would look like all of it."""
    with here.database() as conn:
        member = here.member_of(conn, request)
        waiting = len(list_pending(conn, here.services.kinds, member.id))
        last = last_settled(conn, here.surface.settles)
    asked = here.surface.needs
    if asked is not None and here.services.pack is not None:  # built again, as for a screen
        now = here.services.pack().surface
        asked = None if now is None else now.needs
    found = () if asked is None else asked.now()
    if found is None:
        return {"count": None, "said": [], "last": None}
    changes = "1 change waits" if waiting == 1 else f"{waiting} changes wait"
    count = sum(one.count for one in found) + waiting
    settled = None  # who settled the last of it, also after a reload
    if count == 0 and last is not None:
        settled = {"at": last[0].isoformat(), "by": strip_controls(last[1])}
    return {
        "last": settled,
        "count": count,
        "said": [
            *(strip_controls(one.said) for one in found),
            *([f"{changes} for approval."] if waiting else []),
        ],
    }


@routes.get("/api/promises")
def promises(here: Here, request: Request) -> dict[str, Any]:
    since = start_of_today()
    with here.database() as conn:
        member = here.member_of(conn, request)
        facts = report(conn, here.services.kinds, here.services.trace_root, member, since)
    facts["blocks"]["more"] |= here.log.lost_since(since)
    return facts
