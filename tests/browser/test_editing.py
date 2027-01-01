"""Changing rows in a table, as on the work list."""

import re
from datetime import date

from playwright.sync_api import Page, expect
from served import Redoubt, Visit
from steps import choose, enter, press, said, undo

FILTER = "Furnace: Change the filter"
LEAVES = "Gutters: Clear the leaves"
HINGES = "Front door: Oil the hinges"
ALARMS = "Smoke alarms: Test each alarm"
HEATER = "Water heater: Check and flush the tank"
EVERY = "select every_days from pack_home_maintenance.job where name = 'Change the filter'"


def names(page: Page) -> list[str]:
    """The work on the list, from the top."""
    return page.get_by_role("main").get_by_role("rowheader").get_by_role("button").all_inner_texts()


def grip(page: Page, name: str):
    return page.get_by_role("button", name=f"Move {name}")


def test_a_field_is_saved_when_it_is_left(both: Redoubt, visit: Visit, refusals: set[str]) -> None:
    """A value that can't be is refused, and stays to be corrected. Escape gives back what was."""
    page = visit(both)
    enter(page, "Home", "Work list")
    page.get_by_role("button", name=FILTER, exact=True).click()
    row = page.get_by_role("group", name=FILTER, exact=True)
    every = row.get_by_role("textbox", name="Comes back every")
    expect(every).to_have_value("90 days")
    every.fill("sometimes")
    every.press("Escape")
    expect(every).to_have_value("90 days")

    refusals.add("work_edited")
    every.fill("sometimes")
    every.press("Enter")
    expect(row.get_by_role("alert").filter(has_text="Not saved.")).to_be_visible()
    expect(every).to_have_value("sometimes")
    assert both.stored(EVERY) == [(90,)]

    every.fill("120")
    every.press("Enter")
    said(page, "Saved.")
    expect(every).to_have_value("120 days")
    assert both.stored(EVERY) == [(120,)]
    row.get_by_role("textbox", name="More about it").fill("It is behind the grey door.")
    choose(page, "If it waits, the risk is", "Danger")  # leaving the field saves it
    expect(row.get_by_role("combobox", name="If it waits, the risk is")).to_have_text("Danger")
    page.reload()
    page.get_by_role("button", name=FILTER, exact=True).click()
    expect(row.get_by_role("textbox", name="More about it")).to_have_value(
        "It is behind the grey door."
    )
    row.get_by_role("button", name="Close").click()
    expect(row).to_have_count(0)


def test_a_repair_is_added_and_removed(both: Redoubt, visit: Visit) -> None:
    repairs = "select name from pack_home_maintenance.repair"
    page = visit(both)
    enter(page, "Home", "Work list")
    add = page.get_by_role("button", name="Add a repair", exact=True)
    add.click()
    form = page.get_by_role("form", name="Add a repair")
    expect(form.get_by_role("textbox").first).to_be_focused()
    page.keyboard.press("Escape")
    expect(form).to_have_count(0)
    expect(add).to_be_focused()

    add.click()
    form.get_by_role("textbox", name="Thing in the house").fill("Shed")
    form.get_by_role("textbox", name="What is wrong").fill("The lock sticks")
    form.get_by_role("button", name="Add the repair").click()
    lock = page.get_by_role("button", name="Shed: The lock sticks", exact=True)
    expect(lock).to_be_focused()
    assert both.stored(repairs) == [("The lock sticks",)]
    lock.click()
    press(page.get_by_role("button", name="Remove it: Shed: The lock sticks"))
    expect(lock).to_have_count(0)
    undo(page, "is removed.")
    expect(lock).to_be_visible()


