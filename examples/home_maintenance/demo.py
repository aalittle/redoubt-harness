"""The made-up house: what is in it, its work, and what people noticed. Nothing here is real."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from home_maintenance.reminders import Connection
from redoubt.app import HouseholdError, create_household, household_id, lock_household


@dataclass(frozen=True)
class DemoJob:
    name: str
    every: int
    risk: str
    # Days ago, the first time first. The dates move with today, so the house never gets old.
    done: tuple[int, ...]
    cost: tuple[int | None, ...] = ()  # dollars, for each of those times. None: nobody said


@dataclass(frozen=True)
class DemoRepair:
    name: str
    details: str = ""
    noticed: int | None = None  # days ago. None: nobody knows
    estimate: int | None = None  # dollars
    priority: str | None = None  # now, soon or minor. None: nobody chose one


@dataclass(frozen=True)
class DemoItem:
    name: str
    place: str
    jobs: Sequence[DemoJob]
    noticed: Sequence[tuple[int, str]] = field(default=())  # days ago, and what was said
    repairs: Sequence[DemoRepair] = ()


HOUSE: Sequence[DemoItem] = (
    DemoItem(
        "Smoke alarms",
        "Hallways",
        [DemoJob("Test each alarm", 180, "danger", (560, 370, 150), (0, 24, 0))],
        [(149, "All four alarms work.")],
    ),
    DemoItem(
        "Furnace",
        "Basement",
        [
            DemoJob("Change the filter", 90, "cost", (330, 210, 125), (32, 32, 35)),
            DemoJob("Have it serviced", 365, "danger", (690, 320), (189, 210)),
        ],
    ),
    DemoItem(
        "Water heater",
        "Basement",
        [DemoJob("Check and flush the tank", 365, "damage", (735, 350), (0, 145))],
        [
            (40, "Small puddle on the floor beside it. Wiped it up."),
            (6, "The puddle is back, and there is rust on the valve."),
        ],
    ),
    DemoItem(
        "Gutters",
        "Outside",
        [DemoJob("Clear the leaves", 180, "damage", (420, 215), (160, 175))],
    ),
    DemoItem(
        "Dryer",
        "Laundry room",
        [DemoJob("Clean the vent", 365, "danger", (700, 300), (95, None))],
        [(20, "Towels took one cycle, as usual.")],
    ),
    DemoItem(
        "Front door",
        "Entrance",
        [DemoJob("Oil the hinges", 365, "comfort", (900, 470), (0, 0))],
        [(12, "It squeaks a little.")],
    ),
)

# Work that is done once. `house load` adds these, so that the work list has something to order. The
# scores in docs/evals.md are for houses without them.
REPAIRS: Sequence[DemoItem] = (
    DemoItem(
        "Deck",
        "Outside",
        [],
        repairs=[
            DemoRepair(
                "The railing moves when you lean on it",
                "Second post from the stairs.",
                88,
                priority="now",
            )
        ],
    ),
    DemoItem(
        "Bathroom fan",
        "Upstairs",
        [],
        repairs=[
            DemoRepair(
                "It is loud and barely pulls air",
                "The mirror stays wet for an hour after a shower.",
                None,
                180,
                "soon",
            )
        ],
    ),
    DemoItem(
        "Fence", "Outside", [], repairs=[DemoRepair("One panel leans", "", 243, 250, "minor")]
    ),
    DemoItem(
        "Hall light",
        "Hallways",
        [],
        repairs=[DemoRepair("It flickers", "A new bulb did not help.", 11)],
    ),
    DemoItem("Shed", "Outside", [], repairs=[DemoRepair("The lock sticks", "", 4)]),
)


HERE = "there is a house log already"


def why_not(conn: Connection) -> str | None:
    """Why the made-up house can't go in here, or None. Asked in the transaction that loads it."""
    origin = lock_household(conn)
    if conn.execute("select 1 from item limit 1").fetchone() is not None:
        return HERE
    if origin == "real":
        return "the household here is for real data, and a made-up house can't go into it"
    return None


def load_house(conn: Connection, today: date, house: Sequence[DemoItem] = HOUSE) -> int:
    """The made-up house, in the household that is here or in a new one. Returns the number of jobs.
    Raises HouseholdError, and changes nothing, if the household is for real data or has a log."""

    def ago(count: int) -> date:
        return today - timedelta(days=count)

    count = 0
    with conn.transaction():
        if (why := why_not(conn)) is not None:
            raise HouseholdError(f"{why}. Nothing was changed")
        if lock_household(conn) is None:
            create_household(conn, "Sample house (made up)", "Sam", "synthetic")
        home = household_id(conn)
        for item in house:
            made = conn.execute(
                "insert into item (household_id, name, place) values (%s, %s, %s) returning id",
                (home, item.name, item.place),
            ).fetchone()
            assert made is not None
            for job in item.jobs:
                row = conn.execute(
                    "insert into job (item_id, name, every_days, risk)"
                    " values (%s, %s, %s, %s) returning id",
                    (made[0], job.name, job.every, job.risk),
                ).fetchone()
                assert row is not None
                costs = job.cost or (None,) * len(job.done)
                for done, cost in zip(job.done, costs, strict=True):
                    conn.execute(
                        "insert into work (job_id, done_on, cost_cents) values (%s, %s, %s)",
                        (row[0], ago(done), None if cost is None else cost * 100),
                    )
                count += 1
            for noticed, said in item.noticed:
                conn.execute(
                    "insert into noticed (item_id, noticed_on, said) values (%s, %s, %s)",
                    (made[0], ago(noticed), said),
                )
            for one in item.repairs:
                conn.execute(
                    "insert into repair"
                    " (item_id, name, details, noticed_on, estimate_cents, priority)"
                    " values (%s, %s, %s, %s, %s, %s)",
                    (
                        made[0],
                        one.name,
                        one.details,
                        None if one.noticed is None else ago(one.noticed),
                        None if one.estimate is None else one.estimate * 100,
                        one.priority,
                    ),
                )
    return count
