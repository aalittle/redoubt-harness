"""The first list of groups, which the model can suggest."""

from collections.abc import Callable
from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Request
from starlette.exceptions import HTTPException

from redoubt.api.bodies import Body
from redoubt.api.server import Here
from redoubt.injection import strip_controls, strip_controls_value
from redoubt.sessions import SessionError
from redoubt.surface import SurfaceError

routes = APIRouter()


@routes.get("/api/starting")
def starting(here: Here, request: Request) -> dict[str, Any]:
    if here.surface.starting is None:
        raise HTTPException(404, "the installed packs have no starting list")
    now = here.first_list.now()  # first, so that a list made in between is not called missing
    with here.database() as conn:
        here.member_of(conn, request)
        view = here.surface.starting.view(conn)
    # A group's name comes back when it is saved, so it is sent as stored.
    shown = None
    if view is not None:
        groups = [{"name": g.name, "holds": strip_controls(g.holds)} for g in view.groups]
        shown = {**strip_controls_value(asdict(view)), "groups": groups}
    return {
        "title": here.surface.starting.title,
        "form": here.surface.starting.form,
        "model": here.services.local is not None and here.services.pack is not None,
        "work": strip_controls_value(asdict(now)),
        "view": shown,
    }


@routes.post("/api/starting/suggest")
def suggest_starting(here: Here, body: Body, request: Request) -> dict[str, Any]:
    """Start asking the model, and answer at once: a browser may give up on a slow reply."""
    with here.database() as conn:
        member = here.owner_of(conn, request, "ask the model for a list")
    starter, local, pack = here.surface.starting, here.local_now(), here.services.pack
    if starter is None or local is None or pack is None:
        raise HTTPException(409, "there is no local model to ask")

    def work(watch: Callable[[int, int], bool]) -> str:
        root, key = here.services.trace_root, here.services.master_key
        try:
            with here.database() as conn:
                return starter.suggest(conn, member, root, pack(), local, key, watch)
        except (SurfaceError, SessionError) as error:
            return f"It could not finish: {error}."
        except Exception as error:  # nobody else hears of it, and its words can quote anything
            name = type(error).__name__
            here.log.failed("POST /api/starting/suggest", f"unexpected {name}")
            return "It could not finish. The terminal and the trace say more."

    if not here.first_list.start(work):
        raise HTTPException(409, "the model is making a list already")
    return {"started": True}


@routes.post("/api/starting/stop")
def stop_starting(here: Here, body: Body, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        here.owner_of(conn, request, "stop the model")
    here.first_list.stop()
    return {"stopping": True}
