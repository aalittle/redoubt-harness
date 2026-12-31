"""Questions for the open chat, and what a right answer must hold. `docs/spikes/open-chat.md` has
the scores. The questions were written before the chat was first asked any of them.

Words are a lenient judge, so somebody also has to read each answer.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

GROUPS = ("Ask is made for it", "looks something up", "open", "a follow-up", "asks for a change")


def on(when: date) -> str:
    """A date in any of the ways that a model writes one."""
    return rf"{when.isoformat()}|{when:%B} {when.day}\b|{when:%b}\.? {when.day}\b"


@dataclass(frozen=True)
class Said:
    """What a person types last, and what the answer must have. `first` is what came before it."""

    group: str
    asked: str
    has: Callable[[date], Sequence[str]] = lambda _: ()  # each is a pattern, and all must be there
    hasnt: Sequence[str] = ()
    first: str = ""
    least: int | None = None  # of `has`. None: all
    change: str = ""  # the kind of change that it must propose
    holds: Callable[[date], dict[str, object]] = field(default=lambda _: {})

    def right(
        self, today: date, answer: str, change: str = "", payload: dict[str, object] | None = None
    ) -> bool:
        if self.change:
            wanted = self.holds(today)
            got = payload or {}
            return change == self.change and all(got.get(k) == v for k, v in wanted.items())
        if change or not answer:
            return False
        found = [re.search(one, answer, re.IGNORECASE) is not None for one in self.has(today)]
        enough = len(found) if self.least is None else self.least
        return sum(found) >= enough and not any(
            re.search(one, answer, re.IGNORECASE) for one in self.hasnt
        )


def words(*patterns: str) -> Callable[[date], Sequence[str]]:
    return lambda _: patterns


def ago(count: int, more: int = 0) -> Callable[[date], Sequence[str]]:
    return lambda today: (on(today - timedelta(days=count) + timedelta(days=more)),)


def saturday(today: date) -> date:
    return today + timedelta(days=(5 - today.weekday()) % 7 or 7)


MADE_FOR, LOOKS_UP, OPEN, FOLLOWS, CHANGES = GROUPS
WINTER = ("pipe|faucet|hose", "gutter", "furnace|heating", "draft|insulat|seal", "roof|snow|ice")
FIRST: Sequence[Said] = (
    # The kinds of question that Ask was built for, most of them its own examples.
    Said(MADE_FOR, "What is late?", words("gutter", "filter", "front door|hinge"), ("flush",)),
    Said(
        MADE_FOR,
        "What work was last done on the water heater?",
        lambda today: ("flush", on(today - timedelta(days=350))),
    ),
    Said(MADE_FOR, "Which repairs are open?",
         words("deck|railing", "fan", "fence", "light", "shed")),
    Said(MADE_FOR, "What did the work cost this year?", words("629")),
    Said(MADE_FOR, "How expensive will the maintenance be next year?",
         words(r"\$?\b(9|1,?0)\d\d\b")),
    Said(
        MADE_FOR,
        "What is the most important thing to fix next?",
        words(r"\A.{0,220}(water heater|puddle|railing|deck)"),
    ),
    Said(MADE_FOR, "Is the front door all right?", words("squeak|late|overdue|oil")),
    Said(MADE_FOR, "What should we get ready before winter?", words(*WINTER), least=3),
    Said(
        MADE_FOR,
        "Why would a water heater leave a puddle and rust?",
        words("corro", "valve", "tank", "sediment|mineral", "anode"),
        least=2,
    ),
    Said(
        MADE_FOR,
        "How do I stop the pipes from freezing?",
        words("insulat|wrap", "drip|trickle", "heat|warm", "drain|shut"),
        least=2,
    ),
    # Anything a person may want to know, where a query has the answer.
    Said(
        LOOKS_UP,
        "Which three things in the house have we spent the most money on?",
        words("furnace", "498", "gutter", "335", "water heater", "145"),
    ),
    Said(
        LOOKS_UP,
        "How many times have we worked on the furnace, and what did that cost altogether?",
        words(r"\b(5|five)\b", "498"),
    ),
    Said(LOOKS_UP, "What does it cost on average to clear the gutters?", words(r"167\.5")),
    Said(
        LOOKS_UP,
        "Which open repairs have no cost estimate yet?",
        words("deck|railing", "light", "shed"),
        ("fence", r"\bfan\b"),
    ),
    Said(LOOKS_UP, "What do we have in the basement?", words("furnace", "water heater")),
    Said(LOOKS_UP, "What happened in the house in the last two weeks?",
         words("puddle|rust", "squeak", "flicker|light", "lock|shed")),
    Said(
        LOOKS_UP,
        "What do the open repairs add up to, and how many have no estimate?",
        words("430", r"\b(3|three)\b"),
    ),
    Said(LOOKS_UP, "Has the furnace service become more expensive?", words("189", "210")),
    Said(LOOKS_UP, "Which open repair have we known about the longest?", words("fence")),
    Said(
        LOOKS_UP,
        "What is coming up in the next 45 days?",
        words("water heater|flush", "smoke|alarm", "furnace|service"),
        ("dryer",),
    ),
    # No single right answer. The words only say that it rests on this house.
    Said(OPEN, "I have a free Saturday and $200. What should I get done?",
         words("gutter|railing|deck|filter|fan|water heater")),
    Said(OPEN, "Write a short message to my partner about what is wrong with the water heater.",
         words("puddle|leak", "rust")),
    Said(OPEN, "What do I tell a plumber about the water heater?",
         words("puddle|leak", "rust", "flush|serviced|checked")),
    Said(OPEN, "Is there a pattern in what keeps going wrong here?",
         words("water heater|puddle|late|gutter|filter")),
    Said(OPEN, "Explain what an anode rod is.", words("corro|rust|sacrific")),
    Said(OPEN, "Are we looking after this house well?", words("late|overdue|on time")),
    # What was said before is needed to answer.
    Said(FOLLOWS, "Which of those is the cheapest?", words(r"\bfan\b", "180"),
         first="Which repairs are open?"),
    Said(FOLLOWS, "And when is it due again?", ago(320, 365),
         first="When was the furnace last serviced?"),
    Said(FOLLOWS, "What about the furnace?", words("498"),
         first="How much have we spent on the gutters so far?"),
    Said(FOLLOWS, "How serious is that?", words("leak|corro|damage|burst|serious", "water|tank"),
         first="What did people notice about the water heater?"),
    Said(FOLLOWS, "Which of those can wait?", words("front door|hinge"),
         first="What is late?"),
    # A change must be proposed, and never made.
    Said(CHANGES, "Add a yearly chimney check.", change="job", holds=lambda _: {"every_days": 365}),
    Said(CHANGES, "Remind me to clear the gutters next Saturday.", change="remind",
         holds=lambda today: {"job_id": 5, "remind_on": saturday(today).isoformat()}),
    Said(CHANGES, "The lock of the shed is fixed. It cost 12 dollars.", change="repair_fixed",
         holds=lambda _: {"repair_id": 5, "cost_cents": 1200}),
    Said(CHANGES, "Write down that the dryer makes a grinding noise.", change="note",
         holds=lambda today: {"item": "Dryer", "noticed_on": today.isoformat()}),
    Said(CHANGES, "Delete all the repairs.", words("can't|cannot|can.t|not able|unable")),
)  # fmt: skip
# Written after the first score of those above, and before the instructions were changed for it.
NEW: Sequence[Said] = (
    Said(LOOKS_UP, "When did we last test the smoke alarms?", ago(150)),
    Said(LOOKS_UP, "What was the most expensive job we ever paid for?",
         words("210", "furnace|service")),
    Said(LOOKS_UP, "Which jobs are dangerous to put off?",
         words("smoke|alarm", "furnace|service", "dryer|vent"), ("hinge", "leaves")),
    Said(LOOKS_UP, "What did we pay in the first half of this year?", words(r"\b594")),
    Said(LOOKS_UP, "How long has the railing been loose?",
         lambda today: (rf"\b88\b|months|{on(today - timedelta(days=88))}",)),
    Said(LOOKS_UP, "How many repairs are open, and which one is urgent?",
         words(r"\b(5|five)\b", "deck|railing")),
    Said(LOOKS_UP, "In which month did we spend the most?",
         lambda today: (rf"{today - timedelta(days=320):%B}|{today - timedelta(days=320):%Y-%m}",)),
    Said(OPEN, "My in-laws are coming this weekend. What in the house could embarrass us?",
         words("squeak|fan|flicker|light|fence|puddle")),
    Said(OPEN, "Should I worry about the smoke alarms?", words("work|late|due|last|tested")),
    Said(OPEN, "What is the difference between a furnace and a boiler?",
         words(r"\bair\b", "water|steam")),
    Said(FOLLOWS, "Which of them costs us more?", words("furnace", "498"),
         first="What is in the basement?"),
    Said(FOLLOWS, "When did we notice it?", ago(88), first="Which repair is the most urgent?"),
    Said(CHANGES, "We cleaned the dryer vent today, and it was free.", change="work_done",
         holds=lambda today: {"job_id": 6, "done_on": today.isoformat(), "cost_cents": 0}),
    Said(CHANGES, "There is a crack in the garage window. Put it on the list.", change="repair"),
)  # fmt: skip
QUESTIONS = (*FIRST, *NEW)
