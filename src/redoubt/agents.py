"""Agents and domain packs: the harness knows only these shapes, never a domain.

A pack supplies data and tools for one domain. An agent is a declared specialist built from one
pack's tools. Packs register at startup, and bad declarations stop the harness from starting.
See docs/adr/0005-agents-over-domain-packs.md.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, get_args

from pydantic import BaseModel

from redoubt.approvals import ProposalKind
from redoubt.history import TakenBackBy
from redoubt.people import KINDS
from redoubt.providers.base import Route
from redoubt.purpose import Purpose, check
from redoubt.reading import Reader
from redoubt.surface import PackSurface
from redoubt.tools import Tool, ToolResult

AnyTool = Tool[Any]


_AGENT_NAME = re.compile(r"[a-z][a-z0-9_]*")


class RegistryError(ValueError):
    """A pack or agent declaration is invalid."""


@dataclass(frozen=True)
class MemoryType:
    name: str
    shareable: bool = False  # may a member share it across their agents?
    retention_days: int | None = None  # None: keep until deleted
    label: str = ""  # what a person calls one of these. Empty: its name


@dataclass(frozen=True)
class RoutingPolicy:
    """Which routes this agent may use, cheapest first. The harness supplies the mechanism."""

    routes: tuple[Route, ...] = ("local",)


@dataclass(frozen=True)
class AgentSpec:
    name: str
    pack: str
    description: str
    instructions: str  # harness-written system text; never member data
    tools: frozenset[str]
    mode: Literal["chat", "batch"] = "chat"
    routing: RoutingPolicy = field(default_factory=RoutingPolicy)
    memory_reads: frozenset[str] = frozenset()
    memory_writes: frozenset[str] = frozenset()
    evals: str | None = None
    temperature: float = 0.3
    # Reads the question in code before any model, and builds the SQL from that reading. When
    # set, `redoubt ask` uses it unless the person asks for model-written SQL. ADR 0012.
    reader: Reader | None = None
    # True: it is done only when a tool ends the run or proposes something. The app reads the
    # answer there, so a reply in plain text is a mistake, and gets the one repair (section 3).
    finishes_with_tool: bool = False


@dataclass(frozen=True)
class Undo:
    """The form that takes a saved change back, with the change's id in its field `change`. It says
    itself when it no longer can."""

    form: str
    kinds: Sequence[str]  # of these proposals
    by: TakenBackBy  # what the form proposes


@dataclass(frozen=True)
class Check[ArgsT: BaseModel]:
    """Something about the records that the app works out in code, for the chat. It only reads. The
    `summary` of what it returns is the line that the person sees, and its `table` stands under
    it."""

    name: str
    about: str  # what it works out, and for which questions, in words for the model
    args_model: type[ArgsT]
    run: Callable[[ArgsT], ToolResult]


@dataclass(frozen=True)
class Lead:
    """Where an answer leads that came from one view or check: a button to the page that has those
    records, and what people often ask next. A question goes to the model only if they press it."""

    screen: str  # its name, as in the address
    button: str  # what the button says, such as "Open the work list"
    pick: str | None = None  # what the lists of that page are set to
    ask: Sequence[str] = ()


@dataclass(frozen=True)
class ChatPart:
    """What a pack adds to the open chat. See docs/adr/0161-the-model-leads-the-chat.md."""

    run: Callable[[str], ToolResult]  # one query, as the pack's read role: `read_only`
    tables: Mapping[str, str]  # each view a query can read, and what the model must know about it
    # The proposal kinds that the chat may propose, and when to. Not one that is left out.
    changes: Mapping[str, str] = field(default_factory=dict[str, str])
    checks: Sequence[Check[Any]] = ()  # beside the queries, for what code works out better
    skills: Path | None = None  # a folder with one folder for each skill, with a SKILL.md in it
    examples: Sequence[str] = ()
    undo: Undo | None = None  # how a change that was saved from the chat is taken back
    leads: Mapping[str, Lead] = field(
        default_factory=dict[str, Lead]
    )  # by view, as in `tables`, or check


@dataclass(frozen=True)
class PackSpec:
    name: str
    read_schema: str  # the only schema this pack's generated SQL can see
    migrations_dir: Path | None = None
    tools: Sequence[AnyTool] = ()
    proposal_kinds: Sequence[ProposalKind[Any]] = ()  # every write this pack can propose
    surface: PackSurface | None = None  # what it adds to the web UI
    memory_types: Sequence[MemoryType] = ()
    agents: Sequence[AgentSpec] = ()
    supports_synthetic: bool = False  # may its agents use the API route at all?
    purpose: Purpose | None = None  # what it answers and what it won't. None: it doesn't say
    chat: ChatPart | None = None  # what it adds to the open chat. None: nothing


class Registry:
    """Every pack, tool, and agent the harness knows about. All checks happen in add_pack."""

    def __init__(self, builtin_tools: Sequence[AnyTool] = ()) -> None:
        self._builtin = {tool.name: tool for tool in builtin_tools}
        self._packs: dict[str, PackSpec] = {}
        self._agents: dict[str, AgentSpec] = {}
        # The harness's own first. No agent is given it: a run gets only its pack's kinds.
        self._kinds: dict[str, ProposalKind[Any]] = {kind.name: kind for kind in KINDS}

    def add_pack(self, pack: PackSpec) -> None:
        from redoubt.memory import KIND as MEMORY_KIND  # it needs what is above
        from redoubt.memory import memory_kind

        if pack.name in self._packs:
            raise RegistryError(f"pack {pack.name} is already registered")

        pack_tools = [tool.name for tool in pack.tools]
        if len(pack_tools) != len(set(pack_tools)):
            raise RegistryError(f"pack {pack.name} declares a tool name twice")
        if clash := set(pack_tools) & set(self._builtin):
            raise RegistryError(f"pack {pack.name} redefines built-in tools: {sorted(clash)}")

        # A proposal is stored with its kind's name only, so two packs can't share one.
        kinds = [kind.name for kind in pack.proposal_kinds]
        if len(kinds) != len(set(kinds)):
            raise RegistryError(f"pack {pack.name} declares a proposal kind twice")
        # But for notes: every pack that has some declares the one way to write them.
        types = [kind for one in self._packs.values() for kind in one.memory_types]
        notes = MEMORY_KIND in kinds and bool(types) and bool(pack.memory_types)
        if clash := set(kinds) & set(self._kinds) - ({MEMORY_KIND} if notes else set()):
            raise RegistryError(f"pack {pack.name} redefines proposal kinds: {sorted(clash)}")

        memory_types = {memory.name for memory in pack.memory_types}
        read = {name for agent in pack.agents for name in agent.memory_reads}
        if unread := memory_types - read:  # a note nobody reads is kept for nothing
            raise RegistryError(f"pack {pack.name}: no agent reads {sorted(unread)}")
        # An agent reads notes by the name of their type, so it would read the other app's.
        for other in self._packs.values():
            if clash := memory_types & {memory.name for memory in other.memory_types}:
                raise RegistryError(
                    f"packs {other.name} and {pack.name} both have memory types: {sorted(clash)}"
                )
        names = [agent.name for agent in pack.agents]
        if len(names) != len(set(names)):
            raise RegistryError(f"pack {pack.name} declares an agent name twice")
        for agent in pack.agents:
            self._check_agent(agent, pack, set(pack_tools), memory_types)

        if pack.purpose is not None and (wrong := check(pack.purpose, pack)) is not None:
            raise RegistryError(f"the purpose of pack {pack.name}: {wrong}")

        if pack.chat is not None:
            known = {*pack.chat.tables, *(check.name for check in pack.chat.checks)}
            if unknown := set(pack.chat.leads) - known:
                raise RegistryError(
                    f"the chat of pack {pack.name} leads on from what it can't use:"
                    f" {sorted(unknown)}"
                )

        # Only store anything once every check has passed.
        self._packs[pack.name] = pack
        self._agents.update({agent.name: agent for agent in pack.agents})
        self._kinds.update({kind.name: kind for kind in pack.proposal_kinds})
        if notes:  # each pack's own refuses the types of the others
            self._kinds[MEMORY_KIND] = memory_kind([*types, *pack.memory_types])

    def _check_agent(
        self, agent: AgentSpec, pack: PackSpec, pack_tools: set[str], memory_types: set[str]
    ) -> None:
        where = f"agent {agent.name}"
        if agent.name in self._agents:
            raise RegistryError(f"{where} is already registered by another pack")
        if agent.pack != pack.name:
            raise RegistryError(f"{where} says pack {agent.pack} but is in pack {pack.name}")
        if not _AGENT_NAME.fullmatch(agent.name):  # and so never "*", which stands for the member
            raise RegistryError(f"{where}: an agent's name must be lowercase snake case")
        if unknown := agent.tools - pack_tools - set(self._builtin):
            raise RegistryError(f"{where} uses tools outside its pack: {sorted(unknown)}")
        if agent.finishes_with_tool:
            all_tools = {**self._builtin, **{tool.name: tool for tool in pack.tools}}
            if not any(all_tools[name].finishes for name in agent.tools):
                raise RegistryError(f"{where} finishes with a tool, but none of its tools can")
        if unknown := (agent.memory_reads | agent.memory_writes) - memory_types:
            raise RegistryError(f"{where} uses unknown memory types: {sorted(unknown)}")
        # Type hints aren't checked at run time, so "API" would otherwise slip past the check below.
        if not set(agent.routing.routes) <= set(get_args(Route)):
            raise RegistryError(f"{where} has unknown routes: {agent.routing.routes}")
        if "local" not in agent.routing.routes:  # a run must have somewhere to step down to
            raise RegistryError(f"{where} must allow the local route")
        if agent.mode not in ("chat", "batch"):
            raise RegistryError(f"{where} has unknown mode {agent.mode}")
        if "api" in agent.routing.routes and not pack.supports_synthetic:
            raise RegistryError(f"{where} allows the API route, but its pack has no synthetic data")

    def agent(self, name: str) -> AgentSpec:
        try:
            return self._agents[name]
        except KeyError:
            raise RegistryError(f"unknown agent {name}") from None

    def pack(self, name: str) -> PackSpec:
        try:
            return self._packs[name]
        except KeyError:
            raise RegistryError(f"unknown pack {name}") from None

    @property
    def proposal_kinds(self) -> dict[str, ProposalKind[Any]]:
        return dict(self._kinds)

    def tools_for(self, agent: AgentSpec) -> dict[str, AnyTool]:
        """Exactly the tools this agent may call. Anything else does not exist for its run."""
        available = {**self._builtin, **{t.name: t for t in self.pack(agent.pack).tools}}
        return {name: available[name] for name in sorted(agent.tools)}
