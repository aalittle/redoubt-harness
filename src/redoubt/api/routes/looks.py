"""What the agent looks into, and questions about what it found."""

from collections.abc import Callable, Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request
from starlette.exceptions import HTTPException

from redoubt.api.background import Followed, Looked
from redoubt.api.bodies import FollowBody, LookBody
from redoubt.api.server import Here, Server
from redoubt.injection import strip_controls_value
from redoubt.surface import Inquirer, LookedAt, SurfaceError, Told, found_json, told_json

MAX_FOLLOWS = 20  # questions about one of them
MAX_LOOKS = 20  # answers of the agent that are kept, for all members and apps together

routes = APIRouter()


def inquiry(here: Server, pick: str) -> tuple[Inquirer, str]:
    inquirer = here.surface.inquirer
    question = None if inquirer is None else inquirer.asks(pick)
    if inquirer is None or question is None:
        raise HTTPException(404, "that can't be looked into")
    return inquirer, question


@routes.get("/api/look")
def looked(here: Here, pick: str, request: Request) -> dict[str, Any]:
    """How far it is, and what came of it. The page asks again and again while it waits."""
    with here.database() as conn:
        member = here.member_of(conn, request)
    inquirer, question = inquiry(here, pick)
    ways = inquirer.ways(pick)
    # In this order: a run that starts in between must not be taken for one that ended.
    this = here.looks.get((here.services.app, member.id, pick))
    follows = [] if this is None else [*this.follows]
    working = here.looking.now().state == "working"
    ended = this is None or this.found is not None or this.stopped or bool(this.problem)
    problem = "" if this is None else this.problem
    if not ended and not working:
        ended, problem = True, "It could not finish."
    shown: dict[str, Any] = {
        "question": question,
        "ways": [asdict(way) for way in ways],
        "model": here.services.local is not None and here.services.no_model() is None,
        "working": not ended,
        "at": None if this is None else this.at.isoformat(),
        "steps": [] if this is None else [asdict(step) for step in this.steps],
        "found": None,
        "stopped": this is not None and this.stopped,
        "problem": problem,
        "suggests": [],
        "follows": [],
        "follow_ups": here.surface.follow_ups,
        "detail": here.surface.wording.detail,
        "guess": here.surface.wording.guess,
    }
    if this is not None and this.found is not None:
        shown["found"] = found_json(this.found)
        shown["suggests"] = [*inquirer.suggests(pick)]
        for one in follows:
            lost = not one.ended and not working
            shown["follows"].append(
                {
                    "asked": one.asked,
                    "working": not one.ended and not lost,
                    "told": None if one.told is None else told_json(one.told),
                    "stopped": one.stopped,
                    "problem": "It could not finish." if lost else one.problem,
                }
            )
    return strip_controls_value(shown)


@routes.post("/api/look")
def start_look(here: Here, body: LookBody, request: Request) -> dict[str, Any]:
    """Start, and answer at once: it takes minutes. Any member may ask, as with a question: the
    agent reads what they may read, and changes nothing."""
    with here.database() as conn:
        member = here.member_of(conn, request)
        caller = here.caller_of(conn, member)
    inquirer, _ = inquiry(here, body.pick)
    pack = here.services.pack
    if pack is None:
        raise HTTPException(409, "the agent can't be asked here")
    provider = here.to_look()
    this = Looked(datetime.now(UTC))

    def work(watch: Callable[[int, int], bool]) -> str:
        def tell(steps: Sequence[LookedAt]) -> None:
            this.steps = steps

        root, key = here.services.trace_root, here.services.master_key
        try:
            with here.database() as conn:
                this.found = inquirer.look_into(
                    body.pick,
                    conn,
                    caller,
                    root,
                    pack(),
                    provider,
                    key,
                    tell,
                    lambda: not watch(len(this.steps), 0),
                )
            this.stopped = this.found is None
        except SurfaceError as error:
            this.problem = f"{str(error)[:1].upper()}{str(error)[1:]}."
        except Exception as error:  # nobody else hears of it, and its words can quote anything
            here.log.failed("POST /api/look", f"unexpected {type(error).__name__}")
            this.problem = "It could not finish. The terminal and the trace say more."
        return ""

    if not here.looking.start(work, lambda: begin(here, member.id, body.pick, this)):
        raise HTTPException(409, "the agent is still busy with another question; try again soon")
    place = inquirer.opens(body.pick)
    return {"started": True, "opens": None if place is None else asdict(place)}


