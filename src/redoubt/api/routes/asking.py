"""Asking a question, and the runs that came of it."""

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request
from starlette.exceptions import HTTPException

from redoubt.api.bodies import AskBody
from redoubt.api.replies import answer_json
from redoubt.api.runs import list_runs, may_correct, one_run, show_run
from redoubt.api.server import Here, Server
from redoubt.ask import run_reading
from redoubt.members import Member

routes = APIRouter()


def refuse_elsewhere(here: Server, member: Member, run_id: UUID) -> None:
    """Another app's question. This one would read the same words in its own way."""
    run = one_run(here.services.trace_root, member, run_id)
    if run is not None and here.is_elsewhere(run["app"]):
        raise HTTPException(409, "that was asked in another app; ask it again there")


@routes.post("/api/ask")
def ask(here: Here, body: AskBody, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        member = here.member_of(conn, request)
        caller = here.caller_of(conn, member)
    if not body.corrections and (told := here.on_purpose(body.question, caller)) is not None:
        return {"inquiry": None, "told": str(told.run_id)}  # the page opens that run
    # Before it is read: a reader of amounts would only say that it can't tell why.
    if not body.corrections and (asked := here.inquiry_in(body.question)) is not None:
        here.log.sent_on(member, asked["pick"])
        return {"inquiry": asked}
    # The same words for "no such run" and "not yours", as when opening one.
    if body.corrects is not None and not may_correct(
        here.services.trace_root, member, body.corrects
    ):
        raise HTTPException(404, "the question you are correcting has no trace; ask it again")
    if body.corrects is not None:
        refuse_elsewhere(here, member, body.corrects)
    if here.services.no_app is not None:
        raise HTTPException(409, here.services.no_app)
    agent, reader = here.services.asker()
    pairs = [f"{name}={value}" for name, value in body.corrections.items()]
    outcome, _ = run_reading(
        body.question,
        agent,
        reader,
        pairs,
        here.services.trace_root,
        caller=caller,
        corrects=body.corrects,
    )
    return {**answer_json(outcome, reader), "inquiry": None}


@routes.get("/api/runs")
def runs(here: Here, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        member = here.member_of(conn, request)
    return {"runs": list_runs(here.services.trace_root, member, here.is_elsewhere)}


@routes.get("/api/runs/{run_id}")
def run(here: Here, run_id: UUID, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        member = here.member_of(conn, request)
        sections = show_run(conn, here.services.kinds, here.services.trace_root, member, run_id)
    if sections is None:
        raise HTTPException(404, "no such run")
    found = one_run(here.services.trace_root, member, run_id)
    if found is not None and here.is_elsewhere(found["app"]):
        found["again"] = False  # its steps, and not an answer of this app's
    return {"sections": sections, "run": found}


@routes.post("/api/runs/{run_id}/answer")
def answer_again(here: Here, run_id: UUID, request: Request) -> dict[str, Any]:
    """The answer to a question that was asked before, worked out again from the same words and
    corrections. No amount of an earlier answer is stored, so there is none to show."""
    with here.database() as conn:
        member = here.member_of(conn, request)
        caller = here.caller_of(conn, member)
    run = one_run(here.services.trace_root, member, run_id)
    if run is None or not may_correct(here.services.trace_root, member, run_id):
        raise HTTPException(404, "that question is no longer kept; ask it again")
    refuse_elsewhere(here, member, run_id)
    if not run["again"]:
        raise HTTPException(409, "only the steps of that answer are kept; ask it again")
    if here.services.no_app is not None:
        raise HTTPException(409, here.services.no_app)
    agent, reader = here.services.asker()
    outcome, _ = run_reading(
        run["input"],
        agent,
        reader,
        [f"{name}={value}" for name, value in run["corrections"].items()],
        here.services.trace_root,
        caller=caller,
        corrects=run_id,
        kind="screen",
    )
    return {**answer_json(outcome, reader), "inquiry": None}
