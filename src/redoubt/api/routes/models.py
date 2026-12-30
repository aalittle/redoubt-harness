"""The model on this computer."""

from typing import Any

from fastapi import APIRouter, Request
from starlette.exceptions import HTTPException

from redoubt.api.bodies import ModelBody
from redoubt.api.server import Here
from redoubt.injection import strip_controls, strip_controls_value
from redoubt.providers.base import ProviderError
from redoubt.providers.built_in import BUILT_IN, command_to_get
from redoubt.providers.one_thread import OTHER, ModelNotChanged
from redoubt.trace import TraceError

routes = APIRouter()


@routes.get("/api/model")
def model(here: Here, request: Request) -> dict[str, Any]:
    """The page asks this each second while it waits for the model."""
    with here.database() as conn:
        here.member_of(conn, request)
    return {"loaded": here.services.model_loaded()}


@routes.get("/api/models")
def model_choices(here: Here, request: Request) -> dict[str, Any]:
    """Which model answers, and which others there are. Everyone here may know."""
    with here.database() as conn:
        here.member_of(conn, request)
    if here.models is None:
        raise HTTPException(404, "the model can't be chosen here")
    rows = [
        {
            "id": one.id,
            "label": one.label,
            "lines": [one.known_for, one.licence, f"Uses {one.memory} of memory while it runs."],
            "ready": one.downloaded,
            "size": one.download,
            "get": command_to_get(one),
        }
        for one in BUILT_IN.values()
    ]
    if here.models.other is not None:
        by = f"Run by another program on this computer, on port {here.models.other.port}."
        unknown = "Redoubt cannot see whether that program keeps or passes on what it gets."
        rows.append(
            {
                "id": OTHER,
                "label": here.models.other.model,
                "lines": [by, unknown],
                "ready": True,  # asked only when it is chosen
                "size": "",
                "get": "",
            }
        )
    why = here.models.missing()
    problem = "" if why is None else f"{why[:1].upper()}{why[1:]}. {here.models.fix()}"
    shown = {"chosen": here.models.chosen, "problem": problem, "models": rows}
    return strip_controls_value(shown)


@routes.post("/api/models")
def change_model(here: Here, body: ModelBody, request: Request) -> dict[str, Any]:
    """Saved on the press. It is a setting of this computer and no data of the household, so
    there is no proposal: an owner, a trace, and the same call as the way back. See ADR 0153."""
    with here.database() as conn:
        member = here.owner_of(conn, request, "change the model")
    if here.models is None:
        raise HTTPException(404, "the model can't be chosen here")
    try:
        label = here.models.change(body.was, body.to, here.services.trace_root, str(member.id))
    except (ModelNotChanged, ProviderError) as error:
        raise HTTPException(409, strip_controls(str(error))) from None
    except TraceError:
        raise  # it has an answer of its own
    except OSError as error:
        raise HTTPException(500, f"the choice can't be saved ({error.strerror})") from None
    return {"label": strip_controls(label)}
