"""The app's screens, and the rows behind their figures."""

from typing import Any

from fastapi import APIRouter, Request
from starlette.exceptions import HTTPException

from redoubt.api.server import Here, Server
from redoubt.ask import Caller
from redoubt.injection import strip_controls_value
from redoubt.screens import open_rows, open_screen
from redoubt.surface import Picks, Screen

routes = APIRouter()


def screen_for(
    here: Server, name: str, pick: str | None, request: Request
) -> tuple[Screen, str, Caller]:
    with here.database() as conn:
        member = here.member_of(conn, request)
        caller = here.caller_of(conn, member)
    pack, screens = here.services.screens()
    found = next((s for s in screens if s.name == name), None)
    if found is None:
        raise HTTPException(404, "no such screen")
    if pick is not None:
        found = found.picked(pick) if isinstance(found, Picks) else None
        if found is None:
            raise HTTPException(404, "no such choice on this screen")
    return found, pack, caller


def is_letter(here: Server, name: str, pick: str | None) -> bool:
    """Whether it is the app's first page itself, and not a closer look from it."""
    letter = here.surface.letter
    return pick is None and letter is not None and letter.name == name


@routes.get("/api/screens/{name}")
def screen(here: Here, name: str, request: Request, pick: str | None = None) -> dict[str, Any]:
    found, pack, caller = screen_for(here, name, pick, request)
    shown = open_screen(
        found,
        pack,
        here.services.trace_root,
        caller=caller,
        letter=is_letter(here, name, pick),
    )
    return strip_controls_value(shown)


@routes.get("/api/screens/{name}/{question}")
def screen_rows(
    here: Here, name: str, question: str, request: Request, pick: str | None = None
) -> dict[str, Any]:
    found, pack, caller = screen_for(here, name, pick, request)
    adds = {column for column, name in here.surface.columns.items() if name.adds}
    shown = open_rows(found, pack, question, here.services.trace_root, caller=caller, adds=adds)
    if shown is None:
        raise HTTPException(404, "no such question on this screen")
    return strip_controls_value(shown)
