"""What Redoubt Home answers, and what it won't. The Ask page and "What can you do?" show it."""

from collections.abc import Callable, Mapping

from home_maintenance.adviser import AGENT, EXPLAINER
from home_maintenance.agent import QUESTION
from home_maintenance.log import JOB
from home_maintenance.reminders import REMIND
from redoubt.app import Act, Advise, Judge, Limit, LookUp, Purpose, ToolResult

MATTERS = "What is the most important thing to fix next?"
YEAR = "How expensive will the maintenance be next year?"
# How words begin that can mean danger or damage now. "What do I do" comes before "whom do I call".
URGENT = (
    *("gas", "smell", "smelt", "odor", "odour", "fume", "rotten", "monoxide", "carbon"),
    *("fire", "burn", "flame", "smok", "spark", "shock", "electrocut", "hot", "alarm", "beep"),
    *("leak", "drip", "flood", "burst", "pour", "gush", "puddle", "wet", "sewage", "overflow"),
    *("collaps", "sag", "fell", "fall", "broke", "emergency", "urgent", "danger", "hurt", "help"),
)
LATEST = "SELECT item FROM home.work ORDER BY done_on DESC, item LIMIT 1"


def purpose(run: Callable[[str], ToolResult]) -> Purpose:
    def names() -> Mapping[str, str]:
        """The thing that was worked on last, so that the example fits this house."""
        table = run(LATEST).table
        item = table.rows[0][0] if table is not None and table.rows else None
        return {} if item is None else {"item": item.lower()}

    return Purpose(
        description="Keeps track of the work a house needs, and helps you decide what to do next.",
        answers=[
            LookUp(
                by="house_reader",
                examples=[
                    "What is late?",
                    "What work was last done on the {item}?",
                    "Which repairs are open?",
                ],
            ),
            Judge(
                by=AGENT,
                examples=[MATTERS, YEAR],
                gets="a reader of the house log. It has every job and when it is due, what is late,"
                " the open repairs, what people noticed, and what work cost and will cost. This"
                " reader also says what matters most, what to do first, what can wait, and how one"
                " thing in this house is doing.",
            ),
            Advise(
                by=EXPLAINER,
                examples=[
                    "What regular work is missing from my list?",
                    "How do I get the house ready for winter?",
                ],
                gets="someone who knows houses in general. Questions such as how or why something"
                " is done, what is usual, how long a thing lasts, what to look out for, how to get"
                " ready for a season, what people forget, and what the list of jobs leaves out.",
            ),
            Act(by=REMIND.name, examples=[QUESTION]),
            Act(by=JOB, examples=["Add a yearly chimney check"]),
        ],
        limits=[
            Limit(
                "What is a fair price for this quote?",
                why="The house log has what you paid, and no market prices.",
                instead="How much did the work cost last year?",
                also=[
                    "Is this a fair price?",
                    "Is this quote fair?",
                    "Is this quote too high?",
                    "What is a fair price for this roof quote?",
                ],
            ),
            Limit(
                "What is my house worth?",
                why="The house log has the work on the house, and nothing about its value.",
                instead=YEAR,
                also=["How much is my house worth?", "What is the value of my house?"],
            ),
            Limit(
                "Which plumber should I call?",
                why="The house log has no names of people or companies.",
                instead="What was noticed?",
                also=[
                    "Who should I call?",
                    "Which contractor should I call?",
                    "Which electrician should I call?",
                    "Which roofer should I call?",
                ],
            ),
        ],
        names=names,
        urgent=URGENT,
    )
