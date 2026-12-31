"""What the garden app tells the harness: its tables, its agents, its screens and kinds of notes."""

from pathlib import Path

from garden.asking import READ_ROLE, Garden, ask_garden
from garden.kinds import KINDS, MEMORY_TYPES
from garden.surface import build_surface
from redoubt.app import (
    AgentSpec,
    ChatPart,
    DbSettings,
    PackDb,
    PackSpec,
    RoutingPolicy,
    load_settings,
    suggest_tool,
)
from redoubt.app.evals import EvalRun, Score

TABLES = {
    "ask.harvests": "what was picked. Columns: id, amount (kilograms), note, crop, bed",
    "ask.beds": "the beds. Columns: id, name, kind",
}
_TYPE_NAMES = frozenset(kind.name for kind in MEMORY_TYPES)

NOTE_TAKER = AgentSpec(
    name="note_taker",
    pack="garden",
    description="Suggests notes to remember.",
    instructions="Suggest a note.",
    tools=frozenset({"suggest_memory"}),
    memory_writes=_TYPE_NAMES,
)
SORTER = AgentSpec(
    name="sorter",
    pack="garden",
    description="Answers in words alone, for the queue and the screens.",
    instructions="Answer.",
    tools=frozenset(),
)


def gardener(garden: Garden) -> AgentSpec:
    return AgentSpec(
        name="gardener",
        pack="garden",
        description="Answers questions about the garden.",
        instructions="Answer.",
        tools=frozenset({"ask_garden"}),
        temperature=0.0,
        reader=garden,
        routing=RoutingPolicy(("local", "api")),
        memory_reads=_TYPE_NAMES,
    )


def build_pack(settings: DbSettings | None = None) -> PackSpec:
    garden = Garden(settings or load_settings())
    return PackSpec(
        name="garden",
        read_schema="ask",
        supports_synthetic=True,
        tools=[ask_garden(garden), suggest_tool(MEMORY_TYPES, for_agent="gardener")],
        agents=[gardener(garden), NOTE_TAKER, SORTER],
        proposal_kinds=tuple(KINDS.values()),
        memory_types=MEMORY_TYPES,
        surface=build_surface(),
        chat=ChatPart(run=garden.run, tables=TABLES),
    )


def measure_beds(run: EvalRun) -> list[Score]:
    """A database of its own, looked at with the app's own SQL."""
    with run.database() as settings:
        found = Garden(settings).run("SELECT COUNT(*) FROM ask.harvests")
    assert found.table is not None
    count = found.table.rows[0][0]
    run.data["beds"] = {"harvests": count}
    return [Score("beds", "harvests in a new garden", str(count), "0", count == "0")]


def measure_words(run: EvalRun) -> list[Score]:
    if run.provider is None:
        return []
    return [Score("words", "asked", run.provider.name, "1", False, ["bed\x1b[2J one"])]


DB = PackDb(
    name="garden",
    migrations_dir=Path(__file__).parent / "migrations",
    read_role=READ_ROLE,
    read_schema="ask",
    build=build_pack,
    evals={"beds": measure_beds, "words": measure_words},
)
