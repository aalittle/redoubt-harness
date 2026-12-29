"""How the garden app answers a question: with rules that build SQL, or with a model's own SQL."""

from collections.abc import Callable, Mapping, Sequence

from pydantic import BaseModel, ConfigDict

from redoubt.app import (
    CorrectionError,
    DbSettings,
    QueryError,
    QueryResult,
    QueryTimedOut,
    QueryUnavailable,
    Reading,
    ReadingField,
    ReadingUnavailable,
    ReadLogin,
    Source,
    Table,
    Tool,
    ToolContext,
    ToolError,
    ToolResult,
    run_generated_sql,
)

READ_ROLE = "redoubt_ask"
KINDS = {"total": "SUM(amount)", "count": "COUNT(*)"}
FIELDS = {"kind": "total or count", "crop": "a crop, or any", "bed": "a bed, or any"}


class Garden:
    """The names that a question can hold, and the way to run SQL as the read role. The names are
    read when it is made, as an app's are."""

    def __init__(
        self, settings: DbSettings | None, run_sql: Callable[[str], QueryResult] | None = None
    ) -> None:
        def as_read_role(sql: str) -> QueryResult:
            assert settings is not None
            return run_generated_sql(ReadLogin(settings, READ_ROLE), READ_ROLE, sql)

        self._run_sql = run_sql or as_read_role
        self.names: dict[str, list[str]] = {"crop": [], "bed": []}
        self.unavailable: str | None = None
        if settings is None:
            return
        try:
            for name in self.names:
                found = self.run(f"SELECT DISTINCT name FROM ask.{name}s ORDER BY name")
                assert found.table is not None
                self.names[name] = [str(row[0]) for row in found.table.rows]
        except ToolError as error:
            self.unavailable = f"could not read the names in your garden: {error}"

    def fields(self) -> Mapping[str, str]:
        return FIELDS

    def read(self, question: str, corrections: Mapping[str, str]) -> Reading:
        if self.unavailable is not None:
            raise ReadingUnavailable(self.unavailable)
        words = question.lower()
        kind = "count" if "how many" in words else "total"
        known = "how many" in words or "how much" in words or "total" in words
        found: dict[str, tuple[str, Source]] = {"kind": (kind, "question" if known else "default")}
        for field, names in self.names.items():
            said = next((name for name in names if name.lower() in words), None)
            found[field] = ("any", "default") if said is None else (said, "question")
        for field, value in corrections.items():
            allowed = KINDS if field == "kind" else ["any", *self.names[field]]
            if value not in allowed:
                raise CorrectionError(f"{field} can't be '{value}'")
            found[field] = (value, "correction")
        fields = tuple(ReadingField(name, *one) for name, one in found.items())
        if found["kind"][1] == "default":
            return Reading(fields, None, ("whether to add up or to count",))
        where = [
            f"{field} = '{value.replace("'", "''")}'"
            for field, (value, _) in found.items()
            if field != "kind" and value != "any"
        ]
        only = f" WHERE {' AND '.join(where)}" if where else ""
        return Reading(fields, f"SELECT {KINDS[found['kind'][0]]} FROM ask.harvests{only}")

    def run(self, sql: str) -> ToolResult:
        try:
            result = self._run_sql(sql)
        except QueryTimedOut:
            raise ToolError("the database took too long. Try again.") from None
        except QueryError as error:
            outage = isinstance(error, QueryUnavailable)
            raise ToolError(str(error), blocked=error.blocked, outage=outage) from None
        columns = tuple(column.name for column in result.columns)
        rows: Sequence[Sequence[str | None]] = result.rows
        return ToolResult(
            data={"columns": list(columns), "rows": [list(row) for row in rows]},
            summary=sql,
            row_count=len(rows),
            truncated=result.truncated,
            table=Table(columns, tuple(result.rows)),
        )


class SqlArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sql: str


def ask_garden(garden: Garden) -> Tool[SqlArgs]:
    def run(_: ToolContext, arguments: SqlArgs) -> ToolResult:
        return garden.run(arguments.sql)

    everyone = frozenset({"owner", "viewer"})
    about = "Run one SELECT on ask.harvests."
    return Tool("ask_garden", about, SqlArgs, "read", "household", everyone, run)  # type: ignore[arg-type]
