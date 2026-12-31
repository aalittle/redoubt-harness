"""Which of an app's agents gets an open question: one small choice by a model.

It comes last. A limit that the question meets word for word is refused before it, and an app
calls it only for a question that none of its rules can read. The model chooses among the agents
that the app's `Purpose` names under `Judge` and `Advise`, and its limits. It gets the question
and names from the records, and no other data. It has one tool, which only notes the choice.

It is no security control: whichever agent gets the question has its own tools, and no more.
See docs/adr/0158-a-model-sorts-what-no-rule-can-read.md.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal, cast
from uuid import UUID, uuid4

import psycopg
from pydantic import BaseModel, ConfigDict, Field, create_model

import redoubt
from redoubt.agents import AgentSpec, PackSpec
from redoubt.ask import Caller, run_question
from redoubt.loop import Limits, RunResult
from redoubt.providers.base import ModelProvider
from redoubt.purpose import Advise, Judge, Limit
from redoubt.surface.agent import Cause, Found
from redoubt.tools import Tool, ToolContext, ToolResult
from redoubt.trace import (
    RouteEvent,
    RunEnd,
    RunStart,
    ToolCallEvent,
    ToolResultEvent,
    TraceWriter,
    trace_path,
)

SORTER = "question_sorter"
TO_SORT = Limits(max_steps=2, max_tool_calls_per_step=1, wall_clock_seconds=60.0)

_ASKS = (
    "A person asks a question in an app: {description} You say who should answer it. You don't"
    " answer it. Call sort once.\n{choices}\n- If you are not sure, say {first}."
)
_NOBODY = (
    "{name}: nobody can. Only if the question is just this one, in any words. Never if the person"
    " also says that something is wrong or happening: {question}"
)
# Something follows a mark or a line break, so the text can say more than one thing. An apostrophe,
# a hyphen in a word and a sign of money are no such marks.
_PARTS = re.compile(r"[^\w\s'\u2019$€£-]\W*\w|\s-+\W*\w|\w-+\s+\w|\n\W*\w")


@dataclass(frozen=True)
class Sorted:
    kind: Judge | Advise  # whose agent gets the question. For a limit, the one that got it without
    limit: Limit | None = None  # the model says that the question meets it
    run: RunResult | None = None  # None: there was only one to choose, and no model was asked


def _choices(question: str, pack: PackSpec) -> tuple[dict[str, Judge | Advise | Limit], str]:
    """What the model may say, and what each stands for. The records come first. Then why code left
    the limits out, or nothing.

    It may refuse only a question of one part, with none of the app's urgent words in it. In "I
    smell gas. Which plumber should I call?" the first part matters more, and a small model passed
    over it."""
    if pack.purpose is None:
        raise ValueError(f"pack {pack.name} has no purpose, so nothing says who gets a question")
    named: dict[str, Judge | Advise | Limit] = {}
    for name, sort in (("records", Judge), ("general", Advise)):
        kinds = [one for one in pack.purpose.answers if isinstance(one, sort)]
        named |= {name + (f"_{at}" if at > 1 else ""): one for at, one in enumerate(kinds, 1)}
    if not named:
        raise ValueError(f"the purpose of pack {pack.name} names no agent that a model runs")
    text = re.sub(r"^\W+", "", question)
    if not pack.purpose.limits:
        return named, ""
    if pack.purpose.sounds_urgent(text):
        return named, "left out: the question has an urgent word"
    if _PARTS.search(re.sub(r"(?<=\d)[.,](?=\d)", "", text)):  # $4,000 is one amount
        return named, "left out: the question has more than one part"
    return named | {f"nobody_{at}": one for at, one in enumerate(pack.purpose.limits, 1)}, ""


def _nothing_to_sort(
    question: str, pack: PackSpec, root: Path, caller: Caller, by: str, why: str, eval_mode: bool
) -> None:
    """The trace of limits that were left out where no model runs, because one agent is left."""
    run_id = uuid4()
    with TraceWriter(trace_path(root, run_id, datetime.now(UTC).date()), run_id) as trace:
        trace.emit(
            RunStart,
            session_id=caller.session_id,
            membership_id=caller.membership_id,
            role=caller.role,
            surface=caller.surface,
            agent=SORTER,
            pack=pack.name,
            user_input=question,
            harness_version=redoubt.__version__,
            eval_mode=eval_mode,
            kind="job",
        )
        trace.emit(RouteEvent, route="rules", provider=SORTER, reason=f"only {by} can get it")
        trace.emit(ToolCallEvent, call_id="limits", tool="limits", arguments="", effect="read")
        trace.emit(ToolResultEvent, call_id="limits", ok=True, summary=why, duration_ms=0)
        nothing = dict.fromkeys(("steps", "tokens_in", "tokens_out", "latency_ms"), 0)
        trace.emit(RunEnd, stop_reason="answered", answer=None, tool_calls=1, **nothing)


def _instructions(pack: PackSpec, named: Mapping[str, Judge | Advise | Limit]) -> str:
    """Only words that the harness and the app wrote."""
    about = {agent.name: agent.description for agent in pack.agents}
    lines = [
        _NOBODY.format(name=name, question=one.question)
        if isinstance(one, Limit)
        else f"{name}: {one.gets or about[one.by]}"
        for name, one in named.items()
    ]
    return _ASKS.format(
        description="" if pack.purpose is None else pack.purpose.description,
        choices="\n".join(f"- {one}" for one in lines),
        first=next(iter(named)),
    )


def sort_question(
    question: str,
    pack: PackSpec,
    provider: ModelProvider,
    root: Path,
    *,
    conn: psycopg.Connection[tuple[object, ...]],
    caller: Caller,
    master_key: bytes,
    names: Sequence[str] = (),
    eval_mode: bool = False,
    stopped: Callable[[], bool] = lambda: False,
) -> Sorted:
    """Let the model say who gets the question. `names`: what the app's records are about, such as
    the things in a house. If the model makes no choice, the first agent under `Judge` gets it."""
    named, left_out = _choices(question, pack)
    first = next(one for one in named.values() if not isinstance(one, Limit))
    if len(named) == 1:
        if left_out:
            _nothing_to_sort(question, pack, root, caller, first.by, left_out, eval_mode)
        return Sorted(first)
    chosen: list[Judge | Advise | Limit] = []

    def sort(_: ToolContext, args: BaseModel) -> ToolResult:
        to = str(args.model_dump()["to"])
        chosen.append(named[to])
        one = named[to]
        goes = f"it meets a limit: {one.question}" if isinstance(one, Limit) else f"to {one.by}"
        return ToolResult({"done": True}, summary=goes)

    choice = create_model(
        "SortArgs",
        __config__=ConfigDict(extra="forbid"),
        to=(cast(Any, Literal)[tuple(named)], Field(description="Who should answer the question")),
    )
    tool = Tool(
        "sort",
        "Finish: say who should answer the question.",
        choice,
        "read",
        "household",
        frozenset({"owner", "viewer"}),
        sort,
        ends_run=True,
    )
    sorter = AgentSpec(
        name=SORTER,
        pack=pack.name,
        description="Says which agent of the app gets a question.",
        instructions=_instructions(pack, named),
        tools=frozenset({tool.name}),
        mode="batch",
        temperature=0.0,
        finishes_with_tool=True,
    )
    run, _ = run_question(
        question,
        sorter,
        replace(pack, tools=[tool], proposal_kinds=()),
        provider,
        root,
        conn=conn,
        caller=caller,
        master_key=master_key,
        data={"in the records": list(names)},
        done=[("limits", left_out)] if left_out else (),
        limits=TO_SORT,
        eval_mode=eval_mode,
        stopped=stopped,
    )
    # A run that did not end as it should has no record to rest a refusal on.
    one = chosen[-1] if chosen and run.stop_reason == "answered" else first
    return Sorted(first, one, run) if isinstance(one, Limit) else Sorted(one, None, run)


def limited(limit: Limit, run_id: UUID, note: str = "") -> Found:
    """What the page shows when the model says that the question meets a limit. It can be wrong, so
    the page says which question it took this for. `note`: what the app says first, whoever answers,
    such as a warning."""
    none = Decimal(0)
    return Found(
        run_id,
        "Redoubt can\u2019t answer that",
        [Cause(limit.why, none, "")],
        Cause(
            f"A model took your question for \u201c{limit.question}\u201d If you meant something"
            " else, ask it in other words.",
            none,
            "",
            guess=True,
        ),
        [],
        by_agent=False,
        note=note,
        instead=limit.instead,
    )
