"""The JSON API behind the web UI: `create_app` puts the parts together.

Endpoints are in `routes/`, one module for each subject. They are plain `def`, so FastAPI runs each
on a worker thread and the synchronous database code can't block the server. Every request opens its
own connection, as the CLI does.

Every value sent to the browser is data. The frontend shows it as text and nothing else.
"""

import psycopg
from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from redoubt.api import apps
from redoubt.api.apps import OfAnApp
from redoubt.api.guard import Guard, policy
from redoubt.api.log import ServerLog
from redoubt.api.replies import error_reply
from redoubt.api.routes import (
    asking,
    changes,
    chat,
    imports,
    looks,
    memory,
    models,
    pack,
    people,
    queue,
    screens,
    starting,
)
from redoubt.api.server import Here, NoDatabase, Server
from redoubt.api.services import Services
from redoubt.approvals import ProposalError
from redoubt.db.errors import LOST, LOST_WHILE_SAVING, describe, is_lost
from redoubt.folder import FolderError
from redoubt.memory import MemoryUnavailable
from redoubt.surface import SurfaceError
from redoubt.trace import SavedWithoutTrace, TraceError

__all__ = ["Services", "create_app"]

SUBJECTS = (
    apps,
    people,
    changes,
    pack,
    screens,
    models,
    starting,
    queue,
    imports,
    memory,
    looks,
    asking,
    chat,
)

page = APIRouter()


def create_app(services: Services, *others: Services) -> Guard:
    """The whole server, with one `Services` for each app that has screens. Returns the guard, not
    the app inside it, so nothing can run it bare."""
    server = Server(services)
    servers = [server, *(Server(other, server) for other in others)]
    for one in servers:
        one.beside = (services, *others)
    # FastAPI's own docs pages load scripts from a CDN, so they are off.
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.servers = servers
    app.add_middleware(OfAnApp, names=[one.app for one in (services, *others) if one.app])
    # One flat list, not `include_router`, which keeps each router as a box of its own. The tests
    # that try every endpoint against the guard walk this list.
    for part in (*(subject.routes for subject in SUBJECTS), page):  # `page` takes what is left
        app.router.routes.extend(part.routes)
    _answer_errors(app, server.log)
    return Guard(
        app, services.port, server.csrf_key, services.door, server.log.blocked, server.log.id
    )


@page.get("/{path:path}")
def built_page(here: Here, path: str) -> Response:
    found = here.services.static.get(f"/{path}")
    if found is None:
        raise HTTPException(404, "not found")
    headers = {"content-security-policy": policy(found.script_hashes)}
    return Response(found.body, media_type=found.media_type, headers=headers)


def _answer_errors(app: FastAPI, log: ServerLog) -> None:
    """One short line for each kind, never a stack trace or the request's own content."""

    def refused(_: Request, error: Exception) -> JSONResponse:
        return error_reply(400, str(error))

    for kind in (SurfaceError, ProposalError, MemoryUnavailable, FolderError):
        app.add_exception_handler(kind, refused)

    @app.exception_handler(HTTPException)
    def http_error(_: Request, error: HTTPException) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        if error.status_code in (401, 403):
            log.blocked(str(error.detail))
        return error_reply(error.status_code, str(error.detail))

    @app.exception_handler(RequestValidationError)
    def invalid(_: Request, error: RequestValidationError) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        return error_reply(422, "the request is not in the expected form")

    @app.exception_handler(TraceError)
    def no_trace(_: Request, error: TraceError) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        log.lost()
        saved = isinstance(error, SavedWithoutTrace)
        so = "but the work itself was saved" if saved else "so nothing was done"
        return error_reply(500, f"the trace can't be written ({error.strerror}), {so}")

    # What is traced is the endpoint as we wrote it, without the ids in the address. Not the
    # question, or the database's own words, which can quote data: nobody has checked who is asking.
    def endpoint(request: Request) -> str:
        route = request.scope.get("route")  # none if it failed before one was found
        return request.method if route is None else f"{request.method} {route.path}"

    @app.exception_handler(NoDatabase)
    def no_database(request: Request, _: NoDatabase) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        log.failed(endpoint(request), "could not connect to the database")
        return error_reply(
            503, "could not connect to the database. Is `docker compose up -d` running?", "database"
        )

    @app.exception_handler(psycopg.OperationalError)
    def database_failed(request: Request, error: psycopg.OperationalError) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        if not is_lost(error):  # it answered, e.g. a deadlock
            log.failed(endpoint(request), describe(error))
            return error_reply(503, "the database could not finish that. Try again.")
        # Lost partway. If it went during the commit, the change was saved. Don't guess.
        read = request.method == "GET"
        why = LOST if read else LOST_WHILE_SAVING
        log.failed(endpoint(request), why)
        return error_reply(
            503, f"{why}. Check before you try again.", "database" if read else "unsure"
        )

    @app.exception_handler(Exception)
    def unexpected(request: Request, error: Exception) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        # Its type only. Its words can quote anything, and nobody has checked who is asking.
        log.failed(endpoint(request), f"unexpected {type(error).__name__}")
        return error_reply(500, "the server failed. Its terminal shows why.")
