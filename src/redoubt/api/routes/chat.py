"""The open chat: what was said, how far the answer is, and the next thing a person types.

A conversation is kept until the server stops, for the member who had it. The trace has the steps of
each turn. See docs/adr/0161-the-model-leads-the-chat.md.
"""

from collections.abc import Callable
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Request
from starlette.exceptions import HTTPException

from redoubt.api.bodies import Body, ChatBody
from redoubt.api.replies import proposal_json
from redoubt.api.server import Here
from redoubt.approvals import list_pending, saved_changes
from redoubt.chat import Turn, answer, read_skills, step_json
from redoubt.injection import strip_controls_value
from redoubt.loop import Became

MAX_TURNS = 50

routes = APIRouter()


@routes.get("/api/chat")
def conversation(here: Here, request: Request) -> dict[str, Any]:
    """The page asks again and again while it waits."""
    if here.services.pack is None or here.services.no_app is not None:
        raise HTTPException(404, "there is no app to chat about")
    working = here.looking.now().state == "working"  # first: a turn that ends now has ended below
    with here.database() as conn:
        member = here.member_of(conn, request)
        turns = [*here.chats.get(member.id, [])]
        kinds = here.services.kinds
        proposed = any(turn.proposal is not None for turn in turns)
        waiting = {p.id: p for p in list_pending(conn, kinds, member.id)} if proposed else {}
        saved = {
            turn.proposal: saved_changes(conn, kinds, turn.proposal, member.id) is not None
            for turn in turns
            if turn.proposal is not None and turn.proposal not in waiting
        }
    part = here.services.pack().chat
    shown: list[dict[str, Any]] = []
    for turn in turns:
        lost = not turn.ended and not working
        change = None if turn.proposal is None else waiting.get(turn.proposal)
        if change is not None:
            turn.change = ": ".join(value for _, value in change.summary[:2])
        shown.append(
            {
                "asked": turn.asked,
                "at": turn.at.isoformat(),
                "steps": [step_json(step) for step in [*turn.steps]],
                "answer": turn.answer,
                "change": None if change is None else proposal_json(change),
                "decided": None
                if turn.proposal is None or change is not None
                else ("saved" if saved[turn.proposal] else "not saved"),
                "was": turn.change,
                "problem": "It could not finish." if lost else turn.problem,
                "notices": list(turn.notices),
                "run_id": None if turn.run_id is None else str(turn.run_id),
                "working": not turn.ended and not lost,
            }
        )
    return strip_controls_value(
        {
            "turns": shown,
            "busy": working,
            "no_model": here.services.no_model(),
            "examples": [] if part is None else list(part.examples),
            "tables": [] if part is None else list(part.tables),
            "skills": []
            if part is None
            else [{"name": one.name, "about": one.about} for one in read_skills(part.skills)],
        }
    )


@routes.post("/api/chat")
def say(here: Here, body: ChatBody, request: Request) -> dict[str, Any]:
    """Start on an answer, and reply at once: it takes a while. Any member may ask. The model reads
    what they may read, and only an owner's chat can propose a change."""
    with here.database() as conn:
        member = here.member_of(conn, request)
        caller = here.caller_of(conn, member)
    pack, provider = here.services.pack, here.to_look()
    if pack is None or here.services.no_app is not None or pack().chat is None:
        raise HTTPException(409, "this app has nothing to chat about")
    if provider is None:
        raise HTTPException(409, "there is no model on this computer to answer")
    turns = here.chats.setdefault(member.id, [])
    if len(turns) >= MAX_TURNS:
        raise HTTPException(409, "this chat is long enough; start a new one")
    turn, before = Turn(body.text.strip()), [*turns]

    def work(watch: Callable[[int, int], bool]) -> str:
        try:
            with here.database() as conn:

                def became(proposal: UUID) -> Became:
                    if saved_changes(conn, here.services.kinds, proposal, member.id) is not None:
                        return "saved"
                    waiting = list_pending(conn, here.services.kinds, member.id)
                    waits = any(one.id == proposal for one in waiting)
                    return "awaiting_approval" if waits else "not saved"

                answer(
                    turn,
                    before,
                    pack(),
                    provider,
                    here.services.trace_root,
                    conn,
                    caller,
                    here.services.master_key,
                    stopped=lambda: not watch(len(turn.steps), 0),
                    became=became,
                )
        except Exception as error:  # nobody else hears of it, and its words can quote anything
            here.log.failed("POST /api/chat", f"unexpected {type(error).__name__}")
            turn.problem = "It could not finish. The terminal and the trace say more."
        finally:
            turn.ended = True
        return ""

    def begin() -> None:
        turns.append(turn)
        here.looking.chatting = (here.services.app, member.id)

    if not here.looking.start(work, begin):
        raise HTTPException(409, "the model is still busy with another question; try again soon")
    return {"started": True}


@routes.post("/api/chat/stop")
def stop(here: Here, body: Body, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        member = here.member_of(conn, request)
    turns, mine = here.chats.get(member.id, []), (here.services.app, member.id)
    if not here.looking.stop(
        lambda: here.looking.chatting == mine and bool(turns) and not turns[-1].ended
    ):
        raise HTTPException(403, "only the person who asked may stop it")
    return {"stopping": True}


@routes.post("/api/chat/new")
def start_again(here: Here, body: Body, request: Request) -> dict[str, Any]:
    """Forget this conversation. What it proposed still waits in To do."""
    with here.database() as conn:
        member = here.member_of(conn, request)
    if any(not turn.ended for turn in here.chats.get(member.id, [])):
        raise HTTPException(409, "stop the answer first")
    here.chats.pop(member.id, None)
    return {"done": True}