def test_the_order(both: Redoubt, visit: Visit) -> None:
    """Rows move with the arrow keys, with the buttons in a row, and by dragging them."""
    page = visit(both)
    enter(page, "Home", "Work list")
    expect(page.get_by_role("button", name=ALARMS, exact=True)).to_be_visible()
    start = names(page)
    assert len(start) == 5
    second = start[1]
    grip(page, second).press("ArrowDown")
    grip(page, second).press("ArrowDown")
    said(page, f"{second}: 4 of 5")
    page.clock.fast_forward(1000)  # the keys rest, so it is sent
    said(page, "Saved.")
    after = [start[0], start[2], start[3], second, start[4]]
    assert names(page) == after

    page.get_by_role("button", name=second, exact=True).click()
    page.get_by_role("button", name="Move to top").click()
    after = [second, start[0], start[2], start[3], start[4]]
    expect(page.get_by_role("button", name="Move to top")).to_be_disabled()
    page.get_by_role("group", name=second, exact=True).get_by_role("button", name="Close").click()
    assert names(page) == after

    grip(page, second).hover()
    page.mouse.down()
    soon = page.get_by_role("rowheader", name=re.compile("^Soon 0"))
    soon.hover()
    soon.hover()  # two moves, as a hand makes
    page.mouse.up()
    said(page, "is under Soon.")
    page.reload()
    expect(page.get_by_role("combobox", name=f"Priority, {second}")).to_have_text("Soon")
    assert names(page) == [*after[1:], second]


def test_finding_work(both: Redoubt, visit: Visit) -> None:
    page = visit(both)
    enter(page, "Home", "Work list")
    find = page.get_by_role("textbox", name="Find work")
    find.fill("filter")
    expect(page.get_by_role("button", name=LEAVES, exact=True)).to_have_count(0)
    assert names(page) == [FILTER]
    find.fill("piano")
    page.get_by_role("button", name="Show everything again").click()
    expect(find).to_be_focused()
    expect(page.get_by_role("button", name=LEAVES, exact=True)).to_be_visible()
    choose(page, "Show", "Only repairs")
    expect(page.get_by_text("Nothing here has that in it.")).to_be_visible()
    choose(page, "Show", "Only work that comes back")
    assert len(names(page)) == 5
    choose(page, "Show", "All work")
    page.get_by_role("button", name="Show", exact=True).click()
    page.get_by_role("button", name="Hide", exact=True).click()
    assert len(names(page)) == 5
    page.get_by_role("button", name="What the columns mean").click()
    expect(page.get_by_role("term").filter(has_text="Priority")).to_be_visible()


def test_done_and_not_done(both: Redoubt, visit: Visit) -> None:
    """Work that is done goes to the other list, and can be taken back there."""
    done = "select done_on from pack_home_maintenance.work where done_on > '2026-10-01'"
    page = visit(both)
    enter(page, "Home", "Work list")
    page.get_by_role("button", name=f"Done: {HINGES}").click()
    expect(page.get_by_role("button", name=HINGES, exact=True)).to_have_count(0)
    page.get_by_role("button", name="Done 17").click()
    assert both.stored(done) == [(date(2026, 11, 2),)]
    press(page.get_by_role("button", name=f"Not done: {HINGES}").first)
    expect(page.get_by_role("button", name="Done 16")).to_be_visible()
    assert both.stored(done) == []


def test_the_list_on_a_phone(both: Redoubt, visit: Visit) -> None:
    """Each row is a card, with the same things to change."""
    page = visit(both)
    enter(page, "Home", "Work list")
    page.set_viewport_size({"width": 390, "height": 844})
    expect(page.get_by_role("table")).to_have_count(0)
    card = page.get_by_role("main").get_by_role("listitem").filter(has_text=HEATER).first
    card.get_by_role("button", name="Immediate").click()
    said(page, f"Saved. {HEATER} is under Immediate.")
    page.get_by_role("button", name=HEATER, exact=True).click()
    opened = page.get_by_role("group", name=HEATER, exact=True)
    choose(page, "Who does it", "Hire someone")
    said(page, "Saved.")
    expect(opened).to_contain_text("Order in Immediate")


def test_a_viewer_changes_nothing(both: Redoubt, visit: Visit) -> None:
    both.add_viewer("Robin")
    page = visit(both)
    page.get_by_role("button", name="Robin, viewer").click()  # two people, so it asks who it is
    enter(page, "Home", "Work list")
    page.get_by_role("button", name=FILTER, exact=True).click()
    row = page.get_by_role("group", name=FILTER, exact=True)
    expect(row).to_contain_text("90 days")
    for role in ("textbox", "combobox"):
        expect(row.get_by_role(role)).to_have_count(0)  # type: ignore[arg-type]
    expect(
        page.get_by_role("button", name=re.compile("^(Done:|Move |Add a repair)"))
    ).to_have_count(0)
