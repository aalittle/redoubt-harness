"""The agent loop: model, tools, repeat, until something says stop.

The model is never trusted. Every call is checked here, and every decision is traced. See
docs/technical-design.md section 3 for the stop conditions and failure rules.
"""

import contextlib
import json
import math
import re
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Literal, NoReturn, Protocol, cast, get_args
from uuid import UUID, uuid4

from pydantic import BaseModel, ValidationError

import redoubt
from redoubt.agents import AgentSpec, AnyTool
from redoubt.approvals import ProposalError
from redoubt.injection import (
    check_data,
    content_hash,
    sanitize,
    sanitize_value,
    strip_controls,
    strip_controls_value,
)
from redoubt.messages import (
    AssistantMessage,
    Document,
    DocumentContent,
    FunctionCall,
    Message,
    SystemMessage,
    TextContent,
    ToolCall,
    ToolMessage,
    UserMessage,
    too_deep,
)
from redoubt.providers.base import (
    ChatRequest,
    CloudRefused,
    ModelOutputError,
    ModelProvider,
    ProviderError,
    Usage,
)
from redoubt.tools import Proposal, ToolContext, ToolContractError, ToolError, ToolResult
from redoubt.trace import (
    RAW_OUTPUT_LIMIT,
    Blocked,
    CapabilityCheck,
    ErrorEvent,
    InjectionCheck,
    MemoryRead,
    ModelCall,
    ProposalEvent,
    RouteEvent,
    RunEnd,
    RunStart,
    ToolCallEvent,
    ToolResultEvent,
    TraceWriter,
    clean_text,
)

NOT_RUN = "not run: one change or one answer at a time. Call it again if it is still needed"
Became = Literal["awaiting_approval", "saved", "not saved", "undone"]
StopReason = Literal[
    "answered", "awaiting_approval", "budget_exhausted", "limit_reached", "stopped", "error"
]
TOOL_NAME_IN_ERRORS = 64
ERROR_TEXT_LIMIT = 1000
MAX_PROBLEMS_SHOWN = 5
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f-\x9f]")
MEMORY_CALL_ID = "member_notes"
MEMORY_TOOL_NAME = "read_member_notes"
DATA_CALL_ID = "job_data"
DATA_TOOL_NAME = "read_job_data"
ABOUT_TOOL_NAME = "look_at_the_page"  # what the person has in front of them. No such tool either


@dataclass(frozen=True)
class Limits:
    max_steps: int = 8  # model calls in a run
    max_tool_calls_per_step: int = 4
    # Checked between model calls and between tool calls. Sync code can't be interrupted, so
    # providers and tools get the time left and must enforce it themselves.
    wall_clock_seconds: float = 60.0
    # A model that repeats itself goes on to the end of this. An agent whose replies are short
    # should not wait for that.
    max_reply_tokens: int = 1024
    # Of one tool's result, as JSON. A small model can't hold much more, and reading it takes
    # minutes. An app's tool should return less by itself, as `read_only` does.
    max_result_chars: int = 20_000


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str
    jti: str | None = None

    def __post_init__(self) -> None:
        # Fail closed: a truthy non-bool from a buggy authorizer must not open the gate.
        if not isinstance(self.allowed, bool):  # pyright: ignore[reportUnnecessaryIsInstance]
            raise TypeError("Decision.allowed must be a bool")


class Authorizer(Protocol):
    """Decides whether this run may call this tool. In production, `access.RunAccess`."""

    def __call__(self, tool: AnyTool, context: ToolContext) -> Decision: ...


class AccessError(Exception):
    """Whether the run may do something could not be found out. Ends the run: a check that failed
    is not a yes. The message is safe to show."""


class ModelRouter(Protocol):
    """Picks the model before each call. In production, `routing.Router`."""

    notices: list[str]  # for the person: warnings, and each step down
    rules_only: bool  # no model may be used any more

    def choose(self) -> ModelProvider | None:
        """None when no model may be used. Traces the choice."""
        ...

    def used(self, provider: ModelProvider, usage: Usage) -> None: ...

    def failed(self, provider: ModelProvider) -> bool:
        """True if another model takes over."""
        ...


class OneModel:
    """Always the same model, and no caps. For tests: production runs get a Router."""

    def __init__(
        self,
        provider: ModelProvider,
        trace: TraceWriter,
        reason: str,
        budget_ok: Callable[[], bool],
    ) -> None:
        self.notices: list[str] = []
        self.rules_only = False
        self._provider = provider
        self._trace = trace
        self._reason = reason
        self._budget_ok = budget_ok
        self._traced = False

    def choose(self) -> ModelProvider | None:
        if not self._traced:
            self._trace.emit(
                RouteEvent,
                route=self._provider.route,
                provider=self._provider.name,
                reason=self._reason,
            )
            self._traced = True
        return self._provider if self._budget_ok() else None

    def used(self, provider: ModelProvider, usage: Usage) -> None:
        pass

    def failed(self, provider: ModelProvider) -> bool:
        return False