def begin(here: Server, member: UUID, pick: str, this: Looked) -> None:
    here.looks.pop((here.services.app, member, pick), None)
    while len(here.looks) >= MAX_LOOKS:
        here.looks.pop(next(iter(here.looks)))  # the oldest
    here.looks[here.services.app, member, pick] = this
    here.looking.chatting = None


@routes.post("/api/look/follow")
def follow_look(here: Here, body: FollowBody, request: Request) -> dict[str, Any]:
    """Ask about an analysis, and answer at once, as when starting one. If it is a question that
    the agent looks into, the page is told which, and nothing starts."""
    with here.database() as conn:
        member = here.member_of(conn, request)
        caller = here.caller_of(conn, member)
    if not here.surface.follow_ups:
        raise HTTPException(404, "this app answers no questions about an answer")
    inquirer, _ = inquiry(here, body.pick)
    if (asked := here.inquiry_in(body.text)) is not None:
        if asked["pick"] == body.pick:  # looking again would end the conversation
            raise HTTPException(409, "that is the question answered above")
        here.log.sent_on(member, asked["pick"])
        return {"inquiry": asked}
    key_of = (here.services.app, member.id, body.pick)
    pack, this = here.services.pack, here.looks.get(key_of)
    if pack is None or this is None or this.found is None:
        raise HTTPException(409, "that analysis is gone; look again, and then ask")
    if len(this.follows) >= MAX_FOLLOWS:
        raise HTTPException(409, f"{MAX_FOLLOWS} questions is the most for one analysis")
    about, provider = this.found, here.local_now() if here.services.no_model() is None else None
    earlier: list[Told] = []
    one = Followed(body.text.strip())

    def work(watch: Callable[[int, int], bool]) -> str:
        root, key = here.services.trace_root, here.services.master_key
        try:
            with here.database() as conn:
                one.told = inquirer.follow(
                    body.pick,
                    about,
                    earlier,
                    one.asked,
                    conn,
                    caller,
                    root,
                    pack(),
                    provider,
                    key,
                    lambda: not watch(0, 0),
                )
            one.stopped = one.told is None
        except SurfaceError as error:
            one.problem = f"{str(error)[:1].upper()}{str(error)[1:]}."
        except Exception as error:  # nobody else hears of it, and its words can quote anything
            here.log.failed("POST /api/look/follow", f"unexpected {type(error).__name__}")
            one.problem = "It could not finish. The terminal and the trace say more."
        return ""

    def begin_follow() -> None:
        earlier.extend(one.told for one in this.follows if one.told is not None)
        this.follows.append(one)
        if here.looks.get(key_of) is this:  # a new look may have come in between
            here.looks.pop(key_of)
            here.looks[key_of] = this  # the last one is the one that can be stopped
        here.looking.chatting = None

    if not here.looking.start(work, begin_follow):
        raise HTTPException(409, "the agent is still busy with another question; try again soon")
    return {"inquiry": None}


@routes.post("/api/look/stop")
def stop_look(here: Here, body: LookBody, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        member = here.member_of(conn, request)
    this = (here.services.app, member.id, body.pick)
    # What runs now can also be somebody's chat, and then no look may stop it.
    if not here.looking.stop(
        lambda: here.looking.chatting is None and next(reversed(here.looks), None) == this
    ):
        raise HTTPException(403, "only the person who asked may stop it")
    return {"stopping": True}
