"""The work list: what a person decides is saved at once, and Undo puts back what was there."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import pytest
from home_maintenance import deciding
from home_maintenance.agent import tools_for
from home_maintenance.deciding import Edited, Placed, spans
from home_maintenance.demo import HOUSE, REPAIRS
from home_maintenance.pack import DB, build_pack
from home_maintenance.reminders import REMIND, Remind
from home_world import TODAY, Home, today
from pydantic import ValidationError
from web_world import Browser, World

from redoubt.app import ApplyContext, ApplyError
from redoubt.db.bootstrap import APP_ROLE, bootstrap
from redoubt.db.migrate import run_migrations
from redoubt.db.settings import DbSettings
from redoubt.tools import Proposal, ToolContext

RAILING, FAN, FENCE, LIGHT, SHED = "R1", "R2", "R3", "R4", "R5"


@pytest.fixture
def web(home: Home, tmp_path: Path) -> World:
    """The house that `house load` makes, with the repairs."""
    home.load([*HOUSE, *REPAIRS])
    return World(home.settings, home.conn, tmp_path, lambda settings: build_pack(settings, today))


@pytest.fixture
def owner(web: World) -> Browser:
    browser = Browser(web.app)
    browser.become(str(web.owner()))
    return browser


def ask(browser: Browser, form: str, **values: str) -> Any:
    return browser.post(f"/api/forms/{form}", {"values": values})


def save(browser: Browser, form: str, **values: str) -> str:
    """As the page does it: the form names a way back, so the press approves. Returns its id."""
    asked = ask(browser, form, **values)
    assert asked.status_code == 200, asked.text
    assert asked.json()["undo"] == deciding.TAKEN_BACK and asked.json()["said"]
    id = asked.json()["proposal"]
    done = browser.post(f"/api/proposals/{id}/approve")
    assert done.status_code == 200, done.text
    return id


def undo(browser: Browser, change: str) -> None:
    asked = ask(browser, deciding.TAKEN_BACK, change=change)
    assert asked.status_code == 200, asked.text
    done = browser.post(f"/api/proposals/{asked.json()['proposal']}/approve")
    assert done.status_code == 200, done.text


def refused(browser: Browser, form: str, words: str, **values: str) -> None:
    asked = ask(browser, form, **values)
    assert asked.status_code == 400 and words in asked.json()["error"], asked.text
    assert browser.http.get("/api/proposals").json()["proposals"] == []


def grids(browser: Browser) -> tuple[dict[str, Any], dict[str, Any]]:
    view = browser.http.get("/api/screens/work").json()["view"]
    to_do, done = view["blocks"]
    return to_do, done


def order(browser: Browser) -> dict[str, list[str]]:
    to_do, _ = grids(browser)
    return {
        group["label"]: [row["id"] for row in to_do["rows"] if row["group"] == group["label"]]
        for group in to_do["groups"]
    }


def cells(browser: Browser, id: str, done: bool = False) -> dict[str, str]:
    [row] = [row for row in grids(browser)[done]["rows"] if row["id"] == id]
    return {cell["name"]: cell["value"] for cell in (*row["cells"], *row["more"])}


# --- the order ---


def test_a_priority_and_a_place_are_saved_and_taken_back(
    web: World, owner: Browser, home: Home
) -> None:
    before = home.log()
    first = save(owner, "work_placed", row=SHED, group="Immediate")
    assert order(owner)["Immediate"] == [RAILING, SHED]  # at the end of the group
    second = save(owner, "work_placed", row=SHED, group="Immediate", before=RAILING)
    assert order(owner)["Immediate"] == [SHED, RAILING]
    assert [web.value(f"select priority from repair where id = {n}") for n in (1, 5)] == ["now"] * 2
    undo(owner, second)
    assert order(owner)["Immediate"] == [RAILING, SHED]
    undo(owner, first)
    assert home.log() == before


def test_a_move_writes_one_row_and_any_number_of_moves_keeps_the_order(
    web: World, owner: Browser
) -> None:
    for row in (RAILING, FAN, FENCE, LIGHT, SHED):
        save(owner, "work_placed", row=row, group="Soon")
    # The last goes first or second each time, so the room between two rows is halved 45 times.
    expected = [RAILING, FAN, FENCE, LIGHT, SHED]
    for _ in range(45):
        last = expected.pop()
        save(owner, "work_placed", row=last, group="Soon", before=expected[1])
        expected.insert(1, last)
    assert order(owner)["Soon"] == expected
    assert web.value("select count(distinct rank) from repair") == 5
    rows_of_one_move = "select max(n) from (select count(*) n from write_log group by proposal_id)"
    assert web.value(f"{rows_of_one_move} as moves") == 1


def test_repairs_and_work_that_comes_back_stand_in_one_order(web: World, owner: Browser) -> None:
    save(owner, "work_placed", row="J1", group="Immediate", before=RAILING)
    assert order(owner)["Immediate"] == ["J1", RAILING]
    save(owner, "work_placed", row="J1", group="Not set")
    assert "J1" in order(owner)["Not set"] and order(owner)["Immediate"] == [RAILING]


def test_a_place_that_is_not_there_is_refused(web: World, owner: Browser, home: Home) -> None:
    before = home.log()
    refused(owner, "work_placed", "from the list", row=SHED, group="Urgent")
    refused(owner, "work_placed", "there already", row=SHED, group="Soon", before=SHED)
    for row in ("R99", "W1", "R1; drop table repair", "", "R0"):
        refused(owner, "work_placed", "any more", row=row, group="Soon")
    refused(owner, "work_placed", "changed since", row=SHED, group="Soon", before=RAILING)
    assert home.log() == before
    # The other row can also leave its group before this is approved.
    id = ask(owner, "work_placed", row=SHED, group="Soon", before=FAN).json()["proposal"]
    save(owner, "work_placed", row=FAN, group="Minor")
    before = home.log()
    gone = owner.post(f"/api/proposals/{id}/approve")
    assert gone.status_code != 200 and "changed since" in gone.text
    assert home.log() == before


def test_a_place_that_has_no_room_left_numbers_the_list_again(web: World, owner: Browser) -> None:
    """A place with 1,000 digits could not be read any more, and that hid the whole log."""
    for row in (RAILING, FAN, FENCE):
        save(owner, "work_placed", row=row, group="Soon")
    web.conn.execute("update repair set rank = 1 where id = 1")
    web.conn.execute("update repair set rank = 1 + 10::numeric ^ -300 where id = 2")
    web.conn.execute("update repair set rank = 5 where id = 3")
    move = save(owner, "work_placed", row=FENCE, group="Soon", before=FAN)
    assert order(owner)["Soon"] == [RAILING, FENCE, FAN]
    assert web.value("select max(length(rank::text)) from repair") < 5
    undo(owner, move)
    assert order(owner)["Soon"] == [RAILING, FAN, FENCE]


def test_two_rows_with_one_place_can_still_be_told_apart(web: World, owner: Browser) -> None:
    for row in (RAILING, FAN, FENCE):
        save(owner, "work_placed", row=row, group="Soon")
    away = save(owner, "work_placed", row=FAN, group="Soon")
    save(owner, "work_placed", row=SHED, group="Soon", before=FENCE)
    undo(owner, away)  # its old place is the one that the shed got
    assert web.value("select count(distinct rank) from repair where id in (2, 5)") == 1
    save(owner, "work_placed", row=LIGHT, group="Soon", before=SHED)
    assert order(owner)["Soon"] == [RAILING, FAN, LIGHT, SHED, FENCE]


def test_a_repair_that_is_not_done_after_all_gets_its_place_back(
    web: World, owner: Browser
) -> None:
    for row in (RAILING, FAN, FENCE):
        save(owner, "work_placed", row=row, group="Soon")
    save(owner, "work_list_done", row=FENCE)
    save(owner, "work_placed", row=RAILING, group="Soon")
    save(owner, "work_reopened", row=FENCE)
    assert order(owner)["Soon"] == [FAN, FENCE, RAILING]


# --- what is in a row ---


@pytest.mark.parametrize(
    ("row", "field", "typed", "shown"),
    [
        (SHED, "name", "The lock  is stuck", "The lock is stuck"),
        (SHED, "details", "<b>Rust</b> on the\nkey", "<b>Rust</b> on the key"),
        (SHED, "estimate_cents", "$1,240.50", "$1,240.50"),
        (FAN, "estimate_cents", "", ""),
        (SHED, "do_by", "Spring 2027", "Spring 2027"),
        (SHED, "who", "Hire someone", "Hire someone"),
        (SHED, "noticed_on", "yesterday", "November 1, 2026"),
        (SHED, "item", "Garage", "Garage"),  # a new thing
        (SHED, "item", "furnace", "Furnace"),  # one that is there, as it is written there
        ("J1", "name", "Test all of them", "Test all of them"),
        ("J1", "every_days", "90 days", "90 days"),
        ("J1", "risk", "Comfort", "Comfort"),
        ("J1", "who", "Ourselves", "Ourselves"),
        ("J1", "details", "The one upstairs is loud", "The one upstairs is loud"),
    ],
)
def test_each_field_is_changed_in_the_row_and_put_back(
    web: World, owner: Browser, home: Home, row: str, field: str, typed: str, shown: str
) -> None:
    before = home.log()
    change = save(owner, "work_edited", row=row, field=field, value=typed)
    assert cells(owner, row)[field] == shown
    assert home.log() != before
    undo(owner, change)
    assert home.log() == before


@pytest.mark.parametrize(
    ("row", "field", "typed", "words"),
    [
        (SHED, "estimate_cents", "a lot", "Type the cost"),
        (SHED, "estimate_cents", "-5", "Type the cost"),
        (SHED, "name", "  ", "what it is"),
        (SHED, "name", "x" * 81, "80"),
        (SHED, "do_by", "Someday", "from the list"),
        (SHED, "who", "My uncle", "from the list"),
        (SHED, "noticed_on", "December 24, 2026", ""),  # not yet
        (SHED, "item", "shed", "already"),
        (SHED, "every_days", "30", "can't be changed"),
        (SHED, "priority", "now", "can't be changed"),
        (SHED, "fixed", "true", "can't be changed"),
        ("J1", "do_by", "Spring 2027", "can't be changed"),
        ("J1", "every_days", "0", "number of days"),
        ("J1", "every_days", "1.5", "number of days"),
        ("J1", "every_days", "7301", "number of days"),
        ("J1", "risk", "Doom", "from the list"),
        ("W1", "name", "x", "can't be changed"),
        ("W1", "done_on", "", ""),
        ("W1", "done_on", "tomorrow", ""),
    ],
)
def test_what_cannot_be_right_is_refused_and_nothing_waits(
    web: World, owner: Browser, home: Home, row: str, field: str, typed: str, words: str
) -> None:
    before = home.log()
    refused(owner, "work_edited", words, row=row, field=field, value=typed)
    assert home.log() == before


@pytest.mark.parametrize(
    ("row", "field", "value"),
    [
        ("R1", "fixed", "true"),
        ("R1", "rank", "1"),
        ("R1", "do_by", "month 2027-01-30"),
        ("R1", "do_by", "season 2027-01-31"),
        ("R1", "do_by", "year 2027-06-30"),
        ("R1", "do_by", "decade 2030-12-31"),
        ("R1", "estimate_cents", "-1"),
        ("R1", "estimate_cents", "999999999999"),
        ("R1", "estimate_cents", "1e3"),
        ("R1", "who", "them"),
        ("R1", "name", None),
        ("R1", "item", ""),
        ("J1", "risk", None),
        ("J1", "every_days", "0"),
        ("W1", "done_on", None),
        ("X1", "name", "x"),
    ],
)
def test_a_change_made_without_the_form_is_checked_as_well(
    row: str, field: str, value: str | None
) -> None:
    with pytest.raises(ValidationError):
        Edited(row=row, field=field, value=value)


def test_a_priority_is_one_of_three() -> None:
    with pytest.raises(ValidationError):
        Placed.model_validate({"row": "R1", "priority": "urgent"})


@pytest.mark.parametrize(
    ("on", "labels"),
    [
        (
            TODAY,
            "November 2026, December 2026, Fall 2026, Spring 2027, Summer 2027, 2027, 2028",
        ),
        (
            date(2026, 12, 31),  # the last week of a month is no time to plan for it
            "January 2027, Spring 2027, Summer 2027, Fall 2027, 2028, 2029",
        ),
    ],
)
def test_the_days_to_choose_from(on: date, labels: str) -> None:
    found = spans(on)
    assert ", ".join(found) == labels
    for stored in found.values():
        assert Edited(row="R1", field="do_by", value=stored)


# --- done, and not done ---


def test_a_repair_that_is_done_moves_to_done_and_back(
    web: World, owner: Browser, home: Home
) -> None:
    before = home.log()
    done = save(owner, "work_list_done", row=SHED)
    assert SHED not in [row["id"] for row in grids(owner)[0]["rows"]]
    assert cells(owner, SHED, done=True) == {"done_on": "November 2, 2026", "cost_cents": ""}
    refused(owner, "work_list_done", "done already", row=SHED)
    unknown = save(owner, "work_edited", row=SHED, field="done_on", value="")
    assert cells(owner, SHED, done=True)["done_on"] == ""
    undo(owner, unknown)
    paid = save(owner, "work_edited", row=SHED, field="cost_cents", value="40")
    assert cells(owner, SHED, done=True)["cost_cents"] == "$40"
    # What it cost is not what Done wrote, so Undo of Done would lose it.
    refused(owner, deciding.TAKEN_BACK, "changed since", change=done)
    undo(owner, paid)
    undo(owner, done)
    assert home.log() == before


def test_work_that_comes_back_gets_its_next_day(web: World, owner: Browser, home: Home) -> None:
    before = home.log()
    late = cells(owner, "J2")["do_by"]
    done = save(owner, "work_list_done", row="J2")
    assert cells(owner, "J2")["do_by"] == "Jan 31, 2027" != late
    refused(owner, "work_list_done", "that day already", row="J2")
    undo(owner, done)
    assert home.log() == before


def test_not_done_after_all(web: World, owner: Browser, home: Home) -> None:
    work = f"W{web.value('select max(id) from work')}"
    before = home.log()
    gone = save(owner, "work_reopened", row=work)
    assert len(home.log()["work"]) == len(before["work"]) - 1
    undo(owner, gone)  # the same row, with its id and the moment it was written down
    assert home.log() == before
    refused(owner, "work_reopened", "any more", row="J1")


def test_the_day_of_earlier_work_can_be_corrected_but_not_to_one_it_has(
    web: World, owner: Browser
) -> None:
    first, second = (
        web.value(f"select id from work where job_id = 1 order by done_on limit 1 offset {n}")
        for n in (0, 1)
    )
    save(owner, "work_edited", row=f"W{first}", field="done_on", value="June 1, 2025")
    assert cells(owner, f"W{first}", done=True)["done_on"] == "June 1, 2025"
    save(owner, "work_edited", row=f"W{first}", field="cost_cents", value="85.50")
    assert cells(owner, f"W{first}", done=True)["cost_cents"] == "$85.50"
    refused(
        *(owner, "work_edited", "that day already"),
        **{"row": f"W{second}", "field": "done_on", "value": "June 1, 2025"},
    )


# --- a repair that nobody will do ---


def test_a_repair_is_removed_with_its_reminder_and_both_come_back(
    web: World, owner: Browser, home: Home
) -> None:
    home.conn.execute(
        "insert into reminder (id, repair_id, remind_on)"
        " values (gen_random_uuid(), 2, '2026-12-01'), (gen_random_uuid(), 1, '2026-12-01')"
    )
    save(owner, "work_placed", row=FAN, group="Soon")
    before = home.log()
    gone = save(owner, "repair_removed", row=FAN)
    after = home.log()
    assert len(after["repair"]) == len(before["repair"]) - 1
    assert len(after["reminder"]) == 1 and after["item"] == before["item"]
    assert FAN not in [row["id"] for grid in grids(owner) for row in grid["rows"]]  # nor as done
    undo(owner, gone)
    assert home.log() == before


def test_what_is_done_or_comes_back_or_is_gone_cannot_be_removed(
    web: World, owner: Browser
) -> None:
    save(owner, "work_list_done", row=SHED)
    refused(owner, "repair_removed", "stays in the log", row=SHED)
    for row in ("J1", "W1", "R99"):
        refused(owner, "repair_removed", "any more", row=row)
    # Done in another window, before this is approved.
    id = ask(owner, "repair_removed", row=FAN).json()["proposal"]
    save(owner, "work_list_done", row=FAN)
    late = owner.post(f"/api/proposals/{id}/approve")
    assert late.status_code != 200 and "stays in the log" in late.text
    assert web.value("select count(*) from repair where id = 2") == 1


def test_only_what_loses_nothing_may_hide_its_undo(owner: Browser, home: Home) -> None:
    def hides(form: str, **values: str) -> bool:
        return ask(owner, form, **values).json()["mendable"]

    assert hides("work_placed", row=FAN, group="Soon")
    assert hides("work_edited", row=FAN, field="who", value="Ourselves")
    assert hides("work_list_add", item="Porch", name="It creaks")
    assert hides("work_list_done", row=FAN)
    # What was typed would be gone for good.
    assert not hides("repair_removed", row=FAN)
    assert not hides("work_edited", row=FAN, field="details", value="Another text")
    # A date can be chosen again only while it is ahead.
    save(owner, "work_edited", row=SHED, field="do_by", value="Spring 2027")
    assert hides("work_edited", row=SHED, field="do_by", value="No date")
    old = "update repair set do_by = '2020-12-31', do_by_span = 'year' where id = %s"
    home.conn.execute(old, (int(SHED[1:]),))
    assert not hides("work_edited", row=SHED, field="do_by", value="No date")
    assert hides("work_edited", row=SHED, field="who", value="Ourselves")
    save(owner, "work_list_done", row=SHED)
    assert not hides("work_reopened", row=SHED)


def test_an_earlier_undo_does_not_touch_a_repair_that_is_removed(
    web: World, owner: Browser
) -> None:
    edited = save(owner, "work_edited", row=SHED, field="who", value="Ourselves")
    gone = save(owner, "repair_removed", row=SHED)
    refused(owner, deciding.TAKEN_BACK, "changed since", change=edited)
    undo(owner, gone)
    undo(owner, edited)
    assert cells(owner, SHED)["who"] == "Not decided"


def test_a_removed_repair_comes_back_when_its_thing_is_gone_too(web: World, owner: Browser) -> None:
    first = save(owner, "work_list_add", item="Porch", name="It creaks")  # adds the porch as well
    save(owner, "work_list_add", item="Porch", name="It creaks a lot")
    second = f"R{web.value('select max(id) from repair')}"
    gone = save(owner, "repair_removed", row=second)
    undo(owner, first)
    assert web.value("select count(*) from item where name = 'Porch'") == 0
    undo(owner, gone)
    assert cells(owner, second)["item"] == "Porch"


def test_an_undo_that_needs_a_thing_that_is_gone_says_so(web: World, owner: Browser) -> None:
    added = save(owner, "work_list_add", item="Porch", name="It creaks")
    save(owner, "work_edited", row=SHED, field="item", value="Porch")
    away = save(owner, "work_edited", row=SHED, field="item", value="Garage")
    undo(owner, added)
    id = ask(owner, deciding.TAKEN_BACK, change=away).json()["proposal"]
    said = owner.post(f"/api/proposals/{id}/approve")
    assert said.status_code != 200 and "not in the log any more" in said.text


def test_a_reminder_for_a_repair_that_is_removed_at_that_moment_is_refused(
    web: World, home: Home
) -> None:
    context = ApplyContext(uuid4(), uuid4(), uuid4(), cast(Any, None))  # it traces nothing
    with home.settings.connect(APP_ROLE) as other, ThreadPoolExecutor(1) as pool:
        other.execute("delete from repair where id = 5")
        waits = pool.submit(
            REMIND.apply, home.conn, context, Remind(repair_id=5, remind_on=date(2026, 12, 1))
        )
        with pytest.raises(TimeoutError):
            waits.result(timeout=0.5)
        other.commit()
        with pytest.raises(ApplyError, match="gone"):
            waits.result(timeout=10)


# --- a new repair, and Undo ---


def test_a_repair_is_added_with_its_priority_and_taken_out_with_its_thing(
    web: World, owner: Browser, home: Home
) -> None:
    before = home.log()
    added = save(
        *(owner, "work_list_add"),
        **{"item": "Roof", "name": "Two shingles are missing", "priority": "Immediate"},
        estimate="400",
    )
    [row] = [r for r in grids(owner)[0]["rows"] if r["name"] == "Roof: Two shingles are missing"]
    assert order(owner)["Immediate"] == [RAILING, row["id"]]
    assert cells(owner, row["id"])["estimate_cents"] == "$400"
    # A second one about the roof keeps it when the first is taken out.
    save(owner, "work_list_add", item="roof", name="It leaks", priority="Not set")
    undo(owner, added)
    log = home.log()
    assert len(log["repair"]) == len(before["repair"]) + 1
    assert len(log["item"]) == len(before["item"]) + 1


def test_undo_refuses_what_was_changed_since_and_works_once(
    web: World, owner: Browser, home: Home
) -> None:
    first = save(owner, "work_edited", row=SHED, field="estimate_cents", value="40")
    second = save(owner, "work_edited", row=SHED, field="estimate_cents", value="50")
    other = save(owner, "work_edited", row=SHED, field="who", value="Ourselves")
    refused(owner, deciding.TAKEN_BACK, "changed since", change=first)
    undo(owner, second)  # the other field was changed later, and stays
    assert cells(owner, SHED)["who"] == "Ourselves"
    undo(owner, first)
    refused(owner, deciding.TAKEN_BACK, "undone already", change=first)
    undo(owner, other)


def test_undo_is_for_changes_to_the_house_log_only(web: World, owner: Browser) -> None:
    loaded = web.value("select proposal_id from write_log limit 1")
    for change in (str(uuid4()), "", "1", *([str(loaded)] if loaded else [])):
        asked = ask(owner, deciding.TAKEN_BACK, change=change)
        assert asked.status_code == 400, change


def test_two_undos_that_were_both_waiting_do_not_both_happen(
    web: World, owner: Browser, home: Home
) -> None:
    change = save(owner, "work_edited", row=SHED, field="estimate_cents", value="40")
    both = [ask(owner, deciding.TAKEN_BACK, change=change).json()["proposal"] for _ in range(2)]
    assert owner.post(f"/api/proposals/{both[0]}/approve").status_code == 200
    after = home.log()
    assert owner.post(f"/api/proposals/{both[1]}/approve").status_code != 200
    assert home.log() == after


def test_an_undo_never_puts_the_same_work_in_the_log_twice(
    web: World, owner: Browser, home: Home
) -> None:
    save(owner, "work_list_done", row="J2")
    gone = save(owner, "work_reopened", row=f"W{web.value('select max(id) from work')}")
    save(owner, "work_list_done", row="J2")
    before = home.log()
    id = ask(owner, deciding.TAKEN_BACK, change=gone).json()["proposal"]
    twice = owner.post(f"/api/proposals/{id}/approve")
    assert twice.status_code != 200 and "that day already" in twice.text
    assert home.log() == before


def test_what_it_says_already_is_not_a_change(web: World, owner: Browser) -> None:
    save(owner, "work_edited", row=SHED, field="estimate_cents", value="400")
    for row, field, typed in (
        (SHED, "estimate_cents", "$400.00"),
        (SHED, "name", " The lock  sticks"),
        (SHED, "do_by", "No date"),
        ("J1", "every_days", "180"),
    ):
        refused(owner, "work_edited", "already", row=row, field=field, value=typed)


@pytest.mark.parametrize("second", ["edit", "undo"])
def test_two_changes_at_the_same_moment_go_one_after_the_other(
    web: World, owner: Browser, home: Home, second: str
) -> None:
    """Without the hold on the row, both read what was there before either was saved."""
    first = save(owner, "work_edited", row=SHED, field="estimate_cents", value="40")
    if second == "edit":
        form, values = "work_edited", {"row": SHED, "field": "estimate_cents", "value": "50"}
    else:
        form, values = deciding.TAKEN_BACK, {"change": first}
    id = ask(owner, form, **values).json()["proposal"]
    with (
        home.settings.connect(APP_ROLE) as other,
        ThreadPoolExecutor(1) as pool,
    ):
        other.execute("update repair set estimate_cents = 9900 where id = 5")
        waits = pool.submit(owner.post, f"/api/proposals/{id}/approve")
        with pytest.raises(TimeoutError):
            waits.result(timeout=0.5)
        other.commit()
        done = waits.result(timeout=10)
    if second == "undo":
        assert done.status_code != 200 and "changed since" in done.text
        assert cells(owner, SHED)["estimate_cents"] == "$99"
    else:
        assert done.status_code == 200
        undo(owner, id)
        assert cells(owner, SHED)["estimate_cents"] == "$99"


def test_a_job_that_was_just_added_waits_for_a_priority(web: World, owner: Browser) -> None:
    asked = ask(
        *(owner, "job"),
        **{"item": "Range hood", "name": "Wash the filter", "every": "every 3 months"},
        risk="danger",
    )
    assert asked.status_code == 200, asked.text
    assert owner.post(f"/api/proposals/{asked.json()['proposal']}/approve").status_code == 200
    row = f"J{web.value('select max(id) from job')}"
    assert row in order(owner)["Not set"]
    save(owner, "work_placed", row=row, group="Immediate", before=RAILING)
    assert order(owner)["Immediate"] == [row, RAILING]


# --- who may, and what is shown ---


def test_a_viewer_sees_the_list_and_changes_nothing(web: World, home: Home) -> None:
    owner = Browser(web.app)
    owner.become(str(web.owner()))
    change = save(owner, "work_edited", row=SHED, field="who", value="Ourselves")
    viewer = Browser(web.app)
    viewer.become(web.add_viewer())
    before = home.log()
    assert order(viewer)["Immediate"] == [RAILING]
    for form, values in {
        "work_placed": {"row": SHED, "group": "Soon"},
        "work_edited": {"row": SHED, "field": "name", "value": "x"},
        "work_list_done": {"row": SHED},
        "work_reopened": {"row": "W1"},
        "repair_removed": {"row": SHED},
        "work_list_add": {"item": "Roof", "name": "It leaks"},
        "taken_back": {"change": change},
    }.items():
        asked = ask(viewer, form, **values)
        assert asked.status_code == 400 and "only an owner" in asked.text, form
    assert home.log() == before


def test_no_agent_can_propose_any_of_it(home: Home) -> None:
    """The harness stores any kind that a tool returns, so call the one that can propose."""
    home.load([*HOUSE, *REPAIRS])
    [only] = [tool for tool in tools_for(home.look()) if tool.effect != "read"]
    context = ToolContext(uuid4(), uuid4(), uuid4(), "owner", "home_agent", "home_maintenance")
    for row in ("J2", RAILING, SHED):  # a late job, and repairs with and without a priority
        proposal = only.handler(context, only.args_model(job=row, because=[]))
        assert isinstance(proposal, Proposal) and proposal.kind == "remind"


def test_a_long_list_is_shown_whole(web: World, owner: Browser, home: Home) -> None:
    home.conn.execute(
        "insert into repair (item_id, name, details)"
        " select 1, 'Crack ' || n, repeat('w', 500) from generate_series(1, 120) n"
    )
    assert len(order(owner)["Not set"]) >= 120


def test_the_page_says_what_nobody_knows(web: World, owner: Browser) -> None:
    view = owner.http.get("/api/screens/work").json()["view"]
    assert "1 is immediate. 3 are late." in str(view)
    assert view["headline"] == "10 things to do in the house"
    assert cells(owner, SHED)["estimate_cents"] == ""  # and not $0
    assert cells(owner, SHED)["do_by"] == "No date"
    to_do, _ = grids(owner)
    assert all(column["means"] for column in to_do["columns"])


# --- a house from before ---


def test_a_house_from_before_keeps_everything(fresh_settings: DbSettings, tmp_path: Path) -> None:
    """What `redoubt db setup` does to a log that is in use, after an update."""
    old = tmp_path / "migrations"
    old.mkdir()
    for file in sorted(DB.migrations_dir.glob("*.sql"))[:3]:
        (old / file.name).write_text(file.read_text())
    before = replace(DB, migrations_dir=old)
    bootstrap(fresh_settings, [before])
    run_migrations(fresh_settings, [before])
    fill = (
        "with home as (insert into household (name) values ('Ours') returning id)"
        " insert into item (household_id, name, place) select id, 'Deck', 'Outside' from home",
        "insert into job (item_id, name, every_days, risk) values (1, 'Seal it', 700, 'damage')",
        "insert into work (job_id, done_on, cost_cents) values (1, '2025-06-01', 9000)",
        "insert into repair (item_id, name, details, noticed_on, estimate_cents)"
        " select 1, 'Board ' || n, 'Soft', '2026-05-01', 100 * n from generate_series(1, 60) n",
        "insert into repair (item_id, name, fixed, fixed_on, cost_cents)"
        " select 1, 'Nail ' || n, true, '2026-06-01', 500 from generate_series(1, 20) n",
    )
    tables = {
        "item": "*",
        "job": "id, item_id, name, every_days, risk",
        "work": "*",
        "repair": "id, item_id, name, details, noticed_on, estimate_cents, fixed, fixed_on,"
        " cost_cents",
    }

    def read() -> dict[str, list[Any]]:
        with fresh_settings.connect(APP_ROLE, autocommit=True) as conn:
            return {
                table: conn.execute(f"select {names} from {table} order by id".encode()).fetchall()
                for table, names in tables.items()
            }

    with fresh_settings.connect(APP_ROLE, autocommit=True) as conn:
        for one in fill:
            conn.execute(one.encode())
    had = read()
    assert len(had["repair"]) == 80
    run_migrations(fresh_settings, [DB])
    assert read() == had
    with fresh_settings.connect(APP_ROLE, autocommit=True) as conn:
        said = conn.execute(
            "select count(priority), count(who), count(do_by), count(rank) from repair"
        ).fetchone()
    assert said == (0, 0, 0, 0)


def test_only_repairs_can_be_removed_and_only_work_that_is_not_due_soon_is_held_back(
    owner: Browser,
) -> None:
    rows = grids(owner)[0]["rows"]
    held = {row["name"] for row in rows if row["later"]}
    assert held == {"Furnace: Have it serviced", "Dryer: Clean the vent"}
    assert {row["id"][0] for row in rows if row["removable"]} == {"R"}
    assert all(row["removable"] for row in rows if row["id"][0] == "R")
