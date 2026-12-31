"""The one change that the agent can propose: a reminder, once a person approves it."""

from collections.abc import Sequence
from datetime import date

import psycopg
from psycopg.errors import ForeignKeyViolation
from psycopg.rows import TupleRow
from pydantic import BaseModel, ConfigDict, model_validator

from home_maintenance.house import day
from redoubt.app import ApplyContext, ApplyError, Change, ProposalKind

Connection = psycopg.Connection[TupleRow]


class Remind(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: int | None = None
    repair_id: int | None = None
    remind_on: date

    @model_validator(mode="after")
    def _for_one(self) -> "Remind":
        if (self.job_id is None) == (self.repair_id is None):
            raise ValueError("a reminder is for one job or one repair")
        return self


def _describe(conn: Connection, payload: Remind) -> Sequence[tuple[str, str]]:
    """What the card says, from the data as it is now."""
    row = conn.execute(
        "select i.name, w.name from (select item_id, name from job where id = %s"
        " union all select item_id, name from repair where id = %s) w"
        " join item i on i.id = w.item_id",
        (payload.job_id, payload.repair_id),
    ).fetchone()
    item, job = row or ("not in the log any more", "not in the log any more")
    return [("Item", item), ("Work", job), ("Day", day(payload.remind_on))]


def _apply(conn: Connection, context: ApplyContext, payload: Remind) -> Sequence[Change]:
    insert = (
        "insert into reminder (id, job_id, repair_id, remind_on, made_at)"
        " select %(id)s, w.job, w.repair, %(on)s, clock_timestamp()"
        " from (select id as job, null::int as repair from job where id = %(job)s"
        " union all select null, id from repair where id = %(repair)s and not fixed) w"
        " on conflict do nothing returning id"
    )
    values = {
        "id": context.proposal_id,
        "on": payload.remind_on,
        "job": payload.job_id,
        "repair": payload.repair_id,
    }
    try:
        with conn.transaction():
            row = conn.execute(insert, values).fetchone()
    except ForeignKeyViolation:  # the repair was removed at this very moment
        row = None
    if row is None:
        raise ApplyError(
            "there is already a reminder for this work on that day, or it is fixed or gone"
        )
    return [Change("reminder", str(row[0]), None, payload.model_dump(mode="json"))]


REMIND = ProposalKind("remind", Remind, "household", _apply, _describe)
KINDS = {REMIND.name: REMIND}