# Stores a proposal and puts it in the trace. Returns its id, or raises ProposalError.
StoreProposal = Callable[[AnyTool, Proposal, ToolContext], UUID]
# Called with the stop reason and the tokens in and out, before the run_end.
EndRun = Callable[[StopReason, int, int], None]


@dataclass(frozen=True)
class MemoryNote:
    """One live memory entry for this run. The text stays out of the trace: only the id goes in."""

    id: UUID
    text: str


@dataclass(frozen=True)
class ToolOutcome:
    """One non-sensitive tool call, in the order it ran: a result, or the error the model saw."""

    tool: str
    result: ToolResult | None = None
    error: str | None = None


@dataclass
class RunResult:
    run_id: UUID
    stop_reason: StopReason
    answer: str | None = None
    error: str | None = None
    proposals: list[Proposal] = field(default_factory=lambda: [])
    # Every non-sensitive tool call's outcome, in order, so the caller can show the person the data
    # itself rather than the model's account of it, and can tell when the last call failed.
    outcomes: list[ToolOutcome] = field(default_factory=lambda: [])
    steps: int = 0
    tool_calls: int = 0
    notices: list[str] = field(
        default_factory=lambda: []
    )  # for the person: the router's, and the scanner's
    rules_only: bool = False  # no model may be used, so the caller may answer from rules
    # The question and all that came of it, as the model saw it, for the next turn of a
    # conversation. Empty unless the run answered or proposed something.
    turn: list[Message] = field(default_factory=lambda: [])


