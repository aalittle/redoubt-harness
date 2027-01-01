"""What the app gives the harness: its tables, agents, page and score, and what it can change."""

from collections.abc import Callable
from datetime import date
from pathlib import Path

from home_maintenance.adviser import adviser_tools, house_adviser, house_explainer
from home_maintenance.agent import PACK, home_agent, tools_for
from home_maintenance.asking import HouseReader
from home_maintenance.chat import chat
from home_maintenance.deciding import KINDS as DECIDED
from home_maintenance.house import READ_ROLE, as_read_role
from home_maintenance.log import KINDS as ADDED
from home_maintenance.purpose import purpose
from home_maintenance.reminders import REMIND
from home_maintenance.score import measure_house, measure_questions
from home_maintenance.screen import build_surface
from redoubt.app import AgentSpec, DbSettings, PackDb, PackSpec, ToolResult, load_settings


def build_pack(
    settings: DbSettings | None = None, today: Callable[[], date] = date.today
) -> PackSpec:
    where = settings or load_settings()

    def run(sql: str) -> ToolResult:
        return as_read_role(where, sql)

    def jobs() -> list[tuple[str, str]]:
        """Each thing in the log, and its work. One with only repairs has no work here."""
        found: list[tuple[str, str]] = []
        for sql in (
            "SELECT item, job FROM home.jobs ORDER BY item, id",
            "SELECT DISTINCT item, '' FROM home.repairs ORDER BY item",
        ):
            if (table := run(sql).table) is not None:
                found += [(row[0] or "", row[1] or "") for row in table.rows]
        return found

    reader = HouseReader(jobs, run, today)
    house_reader = AgentSpec(
        name="house_reader",
        pack=PACK,
        description="Answers questions about the house log. It has no tools and changes nothing.",
        instructions="Say that you can't answer without the house log.",
        tools=frozenset(),
        reader=reader,
    )
    return PackSpec(
        name=PACK,
        read_schema="home",
        tools=[*tools_for(None), *adviser_tools(None)],
        agents=[house_reader, home_agent(), house_adviser(), house_explainer()],
        proposal_kinds=(REMIND, *ADDED.values(), *DECIDED.values()),
        surface=build_surface(run, today, reader),
        purpose=purpose(run),
        chat=chat(run, today),
    )


DB = PackDb(
    name=PACK,
    migrations_dir=Path(__file__).parent / "migrations",
    read_role=READ_ROLE,
    read_schema="home",
    build=build_pack,
    evals={"house": measure_house, "house_questions": measure_questions},
)
