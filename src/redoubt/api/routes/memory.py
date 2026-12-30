"""A member's notes: always their own, whatever the address says."""

from dataclasses import asdict
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from redoubt.api.bodies import Body, NoteBody
from redoubt.api.replies import entry_json, outcome_reply
from redoubt.api.server import Here, Server
from redoubt.approvals import Connection
from redoubt.injection import strip_controls_value
from redoubt.memory import MemberMemory, MemoryUnavailable

routes = APIRouter()


def memory_of(here: Server, conn: Connection, request: Request) -> MemberMemory:
    return MemberMemory(conn, here.member_of(conn, request).id, here.services.trace_root)


@routes.get("/api/memory")
def memory(here: Here, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        entries = memory_of(here, conn, request).list()
    return strip_controls_value(
        {
            "entries": [entry_json(e) for e in entries],
            "types": [asdict(t) for t in here.services.memory.types],
        }
    )


@routes.post("/api/memory")
def add_memory(here: Here, body: NoteBody, request: Request) -> JSONResponse:
    agent = here.services.memory.agent_for(body.type, private=body.private)
    with here.database() as conn:
        own = memory_of(here, conn, request)
        return outcome_reply(own.add(here.services.kinds, body.type, body.text, agent))


@routes.post("/api/memory/{entry}/{action}")
def change_memory(
    here: Here,
    entry: UUID,
    action: Literal["delete", "share", "unshare"],
    body: Body,
    request: Request,
) -> dict[str, Any]:
    with here.database() as conn:
        own = memory_of(here, conn, request)
        if action == "delete":
            own.delete(entry)
        elif action == "share":
            own.share(entry, here.services.memory.types)
        else:
            name = next((e.type for e in own.list() if e.id == entry), None)
            if name is None:
                raise MemoryUnavailable("there is no such memory, or that is done already")
            own.unshare(entry, here.services.memory.agent_for(name, private=True) or "")
    return {"status": "done"}