class _Stop(Exception):
    """Ends the run from anywhere inside it. Internal to this module."""

    reason: StopReason

    def __init__(self, reason: StopReason, error: str | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.error = error


def _reject_constant(name: str) -> NoReturn:
    raise ValueError(f"{name} is not a number")


def _finite_float(text: str) -> float:
    value = float(text)
    if math.isinf(value):
        raise ValueError(f"{text} is out of range")
    return value


def _parse_arguments(text: str) -> dict[str, Any] | None:
    """The call's arguments, or None if they are not a JSON object.

    json.loads accepts NaN and Infinity, and turns 1e999 into infinity. All of them slip past
    checks like `amount > 100`. Very large integers raise ValueError. Very deep
    nesting raises RecursionError here, or a little less deep, in whatever reads them next.
    """
    try:
        arguments = json.loads(text, parse_constant=_reject_constant, parse_float=_finite_float)
    except (ValueError, RecursionError):
        return None
    if not isinstance(arguments, dict) or too_deep(cast(object, arguments)):
        return None
    return cast(dict[str, Any], arguments)


def _history_arguments(text: str) -> str:
    """Arguments safe to send back. A provider can't render ones that aren't a JSON object.

    Parsed first, because "\\u003c|" in the JSON text is a real "<|" once the template decodes it.
    """
    arguments = _parse_arguments(text)
    return "{}" if arguments is None else json.dumps(sanitize_value(arguments), ensure_ascii=False)


def _for_history(reply: AssistantMessage) -> AssistantMessage:
    """A copy to send back. The model's own text can repeat what it read, so it is data too."""
    content = [TextContent(text=sanitize(part.text)) for part in reply.content or []]
    calls = [
        ToolCall(
            id=call.id,
            function=FunctionCall(
                name=sanitize(call.function.name),
                arguments=_history_arguments(call.function.arguments),
            ),
        )
        for call in reply.tool_calls or []
    ]
    return reply.model_copy(
        update={
            "tool_plan": sanitize(reply.tool_plan) if reply.tool_plan else reply.tool_plan,
            "content": content if reply.content else reply.content,
            "tool_calls": calls,
        }
    )


def _history_fields(message: AssistantMessage) -> list[Any]:
    """The parts of a reply that sanitize can change, to compare before and after."""
    return [
        message.tool_plan,
        *(part.text for part in message.content or []),
        *(call.function.name for call in message.tool_calls or []),
        *(_parse_arguments(call.function.arguments) or {} for call in message.tool_calls or []),
    ]


def _short(text: str) -> str:
    """Safe to show a person or send back to the model: bounded, with no terminal escapes."""
    cleaned = _CONTROL_CHARACTERS.sub(" ", clean_text(text))
    if len(cleaned) > ERROR_TEXT_LIMIT:
        return f"{cleaned[:ERROR_TEXT_LIMIT]}... [truncated]"
    return cleaned


class _Run:
    """One run's state. A class, so the helpers below don't pass six arguments around."""

    def __init__(
        self,
        agent: AgentSpec,
        tools: dict[str, AnyTool],
        router: ModelRouter,
        context: ToolContext,
        trace: TraceWriter,
        authorize: Authorizer,
        limits: Limits,
        clock: Callable[[], float],
        memory: Sequence[MemoryNote],
        store: StoreProposal | None,
        end: EndRun | None,
        stopped: Callable[[], bool],
        earlier: Sequence[Message],
    ) -> None:
        self.stopped = stopped
        self.earlier = earlier
        self.agent = agent
        self.memory = memory
        self.store = store
        self.end = end
        self.tools = tools
        self.router = router
        self.trace = trace
        self.authorize = authorize
        self.limits = limits
        self.clock = clock
        self.started = clock()
        self.context = replace(context, seconds_left=self.seconds_left)
        self.result = RunResult(run_id=context.run_id, stop_reason="error")
        self.answered = False  # a tool that ends the run has worked
        self.malformed = 0
        self.removed: set[str] = set()  # what the scanner kept from the model, each once
        self.too_long = False  # whether the last malformed reply ran to its limit
        self.tool_failures: Counter[str] = Counter()  # steps that a tool failed in
        self.failed_in_step: set[str] = set()
        self.seen_call_ids: set[str] = {
            message.tool_call_id for message in earlier if isinstance(message, ToolMessage)
        }
        # With a private tool or memory around, a near-miss name or a cut-off reply may hold
        # private text.
        self.has_sensitive = bool(memory) or any(tool.sensitive for tool in tools.values())
        # Whether the model has read private text, or written some itself for a private tool.
        # From then on its prose may repeat it in other words.
        self.private_seen = bool(memory)
        for note in memory:
            trace.private.add(note.text)
        self.stored: list[UUID] = []  # proposals now waiting, whatever happens to the run
        self.tokens_in = 0
        self.tokens_out = 0

    def seconds_left(self) -> float:
        return self.limits.wall_clock_seconds - (self.clock() - self.started)

    def check_time(self) -> None:
        if self.stopped():
            raise _Stop("stopped", "a person stopped it")
        if self.seconds_left() <= 0:
            self.trace.emit(Blocked, what="limit", detail="wall clock limit reached")
            raise _Stop("limit_reached", "the run reached its time limit")

    def traced_prose(self, text: str | None, private: bool = False) -> str | None:
        return content_hash(text) if text and (private or self.private_seen) else text

    def traced_arguments(self, call: ToolCall, tool: AnyTool | None) -> str:
        text = call.function.arguments
        if tool.sensitive if tool else self.has_sensitive:
            return content_hash(text)
        if not self.private_seen:
            return text
        # Decoded, so that a quote written as \u0053ECRET is found when the trace is written.
        arguments = _parse_arguments(text)
        return (
            content_hash(text) if arguments is None else json.dumps(arguments, ensure_ascii=False)
        )

    def emit_tool_call(self, call: ToolCall) -> AnyTool | None:
        tool = self.tools.get(call.function.name)
        self.result.tool_calls += 1
        self.trace.emit(
            ToolCallEvent,
            call_id=call.id,
            tool=call.function.name,
            arguments=self.traced_arguments(call, tool),
            effect=tool.effect if tool else None,
        )
        return tool

    def count_malformed(self, why: str, *, too_long: bool = False) -> None:
        """The first malformed reply gets one repair. A second ends the run. No retry loops."""
        self.malformed += 1
        self.too_long = too_long
        if self.malformed >= 2 and self.too_long:
            raise _Stop("error", "the model's reply was too long, and it had its one more try")
        if self.malformed >= 2:
            raise _Stop("error", f"the model produced two malformed replies: {_short(why)}")

    def document(
        self,
        call_id: str,
        data: dict[str, Any],
        *,
        private: bool = False,
        answers_rest_on_it: bool = False,
    ) -> ToolMessage:
        """The one way a tool result, error, or memory note becomes a message for the model. If an
        answer can rest on it, the person hears when the scanner removes some of it."""
        checked = check_data(data, self.tools, private=private)
        message = ToolMessage(
            tool_call_id=call_id,
            content=[DocumentContent(document=Document(data=checked.data))],
        )
        self.trace.emit(
            InjectionCheck,
            call_id=call_id,
            fields_checked=checked.fields_checked,
            neutralized=checked.neutralized,
            flagged=[
                {
                    "field": flag.field,
                    "pattern": flag.pattern,
                    "action": flag.action,
                    "original": flag.original,
                }
                for flag in checked.flagged
            ],
        )
        for flag in checked.flagged:
            if flag.action == "kept":
                continue
            detail = f"{call_id} {flag.field}: {flag.pattern}"
            self.trace.emit(Blocked, what="injection", detail=detail)
            if flag.action == "removed" and answers_rest_on_it:
                self.removed.add(flag.original)
        return message

    def malformed_call(self, call: ToolCall, why: str, traced: str | None = None) -> ToolMessage:
        """`traced` replaces `why` everywhere but the reply to the model, for private tools."""
        recorded = traced if traced is not None else why
        self.trace.emit(ToolResultEvent, call_id=call.id, ok=False, error=_short(recorded))
        self.count_malformed(recorded)
        # With private text around, a near-miss tool name or a bad argument's name may quote it.
        return self.document(call.id, {"error": _short(why)}, private=self.has_sensitive)

    def handle_call(self, call: ToolCall) -> ToolMessage:
        name = call.function.name
        tool = self.emit_tool_call(call)
        if tool is None:
            return self.malformed_call(call, f"unknown tool {name[:TOOL_NAME_IN_ERRORS]}")
        raw_arguments = _parse_arguments(call.function.arguments)
        if raw_arguments is None:
            return self.malformed_call(call, "arguments are not a valid JSON object")

        decision = self.authorize(tool, self.context)
        self.trace.emit(
            CapabilityCheck,
            tool=name,
            effect=tool.effect,
            jti=decision.jti,
            allowed=decision.allowed,
            reason=decision.reason,
        )
        if decision.allowed is not True:  # only a real True opens the gate, not a truthy "no"
            # Never retried, and not a malformed call. The model may still answer without it.
            self.trace.emit(Blocked, what="capability", detail=f"{name}: {decision.reason}")
            self.trace.emit(ToolResultEvent, call_id=call.id, ok=False, error="not permitted")
            return self.document(call.id, {"error": "not permitted for your role"})

        try:
            arguments: BaseModel = tool.parse(raw_arguments)
        except ValidationError as exc:
            errors = exc.errors()
            problems = "; ".join(
                f"{'.'.join(str(p) for p in e['loc'])[:TOOL_NAME_IN_ERRORS]}: {e['msg']}"
                for e in errors[:MAX_PROBLEMS_SHOWN]
            )
            # Field names and validator messages can quote the private text itself.
            traced = f"invalid arguments: {len(errors)} problems" if tool.sensitive else None
            return self.malformed_call(call, f"invalid arguments: {problems}", traced)

        started = self.clock()
        try:
            outcome = tool.run(self.context, arguments)
        except ToolError as exc:
            message = _short(str(exc))
            if tool.sensitive:
                self.trace.private.add(message)
            recorded = "ToolError" if tool.sensitive else message
            if exc.blocked is not None:
                self.trace.emit(Blocked, what=exc.blocked, detail=f"{name}: {recorded}")
            if exc.outage:
                self.trace.emit(ErrorEvent, where=name, message=recorded, recoverable=True)
            return self.tool_failed(call, tool, message, recorded)
        except Exception as exc:
            self.trace.emit(ToolResultEvent, call_id=call.id, ok=False, error=type(exc).__name__)
            if tool.sensitive:  # an exception's text can quote the private arguments
                raise _Stop("error", f"internal error: {type(exc).__name__}") from None
            raise
        duration_ms = int((self.clock() - started) * 1000)

        if isinstance(outcome, Proposal):
            return self.record_proposal(call, tool, outcome, duration_ms)
        return self.record_result(call, tool, outcome, duration_ms)

    def tool_failed(
        self, call: ToolCall, tool: AnyTool, message: str, recorded: str
    ) -> ToolMessage:
        """The model sees `message` and may try once more. The trace gets `recorded`."""
        if tool.name not in self.failed_in_step:  # the model saw none of this step's errors yet
            self.tool_failures[tool.name] += 1
            self.failed_in_step.add(tool.name)
        self.trace.emit(ToolResultEvent, call_id=call.id, ok=False, error=recorded)
        if not tool.sensitive:
            self.result.outcomes.append(ToolOutcome(tool.name, error=message))
        if self.tool_failures[tool.name] >= 2:
            raise _Stop("error", f"tool {tool.name} failed twice: {recorded}")
        return self.document(call.id, {"error": message}, private=tool.sensitive)

    def record_result(
        self, call: ToolCall, tool: AnyTool, outcome: ToolResult, duration_ms: int
    ) -> ToolMessage:
        # Check first: data the prompt can't carry must not trace as ok. Dates and decimals, which
        # databases return, must be converted by the tool.
        try:
            size = len(json.dumps(outcome.data, ensure_ascii=False))
        except (TypeError, ValueError) as exc:
            raise ToolContractError(f"tool {tool.name} returned data that isn't JSON") from exc
        if size > self.limits.max_result_chars:
            why = (
                f"the result is too long to read: {size} characters, and"
                f" {self.limits.max_result_chars} is the most. Ask for less."
            )
            self.trace.emit(Blocked, what="limit", detail=f"{tool.name}: {why}")
            return self.tool_failed(call, tool, why, why)
        if tool.sensitive:
            self.trace.private.add(outcome.data)
        message = self.document(
            call.id, outcome.data, private=tool.sensitive, answers_rest_on_it=True
        )
        self.trace.emit(
            ToolResultEvent,
            call_id=call.id,
            ok=True,
            summary="" if tool.sensitive else outcome.summary,
            row_count=outcome.row_count,
            truncated=outcome.truncated,
            duration_ms=duration_ms,
        )
        if not tool.sensitive:  # only after the trace has it
            self.result.outcomes.append(ToolOutcome(tool.name, result=outcome))
        self.answered = tool.ends_run
        return message

    def record_proposal(
        self, call: ToolCall, tool: AnyTool, outcome: Proposal, duration_ms: int
    ) -> ToolMessage:
        # Stripped here, not only when drawn: a person must approve exactly what gets applied, and
        # a name in the data must not be able to redraw the approval card.
        proposal = replace(
            outcome,
            id=outcome.id or uuid4(),
            payload=strip_controls_value(outcome.payload),
            reason=strip_controls(outcome.reason),
        )
        if self.store is not None:
            try:
                stored = self.store(tool, proposal, self.context)
            except ProposalError as exc:
                recorded = "ProposalError" if tool.sensitive else _short(exc.traced)
                return self.tool_failed(call, tool, _short(str(exc)), recorded)
            except AccessError:  # in our own words, and safe
                raise
            except Exception as exc:
                if tool.sensitive:  # its text can quote the private payload
                    raise _Stop("error", f"internal error: {type(exc).__name__}") from None
                raise
            self.stored.append(stored)  # before anything else can fail
            proposal = replace(proposal, id=stored)
        else:
            payload = json.dumps(proposal.payload, default=str)
            self.trace.emit(
                ProposalEvent,
                proposal_id=proposal.id,
                kind=proposal.kind,
                payload={"sha256": content_hash(payload)} if tool.sensitive else proposal.payload,
                reason=content_hash(proposal.reason) if tool.sensitive else proposal.reason,
            )
        self.trace.emit(
            ToolResultEvent,
            call_id=call.id,
            ok=True,
            summary=f"proposed {proposal.kind}",
            duration_ms=duration_ms,
        )
        # Only after the trace has it: if it is not in the trace, it did not happen.
        self.result.proposals.append(proposal)
        return self.document(call.id, {"status": "awaiting_approval"})

    def choose(self) -> ModelProvider:
        provider = self.router.choose()
        if provider is None:
            self.trace.emit(Blocked, what="budget", detail="token budget used up")
            raise _Stop("budget_exhausted", "the token budget is used up")
        return provider

    def count(self, provider: ModelProvider, usage: Usage | None) -> None:
        if usage is not None:
            self.tokens_in += usage.tokens_in
            self.tokens_out += usage.tokens_out
            self.router.used(provider, usage)

    def model_turn(
        self, provider: ModelProvider, messages: list[Message], step: int
    ) -> AssistantMessage | None:
        """One model call. Returns None when the reply could not be parsed and may be retried."""
        request = ChatRequest(
            messages=messages,
            tools=[t.spec() for t in self.tools.values()],
            temperature=self.agent.temperature,
            must_call=self.agent.finishes_with_tool,
            timeout_seconds=max(self.seconds_left(), 0.0),
            max_tokens=self.limits.max_reply_tokens,
        )
        try:
            response = provider.chat(request)
        except ModelOutputError as exc:
            self.trace.emit(
                ErrorEvent,
                where="model_output",
                # The detail can quote the reply, which may hold private text in any words.
                message=exc.reason if self.has_sensitive else f"{exc.reason}: {exc.detail}",
                recoverable=self.malformed < 1,
                raw=None if self.has_sensitive else exc.raw[:RAW_OUTPUT_LIMIT],
            )
            self.count(provider, exc.usage)
            # A model can also stop by itself halfway. Only the count says that it hit the limit.
            spent = 0 if exc.usage is None else exc.usage.tokens_out
            self.count_malformed(exc.reason, too_long=spent >= request.max_tokens)
            return None
        except ProviderError as exc:
            self.count(provider, exc.usage)
            if isinstance(exc, CloudRefused):
                self.trace.emit(Blocked, what="cloud", detail=str(exc))
            another = self.router.failed(provider)
            self.trace.emit(ErrorEvent, where="provider", message=str(exc), recoverable=another)
            if not another:
                raise _Stop("error", f"the model is unavailable: {exc}") from exc
            # A different model, once. A router only ever moves down, so this can't go round.
            self.check_time()
            return self.model_turn(self.choose(), messages, step)

        self.count(provider, response.usage)
        reply = response.message
        # Private arguments would otherwise reach the trace through the model's own text.
        private = any(
            tool.sensitive if (tool := self.tools.get(call.function.name)) else self.has_sensitive
            for call in reply.tool_calls or []
        )
        self.trace.emit(
            ModelCall,
            step=step,
            provider=provider.name,
            tokens_in=response.usage.tokens_in,
            tokens_out=response.usage.tokens_out,
            latency_ms=response.latency_ms,
            temperature=request.temperature,
            seed=request.seed,
            tool_plan=self.traced_prose(reply.tool_plan, private),
            raw_output=self.traced_prose((response.raw or "")[:RAW_OUTPUT_LIMIT] or None, private),
        )
        return reply

    def run_calls(self, calls: list[ToolCall], messages: list[Message]) -> None:
        # Before any of them is traced: an earlier call may quote what a later one is given.
        for call in calls:
            tool = self.tools.get(call.function.name)
            if tool is not None and tool.sensitive:
                self.private_seen = True
                arguments = _parse_arguments(call.function.arguments)
                self.trace.private.add(call.function.arguments if arguments is None else arguments)
        self.failed_in_step.clear()
        unread = False  # whether a call before this one found something the model has not read
        for index, call in enumerate(calls):
            self.check_time()
            tool = self.tools.get(call.function.name)
            early = tool is not None and (tool.ends_run or (tool.needs_results and unread))
            unread = unread or tool is None or not tool.needs_results
            if index and early and tool is not None:
                self.emit_tool_call(call)
                why = "call this in a step of its own, after you have read the other results"
                messages.append(self.tool_failed(call, tool, why, why))
                continue
            messages.append(self.handle_call(call))
            if self.result.proposals or self.answered:
                # The loop never continues past a proposal or an answer, not even within one step.
                what, after = (
                    ("limit", "the answer") if self.answered else ("proposal", "a proposal")
                )
                for later in calls[index + 1 :]:
                    self.emit_tool_call(later)
                    detail = f"{later.function.name[:TOOL_NAME_IN_ERRORS]}: after {after}"
                    self.trace.emit(Blocked, what=what, detail=detail)
                    # Each call needs a result, or no model can read this turn later on. The one
                    # that ended the run stays last, where `settled` finds it.
                    messages.insert(-1, self.document(later.id, {"error": NOT_RUN}))
                raise _Stop("answered" if self.answered else "awaiting_approval")

    def question(self, user_input: str) -> UserMessage:
        """Tokens are neutralized but nothing is scanned: the member may ask about anything."""
        cleaned = sanitize(user_input)
        if cleaned != user_input:
            self.trace.emit(InjectionCheck, call_id="user_input", fields_checked=1, neutralized=1)
        return UserMessage(content=cleaned)

    def memory_turn(self) -> list[Message]:
        """Memory goes in as a document, like a tool result, and never in a system or user turn.

        The model did not call this tool. No handler sits behind it and it is not in the tool list.
        """
        self.trace.emit(MemoryRead, entry_ids=[note.id for note in self.memory])
        self.seen_call_ids.add(MEMORY_CALL_ID)
        call = ToolCall(
            id=MEMORY_CALL_ID, function=FunctionCall(name=MEMORY_TOOL_NAME, arguments="{}")
        )
        notes = {"member_notes": [note.text for note in self.memory]}
        return [
            AssistantMessage(tool_calls=[call]),
            self.document(MEMORY_CALL_ID, notes, private=True, answers_rest_on_it=True),
        ]

    def about_turn(self, about: dict[str, Any]) -> list[Message]:
        """What a question is about, as a document that stands before it. A conversation can have
        several, so each has an id of its own."""
        id = f"about_{self.context.run_id.hex[:12]}"
        self.seen_call_ids.add(id)
        call = ToolCall(id=id, function=FunctionCall(name=ABOUT_TOOL_NAME, arguments="{}"))
        return [
            AssistantMessage(tool_calls=[call]),
            self.document(id, about, answers_rest_on_it=True),
        ]

    def data_turn(self, data: dict[str, Any]) -> list[Message]:
        """What a job works on, as a document: the same shape as memory, for the same reason."""
        self.seen_call_ids.add(DATA_CALL_ID)
        call = ToolCall(id=DATA_CALL_ID, function=FunctionCall(name=DATA_TOOL_NAME, arguments="{}"))
        return [
            AssistantMessage(tool_calls=[call]),
            self.document(DATA_CALL_ID, data, answers_rest_on_it=True),
        ]

    def history(self, reply: AssistantMessage) -> AssistantMessage:
        cleaned = _for_history(reply)
        before, after = _history_fields(reply), _history_fields(cleaned)
        changed = sum(old != new for old, new in zip(before, after, strict=True))
        if changed:
            self.trace.emit(
                InjectionCheck,
                call_id="model_history",
                fields_checked=len(before),
                neutralized=changed,
            )
        return cleaned

    def ask_for_a_tool(self) -> UserMessage:
        """For an agent that finishes with a tool and wrote text. What it wrote is no answer, and
        is in the trace with its model call. Raises _Stop if the one repair is spent."""
        why = "plain text, where only a tool can finish"
        self.trace.emit(
            ErrorEvent, where="model_output", message=why, recoverable=self.malformed < 1
        )
        self.count_malformed(why)
        names = " or ".join(name for name, tool in self.tools.items() if tool.finishes)
        return UserMessage(content=f"That was not an answer. To finish, call {names}.")

    def trace_done(self, done: Sequence[tuple[str, str]]) -> None:
        """What code did for the job before the model was asked. The model didn't call these, so
        there was nothing to allow, but the trace has to show what it was given."""
        for number, (name, found) in enumerate(done, start=1):
            call = f"job_step_{number}"
            self.trace.emit(ToolCallEvent, call_id=call, tool=name, arguments="", effect="read")
            self.trace.emit(ToolResultEvent, call_id=call, ok=True, summary=found, duration_ms=0)

    def loop(
        self, user_input: str, data: dict[str, Any] | None, about: dict[str, Any] | None = None
    ) -> None:
        messages: list[Message] = [
            SystemMessage(content=self.agent.instructions),  # the pack's words, not data
            *self.earlier,  # turns of this conversation that ended well, checked when they ran
            *([] if about is None else self.about_turn(about)),
            self.question(user_input),
        ]
        begins = 1 + len(self.earlier)
        try:
            self.steps(messages, data)
        except _Stop as stop:
            if stop.reason in ("answered", "awaiting_approval"):
                self.result.turn = messages[begins:]
            raise

    def steps(self, messages: list[Message], data: dict[str, Any] | None) -> None:
        if self.memory:
            messages.extend(self.memory_turn())
        if data is not None:
            messages.extend(self.data_turn(data))
        while True:
            provider = self.choose()
            if self.result.steps >= self.limits.max_steps:
                self.trace.emit(Blocked, what="limit", detail="max steps reached")
                raise _Stop("limit_reached", "the run reached its step limit")
            self.check_time()

            self.result.steps += 1
            reply = self.model_turn(provider, messages, self.result.steps)
            if reply is None:
                if self.too_long:
                    messages.append(
                        UserMessage(
                            content="Your last reply was too long and was cut off."
                            " Reply again, and keep it short."
                        )
                    )
                else:
                    messages.append(
                        UserMessage(content="Your last reply could not be read. Reply again.")
                    )
                continue

            if not reply.tool_calls:
                answer = strip_controls("".join(part.text for part in reply.content or []))
                if not answer.strip():
                    raise _Stop("error", "the model replied with nothing")
                if self.agent.finishes_with_tool:
                    messages += [self.history(reply), self.ask_for_a_tool()]
                    continue
                self.result.answer = answer
                messages.append(self.history(reply))
                raise _Stop("answered")

            if len(reply.tool_calls) > self.limits.max_tool_calls_per_step:
                for call in reply.tool_calls:
                    self.emit_tool_call(call)
                detail = f"{len(reply.tool_calls)} tool calls in one step"
                self.trace.emit(Blocked, what="limit", detail=detail)
                raise _Stop("limit_reached", detail)

            ids = [call.id for call in reply.tool_calls]
            if len(set(ids)) != len(ids) or self.seen_call_ids.intersection(ids):
                # Results are matched to calls by id, so a repeat would misattribute them.
                for call in reply.tool_calls:
                    self.emit_tool_call(call)
                self.trace.emit(
                    ErrorEvent,
                    where="model_output",
                    message="repeated tool call id",
                    recoverable=self.malformed < 1,
                )
                self.count_malformed("repeated tool call id")
                messages.append(UserMessage(content="Your last reply repeated a tool call id."))
                continue
            self.seen_call_ids.update(ids)

            # Every call gets a result, so the conversation stays valid for the next model call.
            messages.append(self.history(reply))
            self.run_calls(reply.tool_calls, messages)


def settled(turn: Sequence[Message], status: Became) -> list[Message]:
    """The messages of a run that ended in a proposal, with what became of it since. The run left
    it waiting, and the next turn of a conversation would go on believing that."""
    if status not in get_args(Became):  # it reaches the model without the scanner
        raise ValueError("no such outcome")
    said = list(turn)
    if said and isinstance(last := said[-1], ToolMessage):
        now = DocumentContent(document=Document(data={"status": status}))
        said[-1] = ToolMessage(tool_call_id=last.tool_call_id, content=[now])
    return said


def _check_boundary(
    agent: AgentSpec, tools: dict[str, AnyTool], context: ToolContext, trace: TraceWriter
) -> None:
    """The agent's tool list is the boundary, so the loop enforces it. A caller's bug, so it raises
    before anything runs: this is the one case where run_agent does raise."""
    if frozenset(tools) != agent.tools:
        raise ValueError(f"agent {agent.name}: tools must be exactly its declared tools")
    for name, tool in tools.items():
        if name != tool.name:
            raise ValueError(f"tool registered as {name} is named {tool.name}")
    if (context.agent, context.pack) != (agent.name, agent.pack):
        raise ValueError(f"context is for {context.agent}, not agent {agent.name}")
    if context.run_id != trace.run_id:
        raise ValueError("the trace belongs to a different run")


def run_agent(
    agent: AgentSpec,
    tools: dict[str, AnyTool],
    provider: ModelProvider,
    user_input: str,
    context: ToolContext,
    trace: TraceWriter,
    authorize: Authorizer,
    *,
    router: ModelRouter | None = None,
    route_reason: str = "agent_default",
    surface: str = "cli",
    eval_mode: bool = False,
    limits: Limits | None = None,
    budget_ok: Callable[[], bool] = lambda: True,
    clock: Callable[[], float] = time.monotonic,
    memory: Sequence[MemoryNote] = (),
    data: dict[str, Any] | None = None,
    done: Sequence[tuple[str, str]] = (),
    begin: Callable[[], None] | None = None,
    store: StoreProposal | None = None,
    end: EndRun | None = None,
    stopped: Callable[[], bool] = lambda: False,
    earlier: Sequence[Message] = (),
    about: dict[str, Any] | None = None,
) -> RunResult:
    """Run one agent on one question.

    `begin`, `store` and `end` are the rest of what `authorize` belongs to: they mint the run's
    tokens, store its proposals and revoke the tokens. Without `store`, a proposal is only returned.
    `data` is what a job works on. The model gets it as a document, checked like a tool result.
    `done` is what code did to make it: a name and what it found, for the trace alone.
    With `router`, it picks the model for each call and `provider` is not used.
    `stopped` says whether a person wants it to stop. It is asked between model calls and between
    tool calls, because a call that has started can't be interrupted.
    `earlier` is the `turn` of each run before this one in a conversation, one after the other.
    `about` is what the person has in front of them and asks about. The model gets it as a document
    before the question, checked like a tool result.

    Nothing the model, a tool, or the authorizer does escapes as an exception, and a run_end is
    always attempted. Only a wrong setup (see _check_boundary) or an interrupt such as Ctrl-C is
    raised, and an interrupt still gets its run_end first.
    """
    _check_boundary(agent, tools, context, trace)
    router = router or OneModel(provider, trace, route_reason, budget_ok)
    run = _Run(
        agent,
        tools,
        router,
        context,
        trace,
        authorize,
        limits or Limits(),
        clock,
        memory,
        store,
        end,
        stopped,
        earlier,
    )
    result = run.result
    try:
        trace.emit(
            RunStart,
            session_id=context.session_id,
            membership_id=context.membership_id,
            role=context.role,
            surface=surface,
            agent=agent.name,
            pack=agent.pack,
            user_input=user_input,
            harness_version=redoubt.__version__,
            eval_mode=eval_mode,
            kind="question" if data is None and about is None else "job",
        )
        if begin is not None:
            begin()
        run.trace_done(done)
        run.loop(user_input, data, about)
    except _Stop as stop:
        result.stop_reason = stop.reason
        result.error = strip_controls(stop.error) if stop.error else None
        if stop.reason == "error" and result.error:
            _emit_quietly(trace, where="loop", message=result.error)
    except AccessError as exc:
        result.stop_reason = "error"
        result.error = strip_controls(str(exc))
        _emit_quietly(trace, where="access", message=result.error)
    except Exception as exc:  # a harness or handler bug: end the run cleanly, with a record
        result.stop_reason = "error"
        result.error = f"internal error: {type(exc).__name__}"
        described = type(exc).__name__ if run.private_seen else _describe(exc)
        _emit_quietly(trace, where="harness", message=described)
    except BaseException:  # Ctrl-C and friends: record it, then let it through
        result.stop_reason = "error"
        result.error = "interrupted"
        raise
    finally:
        result.notices, result.rules_only = list(router.notices), router.rules_only
        if run.removed:
            result.notices.append(_not_shown(len(run.removed)))
        _finish(run)
    return result


def _not_shown(count: int) -> str:
    """The scanner can be wrong, so a person hears that the answer may rest on less."""
    texts = "1 text" if count == 1 else f"{count} texts"
    return (
        f"The model was not shown {texts} that looked like an instruction to it."
        " The trace says where."
    )


def _describe(exc: Exception) -> str:
    try:
        return repr(exc)
    except Exception:  # a broken __repr__ must not take the run down with it
        return type(exc).__name__


def _describe_safely(exc: Exception) -> str:
    """Our own words, or only the type: a database's words can quote its data."""
    return str(exc) if isinstance(exc, AccessError) else type(exc).__name__


def _emit_quietly(trace: TraceWriter, where: str, message: str) -> None:
    with contextlib.suppress(Exception):  # if the trace itself failed, _finish reports it
        trace.emit(ErrorEvent, where=where, message=message, recoverable=False)


def _waiting(run: _Run) -> str:
    """A stored proposal has its own trace event and needs a decision, even if the run failed."""
    return f"A proposed change was saved and is waiting: {', '.join(map(str, run.stored))}"


def _finish(run: _Run) -> None:
    """End the run's access, then write run_end. A proposal only survives a run that ended by
    proposing."""
    result = run.result
    if run.end is not None:
        try:
            run.end(result.stop_reason, run.tokens_in, run.tokens_out)
        except Exception as exc:  # the tokens expire by themselves, so the answer still stands
            _emit_quietly(run.trace, where="access", message=_describe_safely(exc))
    if run.stored and result.stop_reason != "awaiting_approval":
        result.error = f"{result.error or result.stop_reason}. {_waiting(run)}"
    if result.stop_reason != "awaiting_approval":
        result.proposals = []
    try:
        latency_ms = int((run.clock() - run.started) * 1000)
    except Exception:
        latency_ms = 0
    try:
        run.trace.emit(
            RunEnd,
            stop_reason=result.stop_reason,
            error=result.error,
            answer=run.traced_prose(result.answer),
            steps=result.steps,
            tool_calls=result.tool_calls,
            tokens_in=run.tokens_in,
            tokens_out=run.tokens_out,
            latency_ms=latency_ms,
        )
    except Exception as exc:
        # No record means it did not happen, so the caller must not act on this run's outcome.
        result.stop_reason = "error"
        result.error = f"the trace could not be written: {type(exc).__name__}"
        if run.stored:
            result.error += f". {_waiting(run)}"
        result.answer = None
        result.proposals = []
        result.outcomes = []
