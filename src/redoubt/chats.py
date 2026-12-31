"""The conversations that a member had in the chat, kept until they delete them.

They are private, like a member's notes: row-level security keeps one member's from another's, so
every transaction here says who is acting (`as_member`). See docs/adr/0162-chats-are-kept.md.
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


@dataclass(frozen=True)
class Kept:
    """One in the list. Its name is the first thing that was asked in it."""

    id: UUID
    asked: str
    at: datetime  # of its last turn


def keep(conn: Connection, member: UUID, app: str, talk: UUID, turn: Turn) -> None:
    """Add a turn that has ended. The first one begins the conversation."""
    came = {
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
        conn.execute(
            "insert into chat (id, membership_id, app) values (%s, %s, %s) on conflict do nothing",
            (talk, member, app),
        )
        conn.execute(
            "insert into chat_turn (chat_id, membership_id, at, asked, came)"
            " values (%s, %s, %s, %s, %s)",
            (talk, member, turn.at, strip_controls(turn.asked), Jsonb(plain)),
        )


def kept(conn: Connection, member: UUID, app: str, most: int = LISTED) -> Sequence[Kept]:
    """The member's conversations about this app, the latest first. `how_many` has the total."""
    with conn.transaction():
        as_member(conn, member, THE_MEMBER)
        rows = conn.execute(
            "select c.id, (array_agg(t.asked order by t.id))[1], max(t.at)"
            " from chat c join chat_turn t on t.chat_id = c.id where c.app = %s"
            " group by c.id order by max(t.at) desc, c.id limit %s",
            (app, most),
        ).fetchall()
    return [Kept(*row) for row in rows]


def how_many(conn: Connection, member: UUID, app: str) -> int:
    with conn.transaction():
        as_member(conn, member, THE_MEMBER)
        row = conn.execute("select count(*) from chat where app = %s", (app,)).fetchone()
    return 0 if row is None else row[0]


def read(conn: Connection, member: UUID, app: str, id: UUID) -> Talk | None:
    """The whole conversation, or None if this member has none like it."""
    with conn.transaction():
        as_member(conn, member, THE_MEMBER)
        rows = conn.execute(
            "select t.asked, t.at, t.came from chat_turn t join chat c on c.id = t.chat_id"
            " where c.id = %s and c.app = %s order by t.id",
            (id, app),
        ).fetchall()
    return Talk(id, [_turn(*row) for row in rows]) if rows else None


def delete(conn: Connection, member: UUID, app: str, id: UUID | None) -> int:
    """Delete one, or all of this member's about this app. Returns how many are gone."""
    with conn.transaction():
        as_member(conn, member, THE_MEMBER)
        return conn.execute(
            "delete from chat where app = %s and (%s::uuid is null or id = %s)", (app, id, id)
        ).rowcount


def _turn(asked: str, at: datetime, came: dict[str, Any]) -> Turn:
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
