"""The changes that the garden app proposes, and how each is applied once a person approves it."""

from collections.abc import Sequence
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import TupleRow
from pydantic import BaseModel, ConfigDict, Field

from redoubt.app import (
    ApplyContext,
    ApplyError,
    Change,
    MemoryType,
    ProposalKind,
    Signable,
    TakenBackBy,
    changes_of,
    memory_kind,
    signature,
    still_applied,
    together,
)

Connection = psycopg.Connection[TupleRow]

MEMORY_TYPES = (
    MemoryType("preference", shareable=True, retention_days=365),
    MemoryType("alias", shareable=True, label="Another name"),
    MemoryType("decision", retention_days=180),
)


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AddCrops(Payload):
    names: list[str] = Field(min_length=1)


class Filed(Payload):
    harvest: UUID
    was: str | None  # the crop that the person saw
    crop: str


class FileHarvests(Payload):
    items: list[Filed] = Field(min_length=1)


class AddHint(Payload):
    crop: str
    word: str


class TakeBack(Payload):
    change: UUID


def crop_id(conn: Connection, name: str) -> int:
    row = conn.execute("select id from crop where name = %s", (name,)).fetchone()
    if row is None:
        raise ApplyError(f"there is no crop named {name}")
    return row[0]


def _add_crops(conn: Connection, _: ApplyContext, payload: AddCrops) -> Sequence[Change]:
    changes: list[Change] = []
    for name in payload.names:
        row = conn.execute(
            "insert into crop (name) values (%s) on conflict do nothing returning id", (name,)
        ).fetchone()
        if row is None:
            raise ApplyError(f"there is already a crop named {name}")
        changes.append(Change("crop", str(row[0]), None, {"name": name}))
    return changes


def _file(conn: Connection, _: ApplyContext, payload: FileHarvests) -> Sequence[Change]:
    changes: list[Change] = []
    for item in payload.items:
        crop = crop_id(conn, item.crop)
        done = conn.execute(
            "update harvest set crop_id = %s where id = %s and crop_id is not distinct from"
            " (select id from crop where name = %s)",
            (crop, item.harvest, item.was),
        )
        if done.rowcount != 1:
            raise ApplyError("this harvest was given another crop since")
        before, after = {"crop": item.was}, {"crop": item.crop}
        changes.append(Change("harvest", str(item.harvest), before, after))
    return changes


def _add_hint(conn: Connection, _: ApplyContext, payload: AddHint) -> Sequence[Change]:
    crop = crop_id(conn, payload.crop)
    conn.execute("update crop set hint = %s where id = %s", (payload.word, crop))
    return [Change("crop", str(crop), None, {"hint": payload.word})]


def _describe_hint(_: Connection, payload: AddHint) -> Sequence[tuple[str, str]]:
    return [("Remember", f"{payload.word} means {payload.crop}")]


CROPS_TAKEN_BACK = TakenBackBy("remove_crops", "change")
SIGNED_TAKEN_BACK = TakenBackBy("take_back", "change")


def _remove_crops(conn: Connection, _: ApplyContext, payload: TakeBack) -> Sequence[Change]:
    if not still_applied(conn, payload.change, ["add_crops"], CROPS_TAKEN_BACK, hold=True):
        raise ApplyError("that was taken back already")
    added = changes_of(conn, payload.change)
    for change in added:
        conn.execute("delete from crop where id = %s", (int(change.row_id),))
    return [Change(change.table, change.row_id, change.after, None) for change in added]


def _take_back(conn: Connection, _: ApplyContext, payload: TakeBack) -> Sequence[Change]:
    if not still_applied(
        conn, payload.change, ["sign", "file_harvests"], SIGNED_TAKEN_BACK, hold=True
    ):
        raise ApplyError("that was taken back already")
    signed = changes_of(conn, payload.change)
    for change in signed:
        was = (change.before or {}).get("crop")
        conn.execute(
            "update harvest set crop_id = (select id from crop where name = %s) where id = %s",
            (was, change.row_id),
        )
    return [Change(change.table, change.row_id, change.after, change.before) for change in signed]


def _notes(conn: Connection, payload: FileHarvests) -> str:
    ids = [item.harvest for item in payload.items]
    rows = conn.execute("select note from harvest where id = any(%s) order by note", (ids,))
    return ", ".join(row[0] for row in rows)


def _by_a_rule(conn: Connection, payload: FileHarvests) -> None:
    """The name or the hint of its crop is in the note, and a person gave the crop both."""
    for item in payload.items:
        row = conn.execute(
            "select 1 from crop_guess g join crop c on c.id = g.crop_id"
            " where g.harvest_id = %s and c.name = %s and g.source = 'rule'",
            (item.harvest, item.crop),
        ).fetchone()
        if row is None:
            raise ApplyError("nobody has decided this before")


ADD_CROPS = ProposalKind("add_crops", AddCrops, "household", _add_crops)
FILE = ProposalKind("file_harvests", FileHarvests, "household", _file)
ADD_HINT = ProposalKind("add_hint", AddHint, "household", _add_hint, _describe_hint)

KINDS: dict[str, ProposalKind[Any]] = {
    kind.name: kind
    for kind in (
        memory_kind(MEMORY_TYPES),
        ADD_CROPS,
        FILE,
        ADD_HINT,
        together("file_and_add_hint", [FILE, ADD_HINT]),
        ProposalKind("remove_crops", TakeBack, "household", _remove_crops),
        signature("sign", [Signable(FILE, _notes, _by_a_rule)]),
        ProposalKind("take_back", TakeBack, "household", _take_back),
    )
}
