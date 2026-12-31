"""The trace: one JSONL file per run, which the CLI and the web inspector both read.

If a decision is not in the trace, it did not happen. Each event is flushed as it is written,
so a crash still leaves a useful file. See docs/technical-design.md section 9.
"""

import hashlib
import os
from collections.abc import Generator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from types import TracebackType
from typing import Annotated, Any, Literal, Self, get_args, get_origin
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from redoubt.privacy import PrivateText
from redoubt.providers.base import Route

RAW_OUTPUT_LIMIT = 2000
FIELD_LIMIT = 20_000  # no single string field may make a trace huge


def clean_text(text: str) -> str:
    """Make any string safe to write: replace lone surrogates, which can't be encoded as UTF-8."""
    return text.encode("utf-8", "replace").decode("utf-8")


def _clean_key(key: Any) -> Any:
    """Like a value, but two long keys must not collapse into one when cut."""
    if not isinstance(key, str):
        return key
    text = clean_text(key)
    if len(text) <= FIELD_LIMIT:
        return text
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    return f"{text[:FIELD_LIMIT]}... [{digest}]"


def _clean(value: Any) -> Any:
    """Apply the text rules to every string in a field, however deeply nested."""
    if isinstance(value, str):
        text = clean_text(value)
        if len(text) > FIELD_LIMIT:
            return f"{text[:FIELD_LIMIT]}... [truncated, {len(text)} characters]"
        return text
    if isinstance(value, dict):
        return {_clean_key(k): _clean(v) for k, v in value.items()}  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
    if isinstance(value, BaseModel):
        return _clean(value.model_dump())
    if isinstance(value, list | tuple | set | frozenset):
        return [_clean(item) for item in value]  # pyright: ignore[reportUnknownVariableType]
    return value


