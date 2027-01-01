"""The conversations that a member had in the chat, kept until they delete them.

They are private, like a member's notes: row-level security keeps one member's from another's, so
every transaction here says who is acting (`as_member`). There is one list for all apps. See
docs/adr/0162-chats-are-kept.md and 0173-one-chat-for-all-apps.md.
"""

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import TupleRow
from psycopg.types.json import Jsonb
from pydantic import TypeAdapter

from redoubt.chat import Step, Turn
from redoubt.injection import strip_controls, strip_controls_value
from redoubt.members import THE_MEMBER, as_member
from redoubt.messages import Message
from redoubt.tools import Table

Connection = psycopg.Connection[TupleRow]
LISTED = 200  # at first. The page asks for more
_MESSAGES: TypeAdapter[list[Message]] = TypeAdapter(list[Message])


@dataclass
class Talk:
    """A conversation that is open on the page. Its turns are kept as each one ends."""

    id: UUID = field(default_factory=uuid4)
    turns: list[Turn] = field(default_factory=lambda: [])
    kept: bool = False  # in the database, so that it is gone for good once it isn't there


@dataclass(frozen=True)
class Kept:
    """One in the list. Its name is the first thing that was asked in it."""

    id: UUID
    asked: str
    at: datetime  # of its last turn
    apps: Sequence[str]  # those that its questions were put to, in order of name


def keep(conn: Connection, member: UUID, talk: UUID, turn: Turn, begins: bool = True) -> None:
    """Add a turn that has ended. `begins`: the conversation isn't kept yet. One that was kept and
    is gone by now was deleted, also with an app that it used, so nothing brings it back."""
    came = {
        "app": turn.app,
        "about": turn.about,
        "steps": [asdict(step) for step in turn.steps],
        "answer": turn.answer,
        "proposal": turn.proposal,
        "change": turn.change,
        "problem": turn.problem,
        "notices": list(turn.notices),
        "run_id": turn.run_id,
        "messages": [one.model_dump(mode="json") for one in turn.messages],
    }
    # As text and back: a row can hold a day or an amount, and Postgres takes no NUL.
    plain = strip_controls_value(json.loads(json.dumps(came, default=str)))
    with conn.transaction():
        as_member(conn, member, THE_MEMBER)
        if begins:
            conn.execute(
                "insert into chat (id, membership_id, app) values (%s, %s, %s)"
                " on conflict do nothing",
                (talk, member, turn.app),
            )
        conn.execute(
            "insert into chat_turn (chat_id, membership_id, at, asked, came)"
            " values (%s, %s, %s, %s, %s)",
            (talk, member, turn.at, strip_controls(turn.asked), Jsonb(plain)),
        )


def kept(conn: Connection, member: UUID, most: int = LISTED) -> Sequence[Kept]:
    """The member's conversations, the latest first. `how_many` has the total."""
    with conn.transaction():
        as_member(conn, member, THE_MEMBER)
        rows = conn.execute(
            "select c.id, (array_agg(t.asked order by t.id))[1], max(t.at),"
            " array_agg(distinct coalesce(t.came->>'app', c.app))"
            " from chat c join chat_turn t on t.chat_id = c.id"
            " group by c.id order by max(t.at) desc, c.id limit %s",
            (most,),
        ).fetchall()
    return [Kept(*row) for row in rows]


def how_many(conn: Connection, member: UUID) -> int:
    with conn.transaction():
        as_member(conn, member, THE_MEMBER)
        row = conn.execute("select count(*) from chat").fetchone()
    return 0 if row is None else row[0]


def is_kept(conn: Connection, member: UUID, id: UUID) -> bool:
    with conn.transaction():
        as_member(conn, member, THE_MEMBER)
        return conn.execute("select 1 from chat where id = %s", (id,)).fetchone() is not None


def read(conn: Connection, member: UUID, id: UUID) -> Talk | None:
    """The whole conversation, or None if this member has none like it."""
    with conn.transaction():
        as_member(conn, member, THE_MEMBER)
        rows = conn.execute(
            "select t.asked, t.at, t.came, c.app from chat_turn t join chat c on c.id = t.chat_id"
            " where c.id = %s order by t.id",
            (id,),
        ).fetchall()
    return Talk(id, [_turn(*row) for row in rows], kept=True) if rows else None


def delete(conn: Connection, member: UUID, id: UUID | None) -> int:
    """Delete one, or all of this member's. Returns how many are gone."""
    with conn.transaction():
        as_member(conn, member, THE_MEMBER)
        return conn.execute("delete from chat where %s::uuid is null or id = %s", (id, id)).rowcount


def _turn(asked: str, at: datetime, came: dict[str, Any], began: str) -> Turn:
    """`began`: the app that the conversation began in."""

    def step(one: dict[str, Any]) -> Step:
        found = one.pop("table")
        if found is None:
            return Step(**one)
        rows = tuple(tuple(row) for row in found["rows"])
        return Step(**one, table=Table(tuple(found["columns"]), rows))

    proposal, run_id = came["proposal"], came["run_id"]
    return Turn(
        asked=asked,
        at=at,
        app=came.get("app", began),  # from before a chat could go on in another app
        about=came.get("about", ""),  # none in a chat from before this
        steps=[step(one) for one in came["steps"]],
        answer=came["answer"],
        proposal=None if proposal is None else UUID(proposal),
        change=came["change"],
        problem=came["problem"],
        notices=came["notices"],
        run_id=None if run_id is None else UUID(run_id),
        ended=True,
        messages=_MESSAGES.validate_python(came["messages"]),
    )
