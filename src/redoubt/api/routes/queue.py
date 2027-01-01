"""The app's review queue."""

from dataclasses import asdict
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from redoubt.api.bodies import (
    Body,
    DecideForNextTime,
    DecideQueue,
    GuessQueue,
    RejectQueue,
    SignQueue,
    TakeBack,
)
from redoubt.api.replies import last_json, outcome_reply
from redoubt.api.server import Here, Server
from redoubt.approvals import saved_changes
from redoubt.injection import strip_controls, strip_controls_value
from redoubt.sessions import SessionError

routes = APIRouter()


def queue_of(here: Server) -> Any:
    if here.surface.queue is None:
        raise HTTPException(404, "the installed packs have no review queue")
    return here.surface.queue


@routes.get("/api/queue")
def queue(here: Here, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        here.member_of(conn, request)
        view = queue_of(here).view(conn)
    # `id`, `current` and `suggested` come back in a decision, so they are sent as stored.
    items = [
        {
            **asdict(i),
            "group": strip_controls(i.group),
            "label": strip_controls(i.label),
            "detail": strip_controls(i.detail),
        }
        for i in view.items
    ]
    # The names as the items have them, so that the page can match the two.
    first = [
        {
            "group": strip_controls(g.group),
            "note": strip_controls(g.note),
            "about": strip_controls(g.about),
            "held": strip_controls(g.held),
            "counts": g.counts,
        }
        for g in view.first
    ]
    return {
        "items": items,
        "choices": list(view.choices),
        "first": first,
        "sections": [asdict(section) for section in view.sections],
        "aside": None if view.aside is None else asdict(view.aside),
        "undo": view.undo,
        "mendable": view.mendable,
    }


@routes.post("/api/queue/refresh")
def refresh_queue(here: Here, body: Body, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        member = here.owner_of(conn, request, "look for suggestions")
        return {"message": queue_of(here).refresh(conn, member, here.services.trace_root)}


@routes.post("/api/queue/guess")
def guess_queue(here: Here, body: GuessQueue, request: Request) -> dict[str, Any]:
    """One short round of asking the local model. The page asks for the next one."""
    with here.database() as conn:
        member = here.owner_of(conn, request, "ask the model for suggestions")
        local = here.local_now()
        if local is None or here.services.pack is None:
            raise HTTPException(409, "there is no local model to ask")
        root, key, pack = here.services.trace_root, here.services.master_key, here.services.pack()
        try:
            found = queue_of(here).guess(conn, member, root, pack, local, key, body.asked)
        except SessionError as error:
            raise HTTPException(503, str(error)) from None
    failed = None if found.failed is None else strip_controls(found.failed)
    # `asked` comes back in the next round, so it is sent as it is.
    return {**asdict(found), "failed": failed}


@routes.post("/api/queue/decide")
def decide_queue(here: Here, body: DecideQueue, request: Request) -> JSONResponse:
    choices = [item.value() for item in body.items]
    with here.database() as conn:
        member = here.member_of(conn, request)
        return outcome_reply(queue_of(here).decide(conn, member, here.services.trace_root, choices))


@routes.post("/api/queue/correct")
def correct_queue(here: Here, body: DecideQueue, request: Request) -> JSONResponse:
    choices = [item.value() for item in body.items]
    with here.database() as conn:
        member = here.member_of(conn, request)
        outcome, proposal = queue_of(here).correct(conn, member, here.services.trace_root, choices)
    return outcome_reply(outcome, proposal=None if proposal is None else str(proposal))


@routes.post("/api/queue/next")
def next_time(here: Here, body: DecideQueue, request: Request) -> dict[str, Any]:
    """A post only because the rows would not fit in an address. It changes nothing."""
    choices = [item.value() for item in body.items]
    with here.database() as conn:
        here.member_of(conn, request)
        found = queue_of(here).next_time(conn, choices)
    if found is None:
        return {"next": None}
    # `values` comes back in the decision, so it is sent as it is.
    shown = strip_controls_value({"label": found.label, "lines": list(found.lines)})
    return {"next": {**shown, "values": dict(found.values)}}


@routes.post("/api/queue/decide-next")
def decide_next(here: Here, body: DecideForNextTime, request: Request) -> JSONResponse:
    choices = [item.value() for item in body.items]
    with here.database() as conn:
        member = here.member_of(conn, request)
        root = here.services.trace_root
        return outcome_reply(
            queue_of(here).decide_for_next_time(conn, member, root, choices, body.values)
        )


@routes.post("/api/queue/add-next")
def add_next(here: Here, body: DecideForNextTime, request: Request) -> JSONResponse:
    """What was offered beside a choice that is saved already."""
    choices = [item.value() for item in body.items]
    with here.database() as conn:
        member = here.member_of(conn, request)
        root = here.services.trace_root
        return outcome_reply(queue_of(here).add_next_time(conn, member, root, choices, body.values))


@routes.post("/api/queue/sign")
def sign_queue(here: Here, body: SignQueue, request: Request) -> JSONResponse:
    signed = [one.signed() for one in body.signed]
    with here.database() as conn:
        member = here.owner_of(conn, request, "sign")
        root = here.services.trace_root
        return outcome_reply(
            queue_of(here).sign(conn, member, root, body.signature, signed, body.changes)
        )


@routes.get("/api/queue/signed")
def last_signed(here: Here, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        here.member_of(conn, request)
        last = queue_of(here).last_signed(conn)
    return last_json(last)


@routes.post("/api/queue/take-back")
def take_back(here: Here, body: TakeBack, request: Request) -> JSONResponse:
    with here.database() as conn:
        member = here.owner_of(conn, request, "take a signature back")
        root = here.services.trace_root
        return outcome_reply(
            queue_of(here).take_back(conn, member, root, body.signature, body.changes)
        )


@routes.get("/api/queue/signed/{signature}")
def signed_queue(here: Here, signature: UUID, request: Request) -> dict[str, Any]:
    """What the record holds of a signature whose reply was lost."""
    with here.database() as conn:
        member = here.member_of(conn, request)
        return {"changes": saved_changes(conn, here.services.kinds, signature, member.id)}


@routes.post("/api/queue/reject")
def reject_queue(here: Here, body: RejectQueue, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        member = here.owner_of(conn, request, "reject suggestions")
        return {"rejected": queue_of(here).reject(conn, member, here.services.trace_root, body.ids)}
