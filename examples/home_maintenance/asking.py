"""Questions about the house, read by rules and answered with SQL. No model is needed.

The harness shows how each question was read, and a person can correct it.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from datetime import date

from home_maintenance.costs import ABOUT_COST
from redoubt.app import CorrectionError, Reading, ReadingField, Source, ToolResult

# What can be asked, the words that ask for it, and the query. The first that fits is taken.
# A total of costs is no plain list, so the adviser answers it (`adviser.py`).
ABOUT: Mapping[str, tuple[Sequence[str], str]] = {
    "noticed": (
        ("noticed", "note", "wrong with"),
        "SELECT item, noticed_on, said FROM ask.noticed{where} ORDER BY noticed_on DESC",
    ),
    "work done": (
        ("last done", "history", "when did", "when was"),
        "SELECT item, job, done_on, cost FROM ask.work{where} ORDER BY done_on DESC",
    ),
    "late work": (
        ("late", "overdue"),
        "SELECT item, job, last_done, every_days,"
        " DATE '{today}' - last_done - every_days AS days_late"
        " FROM ask.jobs{where}{and} (last_done IS NULL OR DATE '{today}' > last_done + every_days)"
        " ORDER BY days_late DESC NULLS FIRST",
    ),
    "all work": (
        ("due", "next", "jobs"),
        "SELECT item, job, last_done, every_days,"
        " DATE '{today}' - last_done - every_days AS days_late"
        " FROM ask.jobs{where} ORDER BY days_late DESC NULLS FIRST",
    ),
}
FIELDS = {"about": f"one of: {', '.join(ABOUT)}", "item": "a thing in the house, or any"}


def quoted(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def has(words: str, asked: str) -> bool:
    """Whole words, or their plural: "late" isn't in "calculate"."""
    return re.search(rf"\b{re.escape(words)}s?\b", asked) is not None


class HouseReader:
    def __init__(
        self,
        items: Callable[[], Sequence[str]],
        run: Callable[[str], ToolResult],
        today: Callable[[], date],
    ) -> None:
        self._items, self._run, self._today = items, run, today

    def fields(self) -> Mapping[str, str]:
        return FIELDS

    def read(self, question: str, corrections: Mapping[str, str]) -> Reading:
        asked, items = question.lower(), self._items()
        fits = [one for one, (words, _) in ABOUT.items() if any(has(w, asked) for w in words)]
        if ABOUT_COST.search(question):  # the only list with costs in it
            fits = [one for one in fits if one == "work done"]
        about = next(iter(fits), "")
        item = next((one for one in items if has(one.lower().rstrip("s"), asked)), "any")
        found: dict[str, tuple[str, Source]] = {
            "about": (about or "not said", "question" if about else "default"),
            "item": (item, "default" if item == "any" else "question"),
        }
        allowed = {"about": [*ABOUT], "item": ["any", *items]}
        for name, value in corrections.items():
            if value not in allowed[name]:
                raise CorrectionError(f"{name} can't be '{value}'. {FIELDS[name]}")
            found[name] = (value, "correction")
        fields = tuple(ReadingField(name, *one) for name, one in found.items())
        if found["about"][0] not in ABOUT:
            return Reading(fields, None, ("whether you ask what is due, was done, or was noticed",))
        item = found["item"][0]
        where = "" if item == "any" else f" WHERE item = {quoted(item)}"
        sql = ABOUT[found["about"][0]][1]
        return Reading(
            fields,
            sql.replace("{today}", str(self._today()))
            .replace("{and}", " AND" if where else " WHERE")
            .replace("{where}", where),
        )

    def run(self, sql: str) -> ToolResult:
        return self._run(sql)
