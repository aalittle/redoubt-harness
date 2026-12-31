"""The app's screens, and what is typed on them."""

from collections.abc import Callable
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Request
from starlette.exceptions import HTTPException

from redoubt.api.bodies import Body, Typed
from redoubt.api.server import Here, Server
from redoubt.ask import Caller
from redoubt.injection import strip_controls_value
from redoubt.screens import hear, heard_json, open_rows, open_screen
from redoubt.surface import Heard, Hears, Picks, Reads, Screen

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


@routes.get("/api/screens/{name}")
def screen(here: Here, name: str, request: Request, pick: str | None = None) -> dict[str, Any]:
    found, pack, caller = screen_for(here, name, pick, request)
    return strip_controls_value(open_screen(found, pack, here.services.trace_root, caller=caller))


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


@routes.post("/api/screens/{name}/typed")
def typed(here: Here, name: str, body: Typed, request: Request) -> dict[str, Any]:
    """Which lists the typed words fill in. No model runs, and nothing is changed. With `ask`
    it is a question, which has an address of its own."""
    found, pack, caller = screen_for(here, name, None, request)
    asks = here.surface.asking is not None and name == here.surface.asking.name
    if not isinstance(found, Hears) or (body.ask and not asks):
        raise HTTPException(404, "nothing can be typed on this screen")
    if body.ask and (told := here.on_purpose(body.text, caller)) is not None:
        # `final`: nothing else may answer it. The page opens that run.
        said = heard_json(Heard(None, declined=True, final=True), told.run_id)
        return {**said, "inquiry": None}
    inquiry = here.inquiry_in(body.text)
    agent = inquiry["pick"] if body.ask and inquiry is not None else None
    reply = hear(
        found, pack, body.text, here.services.trace_root, caller=caller, ask=body.ask, agent=agent
    )
    # Offered only to someone who may ask it, and where there is one.
    can = caller.role == "owner" and isinstance(found, Reads) and here.services.local is not None
    reply["model"] = reply["model"] and can and here.services.no_model() is None
    reply["inquiry"] = inquiry
    return strip_controls_value(reply)


@routes.post("/api/screens/{name}/read")
def read_typed(here: Here, name: str, body: Typed, request: Request) -> dict[str, Any]:
    """Start the model on words that `typed` could not read, and answer at once: loading it can
    take longer than a browser waits. Nothing is changed."""
    with here.database() as conn:
        member = here.owner_of(conn, request, "ask the model to read this")
    found, pack_name, caller = screen_for(here, name, None, request)
    if not isinstance(found, Reads):
        raise HTTPException(404, "the model reads nothing on this screen")
    local, pack = here.local_now(), here.services.pack
    if local is None or pack is None:
        raise HTTPException(409, "there is no local model to ask")
    mine = str(uuid4())

    def work(watch: Callable[[int, int], bool]) -> str:
        root, key = here.services.trace_root, here.services.master_key

        def ask() -> Heard:
            with here.database() as conn:
                return found.read(body.text, conn, caller, root, pack(), local, key)

        try:
            reply = hear(found, pack_name, body.text, root, caller=caller, read=ask)
        except Exception as error:  # nobody else hears of it, and its words can quote anything
            here.log.failed("POST /api/screens/read", f"unexpected {type(error).__name__}")
            return "It could not finish. The terminal and the trace say more."
        if watch(1, 1):  # after a stop, what it read is dropped
            last = {"id": mine, "member": member.id, "reply": strip_controls_value(reply)}
            here.read_last.update(last)
        return ""

    if not here.reading.start(work):
        raise HTTPException(409, "the model is still busy with the last one; try again soon")
    return {"id": mine}


@routes.get("/api/read/{mine}")
def read_reply(here: Here, mine: str, request: Request) -> dict[str, Any]:
    """What the model made of it. The page asks for this while it waits."""
    now = here.reading.now()  # first, so that a reply made in between is not called missing
    with here.database() as conn:
        member = here.member_of(conn, request)
    done = here.read_last.get("id") == mine and here.read_last.get("member") == member.id
    return {
        "working": now.state == "working" and not done,
        "reply": here.read_last["reply"] if done else None,
        "message": now.message,
    }


@routes.post("/api/read/stop")
def stop_reading(here: Here, body: Body, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        here.owner_of(conn, request, "stop the model")
    here.reading.stop()
    return {"stopping": True}
