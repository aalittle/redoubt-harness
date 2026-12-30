"""Opening a pack's screen: run its fixed questions, and let the pack draw the answers.

No text is read and no model runs. The pack states each reading, builds its SQL, and runs it as its
read role, the same way as for a typed question (`run_reading`). Everything goes in one trace.

A question that can't be answered never becomes a number. The pack is told there is no answer, and
the page is told why. See docs/adr/0028-packs-describe-screens.md.
"""

import time
from collections.abc import Callable, Collection, Generator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal
from uuid import UUID, uuid4

import redoubt
from redoubt.ask import SENTENCE, Caller, run_traced
from redoubt.reading import ReadingUnavailable, retold
from redoubt.surface import Finds, Heard, Hears, Question, Screen, screen_json
from redoubt.tools import ToolResult
from redoubt.trace import (
    ErrorEvent,
    ReadingEvent,
    RouteEvent,
    RunEnd,
    RunStart,
    TraceWriter,
    trace_path,
)

LOOK = "look:"  # what the agent looks into comes after it


@dataclass
class _Run:
    """One opening, while it is being traced."""

    id: UUID
    trace: TraceWriter
    problem: str | None = "nothing was shown"
    declined: bool = False
    queries: int = 0


@contextmanager
def _traced(
    screen: Screen,
    pack: str,
    what: str,
    root: Path,
    now: datetime,
    caller: Caller,
    reason: str = "fixed questions",
    kind: Literal["question", "screen"] = "screen",
) -> Generator[_Run]:
    """A trace with a start and an end. Whatever goes wrong inside is recorded, and `problem` then
    says so in words that quote no data."""
    started = time.monotonic()
    run_id = uuid4()
    with TraceWriter(trace_path(root, run_id, now.date()), run_id) as trace:
        run = _Run(run_id, trace)
        trace.emit(
            RunStart,
            session_id=caller.session_id,
            membership_id=caller.membership_id,
            role=caller.role,
            surface=caller.surface,
            agent=screen.name,
            pack=pack,
            user_input=what,
            harness_version=redoubt.__version__,
            eval_mode=False,
            kind=kind,
        )
        trace.emit(RouteEvent, route="rules", provider="screen", reason=reason)
        try:
            yield run
        except ReadingUnavailable as error:
            run.problem = str(error)
            trace.emit(ErrorEvent, where="screen", message=run.problem, recoverable=True)
        except Exception as error:  # end the run with a record, as the agent loop does
            run.problem = f"internal error: {type(error).__name__}"
            trace.emit(ErrorEvent, where="screen", message=repr(error), recoverable=False)
        trace.emit(
            RunEnd,
            stop_reason="error"
            if run.problem is not None
            else ("declined" if run.declined else "answered"),
            error=run.problem,
            answer=None,
            steps=0,
            tool_calls=run.queries,
            tokens_in=0,
            tokens_out=0,
            latency_ms=int((time.monotonic() - started) * 1000),
        )


def open_screen(
    screen: Screen,
    pack: str,
    root: Path,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    *,
    caller: Caller,
) -> dict[str, Any]:
    """What the browser shows, with each question's reading, SQL, and why it has no answer."""
    view: dict[str, Any] | None = None
    asked: Sequence[Question] = ()
    answers: dict[str, ToolResult | None] = {}
    errors: dict[str, str] = {}
    with _traced(screen, pack, screen.title, root, now(), caller) as run:
        asked = _apart(screen.questions())
        for question in asked:
            answers[question.id], error = _answer(screen, question, run)
            if error is not None:
                errors[question.id] = error
        drawn = screen.draw(answers)
        every = _apart([*asked, *drawn.behind])
        view = screen_json(drawn, every)
        asked = every
        run.problem = None
    return {
        "run_id": str(run.id),
        "title": screen.title,
        "error": run.problem,
        "view": view,
        "questions": [
            {
                "id": question.id,
                "label": question.label,
                "fields": [
                    {"name": f.name, "value": f.value, "source": f.source}
                    for f in question.reading.fields
                ],
                "sql": question.reading.sql,
                "error": errors.get(question.id),
                "opens": None if question.opens is None else asdict(question.opens),
            }
            for question in asked
        ],
    }


def open_rows(
    screen: Screen,
    pack: str,
    question_id: str,
    root: Path,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    *,
    caller: Caller,
    adds: Collection[str] = (),
) -> dict[str, Any] | None:
    """The rows behind one question's answer, or None if the screen has no such question. `adds` are
    the columns to add up, where the rows have one."""
    question: Question | None = None
    result: ToolResult | None = None
    total: dict[str, str] | None = None
    with _traced(screen, pack, f"{screen.title}: rows", root, now(), caller) as run:
        question = next((q for q in screen.questions() if q.id == question_id), None)
        if question is None and isinstance(screen, Finds):
            question = screen.find(question_id)
        if question is None:
            run.problem = "no such question"
        elif question.rows_sql is None:
            run.problem = "the rows behind this can't be listed"
        else:
            run.queries += 1
            result, run.problem = run_traced(screen.rows, question.rows_sql, run.trace, question.id)
            if result is not None and result.table is not None:
                total = _added(screen, question.rows_sql, result, adds, run)
    if question is None and run.problem == "no such question":
        return None
    table = None if result is None else result.table
    return {
        "run_id": str(run.id),
        "error": run.problem,
        "table": None
        if table is None
        else {"columns": list(table.columns), "rows": retold(table, screen)},
        "truncated": result is not None and result.truncated,
        "total": total,
        "action": None if question is None or question.action is None else asdict(question.action),
    }


