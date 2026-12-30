"""What the server sends, as JSON. Every text is stripped of control characters."""

from dataclasses import asdict
from typing import Any, Literal

from fastapi.responses import JSONResponse

from redoubt.approvals import Outcome, PendingProposal
from redoubt.ask import ReadingResult
from redoubt.injection import strip_controls, strip_controls_value
from redoubt.members import Member
from redoubt.memory import Entry
from redoubt.reading import Reader, retold
from redoubt.surface import LastSigned

# What the page says at the top until it is over, and not only beside what was pressed. "database":
# nothing was done. "unsure": it may have been saved.
Trouble = Literal["database", "unsure"]


def error_reply(status: int, message: str, trouble: Trouble | None = None) -> JSONResponse:
    body = {"error": strip_controls(message)}
    if trouble is not None:
        body["trouble"] = trouble
    return JSONResponse(body, status_code=status)


def outcome_reply(outcome: Outcome, **extra: Any) -> JSONResponse:
    status = {"done": 200, "already": 200, "refused": 403, "failed": 409}[outcome.status]
    message = strip_controls(outcome.message)
    body = {"status": outcome.status, "message": message, "changes": outcome.changes, **extra}
    if outcome.change is not None and outcome.status == "done":
        body["change"] = str(outcome.change)  # for the way back
    if status != 200:
        body["error"] = message
        if outcome.unsure:
            body["trouble"] = "unsure"
    return JSONResponse(body, status_code=status)


def last_json(last: LastSigned | None) -> dict[str, Any]:
    if last is None:
        return {"last": None}
    at, by = last.at.isoformat(), strip_controls(last.by)
    return {"last": {"id": str(last.id), "at": at, "by": by, "changes": last.changes}}


def member_json(member: Member) -> dict[str, str]:
    return {"id": str(member.id), "name": strip_controls(member.name), "role": member.role}


def entry_json(entry: Entry) -> dict[str, Any]:
    expires = None if entry.expires_at is None else entry.expires_at.isoformat()
    changed = {"id": str(entry.id), "created_at": entry.created_at.isoformat()}
    return {**asdict(entry), **changed, "expires_at": expires}


def proposal_json(proposal: PendingProposal) -> dict[str, Any]:
    return strip_controls_value(
        {
            "id": str(proposal.id),
            "kind": proposal.kind,
            "payload": proposal.payload,
            "summary": [list(line) for line in proposal.summary],
            "reason": proposal.reason,
            "by_model": proposal.by_model,
            "personal": proposal.personal,
            "source": proposal.source,
            "proposed_by": proposal.proposed_by,
            "affected_rows": proposal.affected_rows,
            "expires_at": proposal.expires_at.isoformat(),
        }
    )


def answer_json(outcome: ReadingResult, reader: Reader) -> dict[str, Any]:
    reading, result, help_text = outcome.reading, outcome.result, reader.fields()
    table = None if result is None else result.table
    return strip_controls_value(
        {
            "run_id": str(outcome.run_id),
            "error": outcome.error,
            "fields": []
            if reading is None
            else [
                {
                    "name": field.name,
                    "value": field.value,
                    "source": field.source,
                    "help": help_text.get(field.name, ""),
                }
                for field in reading.fields
            ],
            "missing": [] if reading is None else list(reading.missing),
            "sql": None if reading is None else reading.sql,
            "table": None
            if table is None
            else {"columns": list(table.columns), "rows": retold(table, reader)},
            "truncated": result is not None and result.truncated,
        }
    )
