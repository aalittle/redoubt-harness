"""Questions about the house, read by rules and answered with SQL. No model is needed.

A rule answers only when it knows every word. "What is the most important thing to fix next?" is no
list of what is due, so a word that is left over sends the question to the adviser (`adviser.py`).

The harness shows how each question was read, and a person can correct it.
"""

import re
from collections.abc import Callable, Mapping, Sequence
from datetime import date

from home_maintenance.costs import ABOUT_COST
from redoubt.app import CorrectionError, Reading, ReadingField, Source, ToolResult

# In words: "due in 15 days" can't be read wrong, and -15 days late can.
JOBS = (
    "SELECT item, job, last_done, 'every ' || every_days || ' days' AS how_often,"
    " CASE WHEN late IS NULL THEN 'never done' WHEN late = 0 THEN 'due today'"
    " WHEN late = 1 THEN '1 day late' WHEN late > 0 THEN late || ' days late'"
    " WHEN late = -1 THEN 'due in 1 day' ELSE 'due in ' || -late || ' days' END AS when_due"
    " FROM (SELECT *, DATE '{today}' - last_done - every_days AS late FROM home.jobs) jobs{where}"
)
MOST_LATE = " ORDER BY late DESC NULLS FIRST"
# What can be asked, the words that ask for it, and the query. The first that fits is taken.
# A total of costs is no plain list, so the adviser answers it (`adviser.py`).
ABOUT: Mapping[str, tuple[Sequence[str], str]] = {
    "noticed": (
        ("noticed", "notice", "note", "wrong with"),
        "SELECT item, noticed_on, said FROM home.noticed{where} ORDER BY noticed_on DESC",
    ),
    # Fixed ones are in the list too, and it says so. "Which were done?" is then answered as well.
    "repairs": (
        ("repair",),
        "SELECT item, repair, noticed_on, estimate, CASE WHEN NOT fixed THEN 'open'"
        " WHEN fixed_on IS NULL THEN 'fixed' ELSE 'fixed ' || fixed_on END AS status"
        " FROM home.repairs{where} ORDER BY fixed, id",
    ),
    "work done": (
        ("last done", "history", "when did", "when was"),
        "SELECT item, job, done_on, cost FROM home.work{where} ORDER BY done_on DESC",
    ),
    "late work": (
        ("late", "overdue"),
        JOBS + "{and} (late IS NULL OR late > 0)" + MOST_LATE,
    ),
    "all work": (
        ("due", "jobs"),
        JOBS + MOST_LATE,
    ),
}
# Words that change nothing about which list is asked for. "Not" and "should" are not among them.
PLAIN_WORDS = """
a about all an and any are at be been being can could did do does done due every everything for
had has have history home house how i in is it job jobs last late list log maintenance many me
most my next note notice noticed now of on open our overdue repair repairs right s show so somebody
someone something tell that the there these thing things this to today us was we were
what when which with work wrong yet you
"""
PLAIN = frozenset(PLAIN_WORDS.split())
FIELDS = {"about": f"one of: {', '.join(ABOUT)}", "item": "a thing in the house, or any"}


def quoted(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def has(words: str, asked: str) -> bool:
    """Whole words, or their plural: "late" isn't in "calculate"."""
    return re.search(rf"\b{re.escape(words)}s?\b", asked) is not None


def same_word(one: str, other: str) -> bool:
    """ "Cleaned" is "clean", and "changed" is "change"."""
    short = min(len(one), len(other))
    alike = next((at for at in range(short) if one[at] != other[at]), short)
    return short >= 3 and alike >= max(3, short - 1) and abs(len(one) - len(other)) <= 3


def left_over(asked: str, about: str, item: str, jobs: Sequence[str]) -> list[str]:
    """The words of a question that no rule knows, so that none is passed over without a word."""
    if about == "work done":  # the list has the cost of each time in it
        asked = re.sub(r"\bhow much\b", " ", ABOUT_COST.sub(" ", asked))
    if item != "any":
        asked = re.sub(rf"\b{re.escape(item.lower().removesuffix('s'))}s?\b", " ", asked)
    work = {word for job in jobs for word in re.findall(r"\w+", job.lower())} - PLAIN
    return [
        word
        for word in dict.fromkeys(re.findall(r"\w+", asked))
        if word not in PLAIN and not any(same_word(word, one) for one in work)
    ]


class HouseReader:
    def __init__(
        self,
        jobs: Callable[[], Sequence[tuple[str, str]]],  # each item, and its work
        run: Callable[[str], ToolResult],
        today: Callable[[], date],
    ) -> None:
        self._jobs, self._run, self._today = jobs, run, today

    def fields(self) -> Mapping[str, str]:
        return FIELDS

    def read(self, question: str, corrections: Mapping[str, str]) -> Reading:
        asked, jobs = question.lower(), self._jobs()
        items = list(dict.fromkeys(item for item, _ in jobs))
        fits = [one for one, (words, _) in ABOUT.items() if any(has(w, asked) for w in words)]
        if ABOUT_COST.search(question):  # the only list with costs in it
            fits = [one for one in fits if one == "work done"]
        if "due" not in asked and len(fits) > 1:  # "late jobs" are the late ones
            fits = [one for one in fits if one != "all work"]
        two = len(fits) > 1 and fits != ["late work", "all work"]
        about = "" if two else next(iter(fits), "")
        item = next((one for one in items if has(one.lower().removesuffix("s"), asked)), "any")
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
        # A person who changes the reading has seen it, so then it is what they mean.
        if not corrections and (
            unknown := left_over(asked, about, item, [job for one, job in jobs if one == item])
        ):
            words = ", ".join(f"“{word}”" for word in unknown)
            why = (
                f"what this means here: {words}. A rule can say what is late, due, done or noticed"
            )
            return Reading(fields, None, (why,))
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
