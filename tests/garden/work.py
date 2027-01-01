"""What the garden app does outside a question, each with a trace of its own."""

from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg

from garden.kinds import KINDS, Connection
from redoubt.app import (
    HARNESS_VERSION,
    LOST_WHILE_SAVING,
    NO_MEMBER,
    NO_SESSION,
    Blocked,
    Caller,
    Member,
    ModelProvider,
    Notice,
    Outcome,
    PackSpec,
    ProposalError,
    RunEnd,
    RunResult,
    RunStart,
    TraceError,
    TraceWriter,
    already_saved,
    approve,
    create_proposal,
    database_errors_traced,
    describe,
    is_lost,
    run_question,
    trace_path,
)
from redoubt.app.screens import SurfaceError


def _open(root: Path) -> TraceWriter:
    trace_id = uuid4()
    return TraceWriter(trace_path(root, trace_id, datetime.now(UTC).date()), trace_id)


def job[T](root: Path, by: UUID | None, what: str, work: Callable[[], tuple[T, str]]) -> T:
    """Do `work`, which saves something and says what it saved, as a run that can be opened."""
    with _open(root) as trace:
        trace.emit(
            RunStart,
            session_id=NO_SESSION,
            membership_id=NO_MEMBER if by is None else by,
            role="owner",
            surface="web",
            agent="gardener",
            pack="garden",
            user_input=what,
            harness_version=HARNESS_VERSION,
            eval_mode=False,
            kind="job",
        )

        def ended(stop_reason: str, error: str | None = None) -> None:
            nothing = dict.fromkeys(("steps", "tool_calls", "tokens_in", "tokens_out"), 0)
            fields: dict[str, Any] = {"answer": None, "latency_ms": 0, **nothing}
            trace.emit(RunEnd, stop_reason=stop_reason, error=error, **fields)

        try:
            with database_errors_traced(trace, what):
                result, said = work()
        except psycopg.Error as error:
            with suppress(TraceError):  # the database error is the one to report
                ended("error", LOST_WHILE_SAVING if is_lost(error) else describe(error))
            raise
        except SurfaceError:
            trace.emit(Blocked, what="import", detail=f"{what} refused", by=by)
            ended("refused", "it was refused")
            raise
        with already_saved():
            trace.emit(Notice, text=said)
            ended("done")
    return result


def ask_for(
    conn: Connection,
    member: Member,
    root: Path,
    kind: str,
    payload: Mapping[str, Any],
    changes: int,
    proposal_id: UUID | None = None,
) -> UUID:
    with _open(root) as trace, database_errors_traced(trace, "propose a change"):
        return create_proposal(
            conn,
            KINDS,
            trace,
            kind=kind,
            payload=payload,
            reason="chosen by hand",
            proposed_by=member.id,
            source="garden",
            affected_rows=changes,
            proposal_id=proposal_id,
        )


def do_now(
    conn: Connection,
    member: Member,
    root: Path,
    kind: str,
    payload: Mapping[str, Any],
    changes: int,
    proposal_id: UUID | None = None,
) -> Outcome:
    """Propose and approve in one step, for what the person has just chosen."""
    try:
        proposal = ask_for(conn, member, root, kind, payload, changes, proposal_id)
    except ProposalError as error:
        raise SurfaceError(str(error)) from None
    return replace(approve(conn, KINDS, proposal, member.id, root), change=proposal)


def ask_model(
    question: str,
    conn: Connection,
    caller: Caller,
    root: Path,
    pack: PackSpec,
    provider: ModelProvider,
    master_key: bytes,
    stopped: Callable[[], bool] = lambda: False,
) -> RunResult:
    (agent,) = [agent for agent in pack.agents if agent.name == "sorter"]
    result, _ = run_question(
        question,
        agent,
        pack,
        provider,
        root,
        conn=conn,
        caller=caller,
        master_key=master_key,
        stopped=stopped,
    )
    return result
