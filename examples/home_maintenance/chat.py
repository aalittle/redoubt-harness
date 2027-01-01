"""What Redoubt Home adds to the open chat: its views in words, its skills, and what to propose."""

from collections.abc import Callable
from datetime import date
from pathlib import Path

from home_maintenance.checks import checks
from home_maintenance.cost_screen import COSTS
from home_maintenance.deciding import CAN_UNDO, TAKEN_BACK, UNDOES
from home_maintenance.log import DONE, FIXED, JOB, NOTE, REPAIR
from home_maintenance.reminders import REMIND
from home_maintenance.work_screen import WorkScreen
from redoubt.app import ChatPart, Lead, ToolResult, Undo

TABLES = {
    "home.jobs": "regular work that comes back, one row for each job. Columns: id, item (the thing"
    " in the house, such as 'Furnace'), place, job (what to do), every_days, risk if it waits"
    " ('danger', 'damage', 'cost' or 'comfort'), last_done (date, null if it was never"
    " done or nobody knows), remind_on, details, priority,"
    " who. A job is due on last_done + every_days, and late if that is before today. One with no"
    " last_done is due now, so look for it too: last_done IS NULL OR last_done + every_days <"
    " current_date",
    "home.work": "each time a job was done, one row for each time. Columns: id, job_id, item, job,"
    " done_on (date), cost (dollars, null if nobody wrote it down)",
    "home.noticed": "what people saw, in their own words. What is wrong with a thing often stands"
    " only here. Columns: id, item, noticed_on (date),"
    " said",
    "home.repairs": "things to repair once. Columns: id, item, repair (what is wrong), details,"
    " noticed_on (date or null), estimate (dollars or null), priority ('now', 'soon', 'minor' or"
    " null), fixed (true or false), fixed_on, cost (dollars, once fixed), remind_on, who, do_by",
}
CHANGES = {
    JOB: "Propose new regular work, such as a yearly check.",
    REPAIR: "Propose a new thing to repair. An estimate is in cents.",
    NOTE: "Propose a note about something that somebody noticed. The item is spelled as in"
    " home.jobs.",
    DONE: "Propose to write down that regular work was done. The cost is in cents.",
    FIXED: "Propose to mark a repair as fixed. The cost is in cents.",
    REMIND.name: "Propose a reminder for one job or one repair, by its id.",
}
EXAMPLES = (
    "What should we do first, and why?",
    "What have we spent on each thing in the house?",
    "What do I tell a plumber about the water heater?",
)
_WORK = "Open the work list"
_COSTS = "Open the costs"
LEADS = {
    "what_is_due": Lead(WorkScreen.name, _WORK, ask=("What will the rest of this year cost?",)),
    "home.jobs": Lead(
        WorkScreen.name,
        _WORK,
        ask=("What is late now?", "Which regular jobs has nobody written down as done?"),
    ),
    "home.repairs": Lead(
        WorkScreen.name,
        _WORK,
        ask=("Which repair should come first?", "What will all the repairs cost?"),
    ),
    "home.work": Lead(COSTS, _COSTS, ask=("What have we spent on each thing in the house?",)),
    "what_it_costs": Lead(COSTS, _COSTS, ask=("Which job costs us the most?",)),
}


def chat(run: Callable[[str], ToolResult], today: Callable[[], date] = date.today) -> ChatPart:
    return ChatPart(
        run=run,
        tables=TABLES,
        changes=CHANGES,
        checks=checks(run, today),
        skills=Path(__file__).parent / "skills",
        examples=EXAMPLES,
        undo=Undo(TAKEN_BACK, CAN_UNDO, UNDOES),
        leads=LEADS,
    )
