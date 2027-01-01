"""`redoubt house load`, `redoubt house first` and `redoubt house ask`."""

import argparse
import sys
from datetime import UTC, date, datetime
from uuid import uuid4

import psycopg

from home_maintenance.adviser import CANNOT, GAS, Advice, Study, advise, by_rule
from home_maintenance.agent import (
    Answer,
    fixed_order,
    look_at,
    nothing,
    traced_rules,
    unranked,
    with_agent,
)
from home_maintenance.demo import HERE, HOUSE, load_house, why_not
from home_maintenance.demo import REPAIRS as MADE_UP_REPAIRS
from home_maintenance.drafting import asked_to_add
from home_maintenance.house import House, Look, as_read_role, day
from home_maintenance.reminders import Connection
from redoubt.app import (
    GENERAL,
    NOT_CHECKED,
    Blocked,
    HouseholdError,
    MemberError,
    Notice,
    SettingsError,
    ToolError,
    TraceWriter,
    add_server_options,
    ask_purpose,
    chosen_model,
    command_connection,
    find_member,
    identify,
    load_or_create_key,
    load_settings,
    one_line,
    report_purpose,
    trace_dir,
    trace_path,
)


def configure(parser: argparse.ArgumentParser) -> None:
    parser.description = "What to fix first in a made-up house."
    actions = parser.add_subparsers(dest="action", required=True)
    load = actions.add_parser(
        "load", help="put the made-up house into a new household, or into one for made-up data"
    )
    load.add_argument(
        "--if-empty", action="store_true", help="leave a house that is there as it is"
    )
    first = actions.add_parser("first", help="find what to fix first, and propose a reminder")
    first.add_argument(
        "--fixed-order", action="store_true", help="use no model: run the checks in a fixed order"
    )
    ask = actions.add_parser("ask", help="answer an open question, such as what the work will cost")
    ask.add_argument("question")
    ask.add_argument("--no-model", action="store_true", help="use only the rule about costs")
    for one in (first, ask):
        one.add_argument("--as", dest="member", metavar="MEMBER", help="who you are")
        add_server_options(one)
    parser.set_defaults(handler=run)


def run(args: argparse.Namespace) -> int:
    try:
        with command_connection("house", trace_dir()) as conn:
            if args.action == "load":
                return _load(conn, args.if_empty)
            return _first(conn, args) if args.action == "first" else _ask(conn, args)
    except (HouseholdError, MemberError, SettingsError, ToolError, OSError, ValueError) as error:
        print(f"error: {one_line(str(error))}", file=sys.stderr)
    except psycopg.Error as error:
        print(f"error: {one_line(str(error))}", file=sys.stderr)
    return 1


def _load(conn: Connection, if_empty: bool) -> int:
    trace_id, made = uuid4(), 0
    path = trace_path(trace_dir(), trace_id, datetime.now(UTC).date())
    # The trace is written before the transaction ends: with no trace, nothing is loaded.
    with TraceWriter(path, trace_id) as trace, conn.transaction():
        why = why_not(conn)
        if why == HERE and if_empty:  # as asked, so nothing was refused
            trace.emit(Notice, text=f"no made-up house was loaded: {why}")
        elif why is not None:
            trace.emit(Blocked, what="household", detail=f"no made-up house was loaded: {why}")
        else:
            made = load_house(conn, date.today(), [*HOUSE, *MADE_UP_REPAIRS])
            trace.emit(Notice, text=f"a made-up house was loaded, with {made} jobs")
    if why is not None:
        if not if_empty:
            raise HouseholdError(f"{why}. Nothing was changed")
        print(f"Nothing was loaded: {why}. It stays as it is.")
        return 0
    print(f"Loaded a made-up house with {made} jobs.")
    print("Next: redoubt house first")
    return 0


def _first(conn: Connection, args: argparse.Namespace) -> int:
    from home_maintenance.pack import build_pack  # it imports what this module is part of

    settings, root = load_settings(), trace_dir()
    caller = identify(conn, find_member(conn, args.member), "cli")

    def look() -> Look:
        return look_at(lambda sql: as_read_role(settings, sql), date.today(), conn)

    if args.fixed_order or caller.role != "owner":
        print("No model is used: the checks run in a fixed order.")
        answer = fixed_order(look(), conn, caller, root)
    else:
        provider = chosen_model(args)
        print("The agent is looking. This can take a minute.", flush=True)
        key = load_or_create_key()
        answer = with_agent(look(), conn, caller, root, build_pack(settings), provider, key)
        if answer.unfinished:
            print(f"The agent did not finish: {one_line(answer.unfinished)}.")
            print("These are the same checks in a fixed order, with no model.")
            answer = fixed_order(look(), conn, caller, root, instead_of=answer)
    for line in lines(answer):
        print(one_line(line))
    return 0