class _Event(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    v: Literal[1] = 1
    run_id: UUID
    seq: int
    ts: datetime


class RunStart(_Event):
    type: Literal["run_start"] = "run_start"
    session_id: UUID
    membership_id: UUID
    role: str
    surface: str
    agent: str
    pack: str
    user_input: str
    harness_version: str
    eval_mode: bool
    # A job, such as an import, is started by a button or a command. `user_input` then says what it
    # is, and is not something to ask again. A screen asks its own fixed questions each time it is
    # opened. The default is what older traces mean.
    kind: Literal["question", "job", "screen"] = "question"
    corrects: UUID | None = None  # the run this one asks again, with something put right


class RouteEvent(_Event):
    type: Literal["route"] = "route"
    route: Route
    provider: str
    reason: str


class ModelCall(_Event):
    type: Literal["model_call"] = "model_call"
    step: int
    provider: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    temperature: float
    seed: int | None
    tool_plan: str | None = None
    raw_output: str | None = None


class CapabilityCheck(_Event):
    type: Literal["capability_check"] = "capability_check"
    tool: str
    effect: str
    jti: str | None = None
    allowed: bool
    reason: str


class CapabilityToken(_Event):
    """A token's life. `jti` names it; the token itself is a secret and is never here."""

    type: Literal["capability_token"] = "capability_token"
    # withheld: this member may not use the tool, so the run holds no token for it
    action: Literal["issued", "withheld", "renewed", "revoked"]
    tool: str
    effect: str
    jti: UUID | None = None


class ToolCallEvent(_Event):
    type: Literal["tool_call"] = "tool_call"
    call_id: str
    tool: str
    arguments: str
    effect: str | None = None


class ToolResultEvent(_Event):
    type: Literal["tool_result"] = "tool_result"
    call_id: str
    ok: bool
    summary: str = ""
    row_count: int | None = None
    truncated: bool = False
    duration_ms: int = 0
    error: str | None = None


class InjectionCheck(_Event):
    type: Literal["injection_check"] = "injection_check"
    call_id: str
    fields_checked: int
    neutralized: int = 0  # fields sanitize() changed. Not flagged: the data still went through.
    # field, pattern, original, and since ADR 0150 the action: removed, link_removed or kept
    flagged: list[dict[str, str]] = Field(default_factory=lambda: [])


class Blocked(_Event):
    type: Literal["blocked"] = "blocked"
    what: Literal[
        "capability",
        "injection",
        "sandbox",
        "limit",
        "budget",
        "cloud",
        "proposal",
        "correction",
        "web",
        "query",
        "import",
        "role",
        "household",
    ]
    detail: str
    # For a block outside a run, which has no run_start to say whose it is.
    by: UUID | None = None  # the member who was refused
    private: bool = False  # it is about one member's own data, so nobody else may be told of it


class MemoryRead(_Event):
    type: Literal["memory_read"] = "memory_read"
    entry_ids: list[UUID]


class MemoryWrite(_Event):
    type: Literal["memory_write"] = "memory_write"
    action: str = "approved"  # or rejected, deleted, expired, shared, unshared
    entry_id: UUID | None = None
    proposal_id: UUID | None = None  # none when the member changed it directly
    memory_type: str
    content_sha256: str  # never the text itself: deleted memory must leave no copy


class ProposalEvent(_Event):
    type: Literal["proposal"] = "proposal"
    proposal_id: UUID
    kind: str
    payload: dict[str, Any]
    reason: str


class ApprovalEvent(_Event):
    type: Literal["approval"] = "approval"
    proposal_id: UUID
    decision: Literal["approved", "rejected"]
    decided_by: UUID
    applied: bool


class BudgetEvent(_Event):
    type: Literal["budget"] = "budget"
    scope: Literal["session", "month"]
    route: Route
    used: int
    cap: int
    pct: float
    action: Literal["none", "warn", "degrade"]


class ReadingEvent(_Event):
    """How the question was read, what the person corrected, and why it was declined, if it was.
    Field values are names from the pack's data and the question's period words."""

    type: Literal["reading"] = "reading"
    fields: dict[str, str]
    sources: dict[str, str]
    corrections: dict[str, str]
    sql: str | None
    missing: list[str]
    call_id: str | None = None  # of the query that ran it, where a run has several readings
    # "purpose" when it asked what the app can do. Traces from before 0.8 also have the words of a
    # sentence here, or what the agent looked into, after "look:". They still have to be read.
    opens: str | None = None
    instead: str | None = None  # a question that is answered, where this one meets a limit


class Notice(_Event):
    type: Literal["notice"] = "notice"
    text: str


class ErrorEvent(_Event):
    type: Literal["error"] = "error"
    where: str
    message: str
    recoverable: bool
    raw: str | None = None  # what the model actually said, when its reply could not be parsed


class RunEnd(_Event):
    type: Literal["run_end"] = "run_end"
    stop_reason: str
    error: str | None = None
    answer: str | None
    steps: int
    tool_calls: int
    tokens_in: int
    tokens_out: int
    latency_ms: int


TraceEvent = Annotated[
    RunStart
    | RouteEvent
    | ModelCall
    | CapabilityCheck
    | CapabilityToken
    | ToolCallEvent
    | ToolResultEvent
    | InjectionCheck
    | Blocked
    | MemoryRead
    | MemoryWrite
    | ProposalEvent
    | ApprovalEvent
    | BudgetEvent
    | ReadingEvent
    | Notice
    | ErrorEvent
    | RunEnd,
    Field(discriminator="type"),
]
_EVENT = TypeAdapter[TraceEvent](TraceEvent)


# Fields the harness fills with its own words, and the question, which is kept as the member typed
# it. Every other string is checked for quotes of private text, a new field included.
_NOT_CHECKED = frozenset(
    {
        "action",
        "agent",
        "harness_version",
        "pack",
        "provider",
        "stop_reason",
        "surface",
        "user_input",
    }
)


def _is_code(annotation: Any) -> bool:
    """Whether a field holds one of a fixed set of words, such as a stop reason."""
    return get_origin(annotation) is Literal or any(_is_code(a) for a in get_args(annotation))


def _hide(value: Any, private: PrivateText) -> Any:
    """Blank out quotes of private text in every string, however deeply nested."""
    if isinstance(value, str):
        return private.hide(value)
    if isinstance(value, dict):
        return {_hide(k, private): _hide(v, private) for k, v in value.items()}  # pyright: ignore[reportUnknownVariableType]
    if isinstance(value, BaseModel):
        return _hide(value.model_dump(), private)
    if isinstance(value, list | tuple | set | frozenset):
        return [_hide(item, private) for item in value]  # pyright: ignore[reportUnknownVariableType]
    return value


def trace_path(root: Path, run_id: UUID, day: date) -> Path:
    return root / day.isoformat() / f"{run_id}.jsonl"


def approval_trace_path(root: Path, proposal_id: UUID, day: date) -> Path:
    """One file per attempt, so a refused attempt can't block or overwrite a later one."""
    return root / day.isoformat() / f"approval-{proposal_id}-{uuid4().hex[:12]}.jsonl"


class TraceError(OSError):
    """The trace itself can't be written. Its own type, so that a caller can tell it from any
    other OSError, such as a closed terminal, and say truthfully what did not happen."""


class SavedWithoutTrace(TraceError):
    """The work was saved, and then its trace could not be finished. Told apart, because after any
    other TraceError nothing was done."""


@contextmanager
def already_saved() -> Generator[None]:
    """Around what is traced after a commit."""
    try:
        yield
    except TraceError as error:
        raise SavedWithoutTrace(error.errno, error.strerror) from error


class TraceWriter:
    """Writes one run's events. Used as a context manager, so the file always closes."""

    def __init__(self, path: Path, run_id: UUID) -> None:
        self.path = path
        self.run_id = run_id
        self.private = PrivateText()  # what later events must not quote
        self._seq = 0
        self._ended = False
        # A trace holds questions and proposed changes, so only this account may open one.
        try:
            path.parent.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            path.parent.mkdir(mode=0o700, exist_ok=True)
        except OSError as error:
            raise TraceError(error.errno, error.strerror) from error
        # O_EXCL: never overwrite an existing trace. Unbuffered: a line is on disk when write
        # returns, and a failed write can't reappear later when the file closes.
        try:
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            self._file = os.fdopen(descriptor, "wb", buffering=0)
        except OSError as error:
            raise TraceError(error.errno, error.strerror) from error

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        self._file.close()

    def emit[E: _Event](self, event_type: type[E], **fields: Any) -> E:
        """Build one event, stamp it, write it, and flush it."""
        if self._ended:
            raise RuntimeError("run_end must be the last event in a run's trace")
        # Hidden before it is cut to length, or half a quote could be left at the cut.
        hidden = {
            name: value
            if name in _NOT_CHECKED or _is_code(event_type.model_fields[name].annotation)
            else _hide(value, self.private)
            for name, value in fields.items()
            if name in event_type.model_fields
        }
        cleaned = {name: _clean(value) for name, value in (fields | hidden).items()}
        event = event_type(run_id=self.run_id, seq=self._seq, ts=datetime.now(UTC), **cleaned)
        try:
            self._file.write((event.model_dump_json() + "\n").encode("utf-8"))
        except OSError as error:
            raise TraceError(error.errno, error.strerror) from error
        self._seq += 1
        self._ended = isinstance(event, RunEnd)
        return event


def read_start(path: Path) -> RunStart | None:
    """How the run in this file began, from its first line alone. None if the file is not a run, or
    if that line can't be read."""
    try:
        with path.open(encoding="utf-8") as lines:
            first = _EVENT.validate_json(lines.readline())
    except (OSError, ValueError):
        return None
    return first if isinstance(first, RunStart) else None


def read_trace(path: Path) -> list[TraceEvent]:
    """Read and validate a trace file. Raises if any line is not a valid event."""
    with path.open(encoding="utf-8") as lines:
        return [_EVENT.validate_json(line) for line in lines]
