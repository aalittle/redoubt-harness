"""The open chat: what was said, how far the answer is, and the next thing a person types.

Each turn is kept as it ends, for the member who had it, until they delete it. The trace has
the steps of each turn. A member has one conversation open, whichever app it was begun in, and a
question is put to the app that the address names. See docs/adr/0161-the-model-leads-the-chat.md,
0162-chats-are-kept.md and 0173-one-chat-for-all-apps.md.
"""

from collections.abc import Callable
from copy import copy
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query, Request
from starlette.exceptions import HTTPException

from redoubt import chats
from redoubt.about import About, about_page, about_row
from redoubt.agents import Undo
from redoubt.api.bodies import AboutBody, Body, ChatBody, DeleteChatBody, OneChatBody
from redoubt.api.replies import proposal_json
from redoubt.api.routes.screens import is_letter, screen_for
from redoubt.api.server import Here, Server
from redoubt.approvals import Connection, list_pending, saved_changes
from redoubt.chat import Other, Turn, answer, leads, read_skills, step_json
from redoubt.chats import Talk
from redoubt.history import still_applied, taken_back
from redoubt.injection import strip_controls_value
from redoubt.loop import Became
from redoubt.screens import open_screen

MAX_TURNS = 50
NEXT = 3  # questions under an answer
NOT_KEPT = "This could not be saved. It is gone once you leave this chat, or Redoubt stops."

routes = APIRouter()


def _apps(here: Server) -> dict[str, Other]:
    """Every app here that has something for a chat, by name."""
    found: dict[str, Other] = {}
    for one in here.beside:
        if one.pack is not None and one.no_app is None:
            pack = one.pack()
            if pack.chat is not None:
                found[pack.name] = Other(pack, one.surface.called)
    return found


def _others(apps: dict[str, Other], put_to: str) -> dict[str, Other]:
    """Those that a question to this app can look in besides."""
    return {name: one for name, one in apps.items() if name != put_to}


def _undo(apps: dict[str, Other], turn: Turn) -> Undo | None:
    """How a change is taken back in the app that this turn was put to."""
    return None if (one := apps.get(turn.app)) is None else one.part.undo


def _became(conn: Connection, here: Server, change: UUID, member: UUID, way: Undo | None) -> Became:
    """What a person did with a change that no longer waits."""
    if saved_changes(conn, here.services.kinds, change, member) is None:
        return "not saved"
    return "undone" if way is not None and taken_back(conn, change, way.by) else "saved"