def _ask(conn: Connection, args: argparse.Namespace) -> int:
    from home_maintenance.pack import build_pack  # it imports what this module is part of

    settings, root = load_settings(), trace_dir()
    caller = identify(conn, find_member(conn, args.member), "cli")
    pack = build_pack(settings)
    told = ask_purpose(args.question, pack.purpose, pack.name, root, caller=caller)
    if told is not None and pack.purpose is not None:  # as the page does, before any agent
        return report_purpose(told, pack.purpose, caller.role, sys.stdout)

    if asked_to_add(args.question) is not None:
        why = "it asks to add work"
        with traced_rules(args.question, "house_list", caller, root, why, False) as run:
            run.declined = "work is added on the page"
        print("Nothing was added. Ask this on the page, under Ask: it fills in the job for you.")
        print(f"Trace: {run.id}")
        return 2

    def study() -> Study:
        return Study(House.read(lambda sql: as_read_role(settings, sql), date.today()))

    advice = tried = None
    if not args.no_model:
        provider = chosen_model(args)
        print("The agent is looking. This can take a minute.", flush=True)
        key = load_or_create_key()
        tried = advise(args.question, study(), conn, caller, root, pack, provider, key)
        if tried.unfinished:
            print(f"The agent did not finish: {one_line(tried.unfinished)}.")
        else:
            advice = tried
    advice = advice or by_rule(args.question, study(), caller, root, instead_of=tried)
    for line in advised(advice):
        print(one_line(line))
    return 0 if advice.study.ended else 2


def advised(advice: Advice) -> list[str]:
    """What a person reads. Code wrote all of it, but for the sentence that says it is not."""
    study = advice.study
    if (limit := advice.limit) is not None:
        said = [
            f"Not answered. {limit.why}",
            f"A model took your question for \u201c{limit.question}\u201d If you meant something"
            " else, ask it in other words.",
            f"You can ask instead: {limit.instead}",
        ]
        return [*advice.notices, *said, f"Trace: {advice.run_id}"]
    said = [CANNOT] if study.cannot else []
    if not study.ended:
        said.append("No model weighed this, so there is no answer. The facts, late jobs first:")
        said += [f"  {one.title}. {one.about(study.house.today)}" for one in study.listed]
        said += [f"  {note.item}, {day(note.on)}: {note.said}" for note in study.notes]
    if study.general.points:
        said += [f"The model's answer: {study.short}", "", f"{GENERAL}. {NOT_CHECKED}"]
        said += [f"  - {one}" for one in study.general.points]
        said += [one for one in (study.general.missing, "") if one or study.picked or study.facts]
        said += ["From the house log:"] if study.picked or study.facts else []
    for job in study.picked:
        said += [job.title, f"  {job.about(study.house.today)}"]
    for one in study.facts:
        said += [one.said, *(f"  {row}" for row in one.rows)]
    if study.why:
        said.append(f"In the agent's own words: {study.why}")
    if left := study.left_out():
        said += ["Not in this answer:", *(f"  {row}" for row in left)]
    first = [f"Trace of the step before: {advice.before}"] if advice.before else []
    # What to do about a smell of gas comes before anything else.
    safety = [one for one in advice.notices if one == GAS]
    rest = [one for one in advice.notices if one != GAS]
    return [*safety, *said, *rest, *first, f"Trace: {advice.run_id}"]


def lines(answer: Answer) -> list[str]:
    """What a person reads. Code wrote all of it, but for the notes, which are shown as typed."""
    look, job = answer.look, answer.look.chosen
    house = look.house
    left = [] if answer.by_agent or not unranked(house) else [unranked(house)]
    if job is None:
        return [nothing(house), *left, *answer.notices, f"Trace: {answer.run_id}"]
    said = [f"First: {job.title}", f"  {job.about(house.today)}"]
    for one in look.because:
        said += [f"  {one.said}", *(f"    {row}" for row in one.rows)]
    if answer.proposal is None:
        said.append("Only an owner can have a reminder proposed.")
    else:
        said.append(f"Proposed: a reminder for {day(house.remind_on(job))}. Nothing is saved yet.")
        said.append(f"  To save it: redoubt approve {answer.proposal}")
    return [*said, *left, *answer.notices, f"Trace: {answer.run_id}"]
