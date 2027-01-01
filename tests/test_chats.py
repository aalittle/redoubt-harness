"""Kept chats: whose they are, what comes back, and that a deleted one is gone (ADR 0162).

Real database and real roles, as in test_memory.py."""

import zipfile
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_memory import World
from test_memory import world as world

from redoubt import chats
from redoubt.chat import Step, Turn
from redoubt.db.backup import LEFT_OUT, save_backup
from redoubt.members import THE_MEMBER, as_member
from redoubt.messages import (
    AssistantMessage,
    Document,
    DocumentContent,
    TextContent,
    ToolMessage,
    UserMessage,
)
from redoubt.tools import Table

APP = "garden"
SECRET = "Marigold Clinic"


def turn(asked: str = f"What did the {SECRET} cost?") -> Turn:
    return Turn(
        asked,
        steps=[
            Step("skill", "costs"),
            Step("query", "visits", "SELECT 1", Table(("who", "cost"), ((SECRET, None),)), True),
        ],
        answer=f"The {SECRET}\x00 cost 40.",
        proposal=uuid4(),
        change="Cost: 40",
        notices=["One."],
        run_id=uuid4(),
        ended=True,
        messages=[
            UserMessage(content=asked),
            ToolMessage(
                tool_call_id="a", content=[DocumentContent(document=Document(data={"n": 1.5}))]
            ),
            AssistantMessage(content=[TextContent(text=SECRET)]),
        ],
    )


def test_a_chat_comes_back_as_it_was(world: World) -> None:
    ann, talk = world.id("ann"), uuid4()
    first, second = turn(), turn("And the year before?")
    chats.keep(world.conn, ann, APP, talk, first)
    chats.keep(world.conn, ann, APP, talk, second)
    back = chats.read(world.conn, ann, APP, talk)
    assert back is not None and back.id == talk
    first.answer = second.answer = f"The {SECRET} cost 40."  # Postgres can't store NUL
    assert back.turns == [first, second]
    (listed,) = chats.kept(world.conn, ann, APP)
    assert (listed.id, listed.asked, listed.at) == (talk, first.asked, second.at)


def test_no_other_member_can_read_go_on_with_or_delete_it(world: World) -> None:
    """The functions all say who acts. What holds without them is row-level security, so this also
    asks the tables, as the login that the server uses."""
    ann, bo, talk = world.id("ann"), world.id("bo"), uuid4()
    chats.keep(world.conn, ann, APP, talk, turn())
    assert chats.kept(world.conn, bo, APP) == []
    assert chats.read(world.conn, bo, APP, talk) is None
    assert chats.delete(world.conn, bo, APP, talk) == chats.delete(world.conn, bo, APP, None) == 0
    with pytest.raises(psycopg.Error):  # no turn of theirs gets into it
        chats.keep(world.conn, bo, APP, talk, turn("Mine"))
    for table in ("chat", "chat_turn"):
        count = f"select count(*) from {table}".encode()
        assert world.conn.execute(count).fetchone() == (0,)  # nobody said who they are
        with world.conn.transaction():
            as_member(world.conn, bo, THE_MEMBER)
            assert world.conn.execute(count).fetchone() == (0,)
            assert world.conn.execute(f"delete from {table}".encode()).rowcount == 0
        assert world.one(f"select count(*) from {table}") == 1
    with world.conn.transaction(), pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_member(world.conn, bo, THE_MEMBER)
        world.conn.execute(
            "insert into chat (id, membership_id, app) values (%s, %s, %s)", (uuid4(), ann, APP)
        )


def test_what_was_said_cannot_be_rewritten(world: World) -> None:
    ann = world.id("ann")
    chats.keep(world.conn, ann, APP, uuid4(), turn())
    with world.conn.transaction(), pytest.raises(psycopg.errors.InsufficientPrivilege):
        as_member(world.conn, ann, THE_MEMBER)
        world.conn.execute("update chat_turn set came = %s", (Jsonb({}),))


def test_a_deleted_chat_is_in_no_table(world: World) -> None:
    ann, bo = world.id("ann"), world.id("bo")
    one, two, other = uuid4(), uuid4(), uuid4()
    for talk in (one, two):
        chats.keep(world.conn, ann, APP, talk, turn())
    chats.keep(world.conn, ann, "another", other, turn("Of another app"))
    chats.keep(world.conn, bo, APP, uuid4(), turn("Something else"))
    assert SECRET.casefold() in world.dump()
    assert chats.delete(world.conn, ann, APP, one) == 1
    assert [each.id for each in chats.kept(world.conn, ann, APP)] == [two]
    assert chats.delete(world.conn, ann, APP, None) == 1
    assert world.one("select count(*) from chat") == 2  # the other app's, and the other member's
    assert len(chats.kept(world.conn, bo, APP)) == len(chats.kept(world.conn, ann, "another")) == 1
    chats.delete(world.conn, ann, "another", None)
    chats.delete(world.conn, bo, APP, None)
    assert SECRET.casefold() not in world.dump()
    assert world.one("select count(*) from chat_turn") == 0


def test_a_backup_holds_no_chat(world: World, tmp_path: Path) -> None:
    chats.keep(world.conn, world.id("ann"), APP, uuid4(), turn())
    assert {"chat", "chat_turn"} <= {*LEFT_OUT}
    with zipfile.ZipFile(save_backup(world.conn, tmp_path / "backups")) as file:
        text = b"".join(file.read(name) for name in file.namelist())
    assert SECRET.encode() not in text


def test_an_id_that_is_no_chat(world: World) -> None:
    assert chats.read(world.conn, world.id("ann"), APP, UUID(int=0)) is None
    assert chats.delete(world.conn, world.id("ann"), APP, UUID(int=0)) == 0
