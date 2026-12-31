"""What the app has, its forms, and its agent."""

from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Request
from starlette.exceptions import HTTPException

from redoubt.api.agent import agent_json
from redoubt.api.bodies import FormBody
from redoubt.api.replies import last_json
from redoubt.api.server import Here
from redoubt.approvals import create_proposal, take_place_of
from redoubt.db.errors import database_errors_traced
from redoubt.injection import strip_controls_value
from redoubt.members import list_members
from redoubt.surface import Gathers, Record, TakesBack
from redoubt.trace import TraceWriter, trace_path

routes = APIRouter()


@routes.get("/api/pack")
def pack(here: Here, request: Request) -> dict[str, Any]:
    importer = here.surface.importer
    with here.database() as conn:
        # Before there is a household, nobody is asked who they are.
        member = here.member_of(conn, request) if list_members(conn) else None
        result = {
            "called": here.surface.called,
            "queue": None if here.surface.queue is None else {"title": here.surface.queue.title},
            "forms": [
                {
                    "name": form.name,
                    "title": form.title,
                    "fields": [asdict(f) for f in form.fields(conn)],
                }
                for form in here.surface.forms
            ],
            "importer": None
            if importer is None
            else {
                "title": importer.title,
                "intro": importer.intro,
                "questions": importer.questions(conn),
            },
            "starting": here.surface.starting is not None,
            "screens": [{"name": s.name, "title": s.title} for s in here.surface.screens],
            "setup": [
                {"name": s.name, "title": s.title, "within": here.surface.within.get(s.name)}
                for s in here.surface.setup
            ],
            "teaches": list(here.surface.teaches),
            "tabs": [asdict(tab) for tab in here.surface.tabs],
            "letter": None if here.surface.letter is None else {"name": here.surface.letter.name},
            "asking": None if here.surface.asking is None else here.surface.asking.name,
            "to_do": None if here.surface.to_do is None else here.surface.to_do.name,
            "inquirer": None
            if here.surface.inquirer is None
            else {"title": here.surface.inquirer.title},
            "wording": asdict(here.surface.wording),
            "purpose": None
            if here.services.purpose is None
            else here.services.purpose.as_data(member is not None and member.role == "owner"),
            "columns": {name: asdict(column) for name, column in here.surface.columns.items()},
            "no_model": here.services.no_model(),
            "model_fix": here.services.model_fix(),
            "no_app": here.services.no_app,
        }
    return strip_controls_value(result)


@routes.get("/api/agent")
def agent(here: Here, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        member = here.member_of(conn, request)
        record = Record() if here.surface.record is None else here.surface.record.read(conn)
        return strip_controls_value(
            agent_json(
                conn,
                record,
                member.id,
                here.services.tests,
                here.surface.inquirer,
                here.services.model_about(),
            )
        )


@routes.post("/api/forms/{name}")
def submit_form(here: Here, name: str, body: FormBody, request: Request) -> dict[str, Any]:
    form = next((f for f in here.surface.forms if f.name == name), None)
    if form is None:
        raise HTTPException(404, "no such form")
    trace_id = uuid4()
    path = trace_path(here.services.trace_root, trace_id, datetime.now(UTC).date())
    with here.database() as conn:
        member = here.member_of(conn, request)
        draft = form.draft(conn, body.values)
        with (
            TraceWriter(path, trace_id) as trace,
            database_errors_traced(trace, "propose a change"),
        ):
            proposal = create_proposal(
                conn,
                here.services.kinds,
                trace,
                kind=draft.kind,
                payload=draft.payload,
                reason="added by hand",
                proposed_by=member.id,
                source=f"web form: {form.name}",
                affected_rows=draft.affected_rows,
            )
        if draft.replaces is not None:
            outcome = take_place_of(
                conn,
                here.services.kinds,
                draft.replaces,
                proposal,
                member.id,
                here.services.trace_root,
            )
            if outcome.status != "done":
                raise HTTPException(409, outcome.message)
    said = {"said": draft.said, "undo": draft.undo} if draft.undo else {}
    return strip_controls_value({"proposal": str(proposal), **said})


@routes.post("/api/forms/{name}/together")
def together(here: Here, name: str, body: FormBody, request: Request) -> dict[str, Any]:
    """What stands beside a list while rows of it are ticked. It is a POST because the rows can
    be too many for an address. Nothing can be written here."""
    form = next((f for f in here.surface.forms if f.name == name), None)
    if not isinstance(form, Gathers):
        raise HTTPException(404, "no such form")
    with here.database() as conn:
        here.owner_of(conn, request, "change these")
        with conn.transaction():
            conn.execute("set transaction read only")
            found = form.together(conn, body.values)
    return strip_controls_value(asdict(found))


@routes.get("/api/forms/{name}/last")
def last_change(here: Here, name: str, request: Request) -> dict[str, Any]:
    """The change that this form would undo now."""
    form = next((f for f in here.surface.forms if f.name == name), None)
    if not isinstance(form, TakesBack):
        raise HTTPException(404, "no such form")
    with here.database() as conn:
        here.member_of(conn, request)
        last = form.last(conn)
    return last_json(last)
