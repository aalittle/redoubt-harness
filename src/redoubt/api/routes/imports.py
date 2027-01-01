"""Adding a file, and the folder that files are read from."""

import base64
import binascii
import hashlib
import json
from collections.abc import Callable
from dataclasses import asdict
from functools import partial
from pathlib import Path
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request
from starlette.exceptions import HTTPException

from redoubt.api.background import Adding
from redoubt.api.bodies import Body, ImportBody
from redoubt.api.server import Here, Server
from redoubt.approvals import Connection
from redoubt.folder import make, read_folder
from redoubt.imports import files_added
from redoubt.injection import strip_controls_value
from redoubt.members import Member, list_members
from redoubt.surface import FileAdded, FilePreview, FileQuestion, Previews, SurfaceError

CHANGED = "What this file adds has changed since you looked, so nothing was added. Check it again."
# When the connection or the trace is lost at the end, the rows may be in.
NOT_KNOWN = (
    "it stopped before it could say whether the rows are in. Add the file again: rows that are in"
    " already are left out"
)

routes = APIRouter()


def _seal(shown: FilePreview) -> str:
    """The same only for what reads the same. Not the fields: they are not what is added."""
    seen = [shown.title, list(shown.lines), [list(row) for row in shown.rows], shown.more]
    return hashlib.sha256(json.dumps(seen).encode()).hexdigest()


@routes.get("/api/import")
def how_far(here: Here, request: Request) -> dict[str, Any]:
    """The page asks this while rows go in, and when it is opened again."""
    return strip_controls_value(asdict(here.adding.seen_by(*who_adds(here, request))))


@routes.post("/api/import/close")
def close_import(here: Here, body: Body, request: Request) -> dict[str, Any]:
    here.adding.close(*who_adds(here, request))
    return {"status": "done"}


def who_adds(here: Server, request: Request) -> tuple[UUID | None, bool]:
    with here.database() as conn:
        members = list_members(conn)
        member = here.member_of(conn, request) if members else None
    return None if member is None else member.id, len(members) < 2


@routes.post("/api/import")
def import_file(here: Here, body: ImportBody, request: Request) -> dict[str, Any]:
    if here.surface.importer is None:
        raise HTTPException(404, "the installed packs import no files")
    with here.database() as conn:
        member = importing(here, conn, request)
        data = file_there(here, body.folder) if body.folder else sent(body.data)
        ask = partial(
            here.surface.importer.run,
            *(conn, member, here.services.trace_root, data, body.values),
            name=body.name,
            on=body.on,
        )
        looks = here.surface.importer if isinstance(here.surface.importer, Previews) else None
        if looks is None:
            # Nothing is saved before they are sure, so there is nothing to follow either.
            result = add_file(here, member, partial(ask, True), body.name) if body.sure else ask()
            return came_of(result)

        def shown() -> tuple[FileAdded | FileQuestion, dict[str, Any] | None]:
            asked = ask()
            if isinstance(asked, FileAdded) or not (asked.saves and asked.reads):
                return asked, None
            if asked.problem:
                return asked, None
            seen = looks.look(conn, member, data, body.values)
            return asked, {**asdict(seen), "seal": _seal(seen)}

        if not body.sure:
            return came_of(*shown())
        seen: dict[str, Any] | None = None

        def add(watch: Callable[[int, int], object]) -> FileAdded | FileQuestion:
            """Only what they were shown. Another file may have gone in since, which can teach
            this one's account a layout, or add some of its rows. No other goes in from a page
            between this look and the import."""
            nonlocal seen
            asked, seen = shown()
            if seen is None or seen["seal"] != body.seal:
                assert isinstance(asked, FileQuestion)  # without `sure` it is never added
                return asked
            return ask(True, watch=watch)

        result = add_file(here, member, add, body.name)
        if isinstance(result, FileQuestion):  # they were sure of something else
            return came_of(result, seen, CHANGED)
        return came_of(result)


def came_of(
    result: FileAdded | FileQuestion, preview: dict[str, Any] | None = None, changed: str = ""
) -> dict[str, Any]:
    """`changed`: why a press that was to add the file added nothing, and asks again instead."""
    asks = isinstance(result, FileQuestion)
    return strip_controls_value(
        {
            "added": None if asks else asdict(result),
            "question": {**asdict(result), "preview": preview, "changed": changed}
            if asks
            else None,
        }
    )


def sent(data: str) -> bytes:
    try:
        return base64.b64decode(data, validate=True)
    except binascii.Error:
        raise HTTPException(400, "the file did not arrive whole") from None


def add_file(
    here: Server, member: Member | None, run: Callable[..., FileAdded | FileQuestion], name: str
) -> FileAdded | FileQuestion:
    if not here.adding.start(None if member is None else member.id, name):
        raise HTTPException(409, "a file is being added already. Wait until it is in")
    how = Adding("done", problem=NOT_KNOWN)
    try:
        result = run(watch=here.adding.watch)
        how = Adding() if isinstance(result, FileQuestion) else Adding("done", added=result)
        return result
    except SurfaceError as error:
        how = Adding("done", problem=str(error))
        raise
    finally:
        here.adding.end(how)


def previews(here: Server) -> tuple[Previews, Path]:
    if here.services.folder is None or not isinstance(here.surface.importer, Previews):
        raise HTTPException(404, "there is no folder of files here")
    return here.surface.importer, here.services.folder


def importing(here: Server, conn: Connection, request: Request) -> Member | None:
    # The first import creates the household, so nobody exists to be yet.
    return here.owner_of(conn, request, "import a file") if list_members(conn) else None


def file_there(here: Server, file: str) -> bytes:
    """The file with these contents, read again. The page sends no name and no path."""
    importer, folder = previews(here)
    there = read_folder(folder, importer.endings)
    for one in () if there is None else there.files:
        if not one.problem and one.id == file:
            return one.data
    raise HTTPException(404, "that file is no longer in the folder, or it has changed")


@routes.get("/api/folder")
def folder_files(here: Here, request: Request) -> dict[str, Any]:
    importer, folder = previews(here)
    with here.database() as conn:
        importing(here, conn, request)
        there = read_folder(folder, importer.endings)
        files = () if there is None else there.files
        added = files_added(conn, [one.id for one in files if not one.problem])
    new = [one for one in files if one.problem or one.id not in added]
    return strip_controls_value(
        {
            "path": str(folder),
            "exists": there is not None,
            "endings": list(importer.endings),
            "files": [
                {"id": None if f.problem else f.id, "name": f.name, "problem": f.problem}
                for f in new
            ],
            "added": len(files) - len(new),
            "others": 0 if there is None else there.others,
            "left": 0 if there is None else there.left,
        }
    )


@routes.post("/api/folder")
def make_folder(here: Here, request: Request) -> dict[str, Any]:
    _, folder = previews(here)
    with here.database() as conn:
        importing(here, conn, request)
    make(folder)
    return {"path": str(folder)}
