"""The one change that the agent can propose: a reminder, once a person approves it."""

from collections.abc import Sequence
from datetime import date

import psycopg
from psycopg.rows import TupleRow
from pydantic import BaseModel, ConfigDict

from home_maintenance.house import day
from redoubt.app import ApplyContext, ApplyError, Change, ProposalKind

Connection = psycopg.Connection[TupleRow]


class Remind(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: int
    remind_on: date


def _describe(conn: Connection, payload: Remind) -> Sequence[tuple[str, str]]:
    """What the card says, from the data as it is now."""
    row = conn.execute(
        "select i.name, j.name from job j join item i on i.id = j.item_id where j.id = %s",
        (payload.job_id,),
    ).fetchone()
    item, job = row or ("not in the log any more", "not in the log any more")
    return [("Item", item), ("Work", job), ("Day", day(payload.remind_on))]


def _apply(conn: Connection, context: ApplyContext, payload: Remind) -> Sequence[Change]:
    row = conn.execute(
        "insert into reminder (id, job_id, remind_on, made_at)"
        " select %s, id, %s, clock_timestamp() from job where id = %s"
        " on conflict do nothing returning id",
        (context.proposal_id, payload.remind_on, payload.job_id),
    ).fetchone()
    if row is None:
        raise ApplyError("there is already a reminder for this work on that day, or no such work")
    return [Change("reminder", str(row[0]), None, payload.model_dump(mode="json"))]


REMIND = ProposalKind("remind", Remind, "household", _apply, _describe)
KINDS = {REMIND.name: REMIND}
