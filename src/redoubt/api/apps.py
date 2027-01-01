"""Several apps behind one server: which one an address is about.

`/api/apps/NAME/...` is the API for that app, and `/apps/NAME/` is the page with that app in it.
An address that names no app is about the first one. The endpoints are written once and don't know
of this: the name is taken off the address here, after the guard, and `Here` gives each one the
server of its app. See docs/adr/0171-several-apps-in-one-window.md.
"""

from collections.abc import Collection
from typing import Any

from fastapi import APIRouter
from starlette.types import ASGIApp, Receive, Scope, Send

from redoubt.api.replies import error_reply
from redoubt.api.server import APP, Here
from redoubt.injection import strip_controls_value

START = "/api/apps/"

routes = APIRouter()


class OfAnApp:
    """Takes `apps/NAME/` off an address of the API. Only there, so what is left of it is still in
    the API, and the guard has looked at it as such."""

    def __init__(self, app: ASGIApp, names: Collection[str]) -> None:
        self.app, self.names = app, names

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"].startswith(START):
            name, _, rest = scope["path"].removeprefix(START).partition("/")
            if name not in self.names:
                await error_reply(404, "no such app")(scope, receive, send)
                return
            path = f"/api/{rest}"
            # In place: what reports a failure is outside this, and reads the route from it.
            scope.update({"path": path, "raw_path": path.encode(), APP: name})
        await self.app(scope, receive, send)


@routes.get("/api/apps")
def apps(here: Here) -> dict[str, Any]:
    """The apps that have screens. Nothing of the household's, so nobody is asked who they are.
    `chat`: whether it can be asked about there, and `changes`: whether a change can be proposed."""
    parts = {
        one.app: one.pack().chat
        for one in here.beside
        if one.pack is not None and one.no_app is None
    }
    return strip_controls_value(
        {
            "apps": [
                {
                    "name": one.app,
                    "called": one.surface.called,
                    "theme": one.surface.theme,
                    "chat": (part := parts.get(one.app)) is not None,
                    "changes": part is not None and bool(part.changes),
                }
                for one in here.beside
            ],
            "here": here.services.app or None,
        }
    )