@routes.get("/api/chat")
def conversation(here: Here, request: Request) -> dict[str, Any]:
    """The page asks again and again while it waits."""
    if here.services.pack is None or here.services.no_app is not None:
        raise HTTPException(404, "there is no app to chat about")
    working = here.looking.now().state == "working"  # first: a turn that ends now has ended below
    with here.database() as conn:
        member = here.member_of(conn, request)
        talk = _open(conn, here, member.id)
        # As they are now. One that goes on meanwhile could propose a change after the look at what
        # waits below, and then it would be said that the person had turned that down.
        turns = [copy(turn) for turn in talk.turns]
        kinds = here.services.kinds
        proposed = any(turn.proposal is not None for turn in turns)
        waiting = {p.id: p for p in list_pending(conn, kinds, member.id)} if proposed else {}
        pack = here.services.pack()
        part = pack.chat
        apps = _apps(here)
        decided = {
            turn.proposal: _became(conn, here, turn.proposal, member.id, _undo(apps, turn))
            for turn in turns
            if turn.proposal is not None and turn.proposal not in waiting
        }
        undo = {
            turn.proposal: {"form": way.form, "change": str(turn.proposal)}
            for turn in turns
            if turn.proposal is not None
            and decided.get(turn.proposal) == "saved"
            and member.role == "owner"
            and (way := _undo(apps, turn)) is not None
            and still_applied(conn, turn.proposal, way.kinds, way.by)
        }
    parts = {name: one.part for name, one in apps.items()}
    asked = {turn.asked.casefold() for turn in turns}
    shown: list[dict[str, Any]] = []
    for turn in turns:
        led = leads(turn, parts) if turn.ended and turn.answer else []
        pages = {(app, lead.screen, lead.pick): lead.button for app, lead in led}
        questions = {text: None for _, lead in led for text in lead.ask}
        lost = not turn.ended and not working
        change = None if turn.proposal is None else waiting.get(turn.proposal)
        shown.append(
            {
                "asked": turn.asked,
                "app": {"name": turn.app, "called": _called(apps, turn.app)},
                "about": turn.about,
                "at": turn.at.isoformat(),
                "steps": [step_json(step) for step in [*turn.steps]],
                "answer": turn.answer,
                "change": None if change is None else proposal_json(change),
                "decided": None
                if change is not None
                else None
                if turn.proposal is None
                else decided.get(turn.proposal),
                "undo": None if turn.proposal is None else undo.get(turn.proposal),
                "was": turn.change,
                "problem": "It could not finish." if lost else turn.problem,
                "notices": list(turn.notices),
                "opens": [
                    {
                        "app": {"name": app, "called": _called(apps, app)},
                        "screen": screen,
                        "pick": pick,
                        "button": button,
                    }
                    for (app, screen, pick), button in pages.items()
                ],
                "next": [text for text in questions if text.casefold() not in asked][:NEXT],
                "run_id": None if turn.run_id is None else str(turn.run_id),
                "working": not turn.ended and not lost,
            }
        )
    return strip_controls_value(
        {
            "id": str(talk.id),
            "turns": shown,
            "busy": working,
            "no_model": here.services.no_model(),
            "model_fix": here.services.model_fix(),
            "examples": [] if part is None else list(part.examples),
            "app": pack.name,
            "others": [
                {"name": name, "called": one.called}
                for name, one in _others(apps, pack.name).items()
            ],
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
        talk = _open(conn, here, member.id)
    pack, provider = here.services.pack, here.to_look()
    apps = _apps(here)
    part = None if pack is None or here.services.no_app is not None else pack().chat
    if pack is None or part is None:
        raise HTTPException(409, "this app has nothing to chat about")
    if provider is None:
        raise HTTPException(409, "there is no model on this computer to answer")
    if body.chat not in (None, talk.id):
        raise HTTPException(
            409, "another chat was opened since, and is here now. This was not sent"
        )
    turns = talk.turns
    if len(turns) >= MAX_TURNS:
        raise HTTPException(409, "this chat is long enough; start a new one")
    put_to = pack().name
    known = _others(apps, put_to)
    if any(name not in known for name in body.others):
        raise HTTPException(409, "one of those apps is not here, or has nothing to chat about")
    about = None if body.about is None else _about(here, body.about, request)
    turn, before = Turn(body.text.strip(), app=put_to), [*turns]
    undo = {one.proposal: _undo(apps, one) for one in before if one.proposal is not None}
    if about is not None:
        turn.about = about.label

    def work(watch: Callable[[int, int], bool]) -> str:
        try:
            with here.database() as conn:

                def became(proposal: UUID) -> Became:
                    waiting = list_pending(conn, here.services.kinds, member.id)
                    if any(one.id == proposal for one in waiting):
                        return "awaiting_approval"
                    return _became(conn, here, proposal, member.id, undo.get(proposal))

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
                    about=about,
                    others=[known[name] for name in dict.fromkeys(body.others)],
                )
        except Exception as error:  # nobody else hears of it, and its words can quote anything
            here.log.failed("POST /api/chat", f"unexpected {type(error).__name__}")
            turn.problem = "It could not finish. The terminal and the trace say more."
        try:
            with here.database() as conn:
                waiting = list_pending(conn, here.services.kinds, member.id)
                for one in waiting:
                    if one.id == turn.proposal:
                        turn.change = ": ".join(value for _, value in one.summary[:2])
                chats.keep(conn, member.id, talk.id, turn, begins=not talk.kept)
                talk.kept = True
        except Exception as error:
            here.log.failed("POST /api/chat", f"could not keep a turn: {type(error).__name__}")
            turn.notices = [*turn.notices, NOT_KEPT]
        turn.ended = True
        return ""

    def begin() -> None:
        turns.append(turn)
        here.looking.chatting = member.id

    if not here.looking.start(work, begin):
        raise HTTPException(409, "the model is still busy with another question; try again soon")
    return {"started": True}


@routes.post("/api/chat/stop")
def stop(here: Here, body: Body, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        member = here.member_of(conn, request)
    turns = [] if (talk := here.chats.get(member.id)) is None else talk.turns
    if not here.looking.stop(
        lambda: here.looking.chatting == member.id and bool(turns) and not turns[-1].ended
    ):
        raise HTTPException(403, "only the person who asked may stop it")
    return {"stopping": True}


@routes.post("/api/chat/new")
def start_again(here: Here, body: Body, request: Request) -> dict[str, Any]:
    """Begin another conversation. This one is in the list."""
    with here.database() as conn:
        member = here.member_of(conn, request)
    _not_while_it_works(here, member.id)
    here.chats[member.id] = Talk()
    return {"done": True}


@routes.get("/api/chats")
def earlier(
    here: Here,
    request: Request,
    most: Annotated[int, Query(ge=1, le=100_000)] = chats.LISTED,
) -> dict[str, Any]:
    with here.database() as conn:
        member = here.member_of(conn, request)
        found = chats.kept(conn, member.id, most)
        total = chats.how_many(conn, member.id)
    apps = _apps(here)
    return strip_controls_value(
        {
            "chats": [
                {
                    "id": str(one.id),
                    "asked": one.asked,
                    "at": one.at.isoformat(),
                    "apps": [_called(apps, app) for app in one.apps],
                }
                for one in found
            ],
            "total": total,
        }
    )


@routes.post("/api/chat/open")
def go_back_to(here: Here, body: OneChatBody, request: Request) -> dict[str, Any]:
    with here.database() as conn:
        member = here.member_of(conn, request)
        _not_while_it_works(here, member.id)
        talk = chats.read(conn, member.id, body.id)
    if talk is None:
        raise HTTPException(404, "that chat is not here any more")
    here.chats[member.id] = talk
    return {"done": True}


@routes.post("/api/chat/delete")
def delete(here: Here, body: DeleteChatBody, request: Request) -> dict[str, Any]:
    """The text is gone at once. What it saved stays, and what it proposed still waits in Review."""
    with here.database() as conn:
        member = here.member_of(conn, request)
        _not_while_it_works(here, member.id)
        gone = chats.delete(conn, member.id, body.id)
    talk = here.chats.get(member.id)
    if talk is not None and body.id in (None, talk.id):
        here.chats[member.id] = Talk()
    return {"deleted": gone}


def _about(here: Server, body: AboutBody, request: Request) -> About:
    """The browser names a page and a row. What stands there is what this member may see now."""
    screen, pack, caller = screen_for(here, body.screen, body.pick, request)
    letter = is_letter(here, body.screen, body.pick)
    shown = open_screen(screen, pack, here.services.trace_root, caller=caller, letter=letter)
    if shown["view"] is None:
        raise HTTPException(409, "that page can't be read right now, so I didn't ask about it")
    if body.row is None:
        letter = here.surface.letter
        front = letter is not None and letter.name == screen.name  # which the menu calls this
        return about_page("Overview" if front else shown["title"], shown["view"])
    found = about_row(shown["title"], shown["view"], body.row)
    if found is None:
        raise HTTPException(409, "that row is not on the page any more")
    return found


def _called(apps: dict[str, Other], name: str) -> str:
    """What people call it. One that isn't here any more has only the name it was kept with."""
    return apps[name].called if name in apps else name.replace("_", " ")


def _open(conn: Connection, here: Server, member: UUID) -> Talk:
    """What this member has open. After a start of the server it is what they said last. Not one
    that was deleted elsewhere, as `redoubt app remove` does while the server runs."""
    if (talk := here.chats.get(member)) is not None:
        if not talk.kept or chats.is_kept(conn, member, talk.id):
            return talk
        here.chats.pop(member, None)
    last = next(iter(chats.kept(conn, member, 1)), None)
    talk = None if last is None else chats.read(conn, member, last.id)
    return here.chats.setdefault(member, talk or Talk())  # the first one, if two tabs ask at once


def _not_while_it_works(here: Server, member: UUID) -> None:
    """The turn is kept when it ends, and would come back into a chat that was deleted."""
    mine = here.looking.chatting == member
    if mine and here.looking.now().state == "working":
        raise HTTPException(409, "stop the answer first")