def _added(
    screen: Screen, rows_sql: str, result: ToolResult, adds: Collection[str], run: _Run
) -> dict[str, str] | None:
    """What the rows come to, or None if they have nothing to add up. When there are more rows than
    are listed, the database adds up all of them."""
    table = result.table
    column = next((name for name in table.columns if name in adds), None) if table else None
    if table is None or column is None or not table.rows:
        return None
    at = table.columns.index(column)
    values = [row[at] for row in table.rows]
    if result.truncated:
        run.queries += 1
        sql = f"SELECT SUM({column}) AS total FROM ({rows_sql}) AS every_row"
        every, _ = run_traced(screen.rows, sql, run.trace, "total")
        if every is None or every.table is None:
            return None
        values = [every.table.rows[0][0]]
    try:
        total = sum((Decimal(value) for value in values if value is not None), Decimal(0))
    except InvalidOperation:
        return None
    return {"column": column, "value": str(total)}


def hear(
    screen: Hears,
    pack: str,
    text: str,
    root: Path,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    *,
    caller: Caller,
    read: Callable[[], Heard] | None = None,
    ask: bool = False,
    agent: str | None = None,
) -> dict[str, Any]:
    """The lists that typed words fill in. Nothing is answered or changed here: the page opens the
    screen with those lists like any other, which is a run of its own. `read` is given
    when the local model reads the words, in one more run that has its trace.

    With `ask` the person asked it. If this answers it, or nothing may, its trace is a question of
    theirs, which says what opens the answer again. Otherwise something else gets the question, with
    a trace of its own. `agent` is what the agent will look into, if the question goes there."""
    heard, known = Heard(None), None
    if ask and read is None:
        with suppress(Exception):  # it goes wrong again below, where it is traced
            known = screen.hear(text)
    here = known is not None and known.pick is not None and not known.declined
    ends = agent is not None or here or (known is not None and known.final)
    # Also when it is declined: then it is only the nearest thing, and `missing` says why.
    opens = f"{LOOK}{agent}" if agent is not None else (known.pick if known and ends else None)
    reason = "typed words fill in lists"
    if read is not None:
        reason = "the local model fills in lists from typed words, in a run of its own"
    kind = "question" if ends else "screen"
    with _traced(screen, pack, text, root, now(), caller, reason, kind) as run:
        heard = known or (screen.hear(text) if read is None else read())
        said = {"sentence": heard.said or "none"} if agent is None else {"goes to": "the agent"}
        if heard.note and not heard.declined:
            said["note"] = heard.note
        run.trace.emit(
            ReadingEvent,
            fields={**said, **heard.heard},
            sources=dict.fromkeys([*said, *heard.heard], "question" if read is None else "model"),
            corrections={},
            sql=None,
            missing=[one for one in (heard.title, heard.note) if one] if heard.declined else [],
            call_id=SENTENCE,
            opens=opens,
        )
        run.declined = heard.declined and agent is None
        run.problem = None
    return heard_json(heard, run.id, run.problem)


def heard_json(heard: Heard, run_id: UUID, problem: str | None = None) -> dict[str, Any]:
    """What typed words came to, for the page."""
    return {
        "run_id": str(run_id),
        "error": problem,
        "pick": heard.pick,
        "note": heard.note,
        "declined": heard.declined,
        "title": heard.title,
        "model": heard.model,
        "search": heard.search,
        "said": heard.said,
        "final": heard.final,
        "opens": heard.opens,
        "instead": [{"text": one.pick, "label": one.label} for one in heard.instead],
        "elsewhere": None if heard.elsewhere is None else asdict(heard.elsewhere),
    }


def _apart(questions: Sequence[Question]) -> Sequence[Question]:
    if len({question.id for question in questions}) != len(questions):
        raise ValueError("two questions of a screen have the same id")
    return questions


def _answer(screen: Screen, question: Question, run: _Run) -> tuple[ToolResult | None, str | None]:
    reading = question.reading
    run.trace.emit(
        ReadingEvent,
        fields={f.name: f.value for f in reading.fields},
        sources={f.name: f.source for f in reading.fields},
        corrections={},
        sql=reading.sql,
        missing=list(reading.missing),
        call_id=question.id,
    )
    if reading.sql is None:
        return None, "; ".join(reading.missing)
    run.queries += 1
    result, error = run_traced(screen.run, reading.sql, run.trace, question.id)
    if result is not None and result.truncated:
        # Some rows are missing, so a total worked out from them would be too low.
        return None, "there are too many rows to add up"
    return result, error
