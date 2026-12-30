"""What Redoubt Home answers, and what it won't. The Ask page and "What can you do?" show it."""

from collections.abc import Callable, Mapping

from home_maintenance.adviser import AGENT, EXPLAINER
from home_maintenance.agent import QUESTION
from home_maintenance.reminders import REMIND
from redoubt.app import Act, Advise, Judge, Limit, LookUp, Purpose, ToolResult

MATTERS = "What is the most important thing to fix next?"
YEAR = "How expensive will the maintenance be next year?"
LATEST = "SELECT item FROM ask.work ORDER BY done_on DESC, item LIMIT 1"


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
            Judge(by=AGENT, examples=[MATTERS, YEAR]),
            Advise(
                by=EXPLAINER,
                examples=[
                    "What regular work is missing from my list?",
                    "How do I get the house ready for winter?",
                ],
            ),
            Act(by=REMIND.name, examples=[QUESTION]),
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
    )
