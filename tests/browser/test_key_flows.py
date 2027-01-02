"""The key flows, as a person goes through them: what the page says, and what was stored."""

import re
from pathlib import Path

from playwright.sync_api import Route, expect
from served import Redoubt, Visit
from steps import as_person, choose, enter, go, loaded, press, said, undo

WORK = "select job_id, done_on::text from pack_home_maintenance.work order by id"
LATE = "Front door: Oil the hinges"
FILTER = "Furnace: Change the filter"


def test_every_place_opens(both: Redoubt, visit: Visit) -> None:
    """Every place in both apps opens, and every page in it."""
    page = visit(both)
    opened: list[str] = []
    for app in ("Allotment", "Home"):
        enter(page, app)
        menu = page.get_by_role("banner").get_by_role("link")
        pages = page.locator("nav.tabs").get_by_role("link")
        loaded(page)
        for place in range(menu.count()):
            menu.nth(place).click()
            expect(menu.nth(place)).to_have_attribute("aria-current", "page")
            loaded(page)
            opened.append(f"{app} {page.url}")
            for one in range(1, pages.count()):  # the place opened on its first page
                pages.nth(one).click()
                expect(pages.nth(one)).to_have_attribute("aria-current", "page")
                loaded(page)
                opened.append(f"{app} {page.url}")
    assert len(set(opened)) == len(opened) >= 16, opened


def test_what_to_fix_first(both: Redoubt, visit: Visit) -> None:
    """Without a model, Find out runs its checks in order. What it proposes waits for a yes."""
    reminders = "select count(*) from pack_home_maintenance.reminder"
    page = visit(both)
    enter(page, "Home")
    press(page.get_by_role("button", name="Find out"))
    first = page.get_by_role("heading", name="Water heater: Check and flush the tank, first")
    expect(first).to_be_visible()
    expect(
        page.get_by_role("main").get_by_text("It is saved only if you approve it.")
    ).to_be_visible()
    assert both.stored(reminders) == [(0,)]
    go(page, "Review")
    press(page.get_by_role("button", name=re.compile("^Approve")))
    said(page, "Done: 1 row changed.")
    assert both.stored(reminders) == [(1,)]


def test_to_do(both: Redoubt, visit: Visit) -> None:
    """Late work is said to be done with one button. It is stored once a person approves it."""
    before = both.stored(WORK)
    page = visit(both)
    enter(page, "Home", "Review")
    expect(page.get_by_role("heading", name="3 things need you.")).to_be_visible()
    row = page.get_by_role("main").get_by_role("listitem").filter(has_text=LATE)
    press(row.get_by_role("button", name="I did this today"))
    expect(row.get_by_role("button", name="Waiting in Review")).to_be_visible()
    assert both.stored(WORK) == before
    press(page.get_by_role("button", name="Approve: Work done, 2026-11-02"))
    said(page, "Done: 1 row changed.")
    expect(page.get_by_role("heading", name="2 things need you.")).to_be_visible()
    [new] = [one for one in both.stored(WORK) if one not in before]
    assert new[1] == "2026-11-02"


def test_work_list(both: Redoubt, visit: Visit) -> None:
    """A priority is set in the table. It is still there after the page loads again, until Undo."""
    stored = "select priority from pack_home_maintenance.job where name = 'Change the filter'"
    page = visit(both)
    enter(page, "Home", "Work list")
    soon = page.get_by_role("group", name=f"Priority, {FILTER}").get_by_role("button", name="Soon")
    soon.click()
    said(page, f"Saved. {FILTER} is under Soon.")
    assert both.stored(stored) == [("soon",)]
    page.reload()
    chosen = page.get_by_role("combobox", name=f"Priority, {FILTER}")
    expect(chosen).to_have_text("Soon")
    choose(page, f"Priority, {FILTER}", "Minor")
    said(page, f"Saved. {FILTER} is under Minor.")
    undo(page)
    assert both.stored(stored) == [("soon",)]


def test_add_to_the_work_list(both: Redoubt, visit: Visit) -> None:
    """A note, and work that comes back, are saved on the press. Undo takes each out again."""
    notes = "select said from pack_home_maintenance.noticed where said like 'It beeps%%'"
    jobs = "select every_days from pack_home_maintenance.job where name = 'Oil the chain'"
    page = visit(both)
    enter(page, "Home", "Work list")
    press(page.get_by_role("button", name="Add a note"))
    form = page.get_by_role("form", name="Add a note")
    choose(page, "About", "Smoke alarms")
    form.get_by_role("textbox", name="What you noticed").fill("It beeps at night")
    press(form.get_by_role("button", name="Add the note"))
    said(page, "Saved. The note about Smoke alarms is in the log.")
    assert both.stored(notes) == [("It beeps at night",)]
    expect(page.get_by_role("button", name="Add a note")).to_be_focused()
    undo(page)
    assert both.stored(notes) == []

    press(page.get_by_role("button", name="Add work that comes back"))
    form = page.get_by_role("form", name="Add work that comes back")
    form.get_by_role("textbox", name="About").fill("Garage door")
    form.get_by_role("textbox", name="Work", exact=True).fill("Oil the chain")
    form.get_by_role("textbox", name="How often").fill("every 6 months")
    form.get_by_role("textbox", name="Day it was last done").fill("today")
    press(form.get_by_role("button", name="Add the work"))
    said(page, "Garage door: Oil the chain is on the list. It is due on")
    assert both.stored(jobs) == [(180,)]
    # It isn't due for months, and is shown all the same, or it would seem to be lost.
    row = page.get_by_role("button", name="Garage door: Oil the chain", exact=True)
    expect(row).to_be_focused()
    undo(page)
    expect(row).to_have_count(0)
    assert both.stored(jobs) == []


def test_review_is_at_the_foot_of_the_menu(both: Redoubt, visit: Visit) -> None:
    """Above Ask on a computer, and last in the row of a phone, each time with its number."""
    page = visit(both)
    enter(page, "Home")
    loaded(page)
    foot = page.get_by_role("navigation", name="More places").get_by_role("link")
    places = page.get_by_role("navigation", name="Places", exact=True).get_by_role("link")
    expect(foot).to_have_text(["Review3 waiting", "Ask", "Settings"])
    expect(places).to_have_text(["Overview", "Work list", "Costs"])
    page.set_viewport_size({"width": 320, "height": 640})
    expect(places).to_have_text(["Overview", "Work list", "Costs", "Review3 waiting"])
    expect(foot).to_have_text(["Ask"])
    places.last.click()
    expect(page.get_by_role("heading", name="3 things need you.")).to_be_visible()
    expect(places.last).to_have_attribute("aria-current", "page")


def test_costs(both: Redoubt, visit: Visit) -> None:
    """A number opens the rows it was added up from, and they come to the same."""
    page = visit(both)
    enter(page, "Home", "Costs")
    total = page.get_by_role("button", name=re.compile(r"^Since December 2025 \$484\.00"))
    total.click()
    rows = page.get_by_role("region", name="Behind this number")
    expect(rows.get_by_role("row", name="Together $484.00")).to_be_visible()
    rows.get_by_role("button", name="Close").click()
    expect(rows).to_have_count(0)
    expect(total).to_be_focused()


def test_ask(both: Redoubt, visit: Visit) -> None:
    """A question gets its rows with no model. It opens again from the earlier ones."""
    page = visit(both)
    enter(page, "Home", "Ask")
    field = page.get_by_role("textbox", name="Ask about the house")
    field.fill("What is late?")
    field.press("Enter")
    row = page.get_by_role("row", name=re.compile("^Front door Oil the hinges"))
    expect(row).to_contain_text("105 days late")
    field.fill("Which repairs are open?")
    field.press("Enter")
    expect(page.get_by_role("heading", name="Which repairs are open?")).to_be_visible()
    expect(row).to_have_count(0)
    page.get_by_role("main").get_by_role("link", name=re.compile("What is late")).click()
    expect(row).to_be_visible()


def test_first_file(empty: Redoubt, visit: Visit, tmp_path: Path) -> None:
    """A first file makes the household, and its first list is saved. Nothing goes in before."""
    harvests = "select note, grams from pack_garden.harvest order by grams"
    file = tmp_path / "june.csv"
    file.write_text("North,1200,runner beans\nSouth,300,mystery squash\n")
    page = visit(empty)
    page.locator("input[type=file]").set_input_files(file)
    page.get_by_role("button", name="Next").click()
    expect(page.get_by_role("heading", name="What beds are in june.csv?")).to_be_visible()
    choose(page, "Kind of bed", "ground")
    assert empty.stored(harvests) == []
    press(page.get_by_role("button", name="Add what is new"))
    expect(page.get_by_role("heading", name="2 harvests are in.")).to_be_visible()
    assert empty.stored(harvests) == [("mystery squash", 300), ("runner beans", 1200)]

    # The list is there for a moment before the model is asked, and takes no press while it is.
    expect(page.get_by_text("It could not finish")).to_be_visible()
    page.get_by_role("textbox", name="Name for Leeks").fill("Squash")
    press(page.get_by_role("button", name="Save 2"))
    expect(page.get_by_role("heading", name="Saved")).to_be_visible()
    assert empty.stored("select name from pack_garden.crop order by name") == [
        ("Beans",),
        ("Squash",),
    ]


def test_people_and_notes(both: Redoubt, visit: Visit) -> None:
    """An owner adds a person, who can look but not change, and does not see the owner's note."""
    page = visit(both)
    enter(page, "Home", "Settings")
    page.get_by_role("textbox", name="Note").fill("We like quiet mornings")
    press(page.get_by_role("button", name="Remember this"))
    mine = page.get_by_role("group", name="Your notes")
    expect(mine.get_by_text("We like quiet mornings")).to_be_visible()
    page.get_by_role("link", name="People and permissions").click()
    page.get_by_role("textbox", name="Name").fill("Robin")
    press(page.get_by_role("button", name="Add this person"))
    said(page, "Robin is added.")
    as_person(page, "Robin, viewer")
    # What is not there has to be looked for once the rest is, or it could still be on its way.
    with page.expect_response(re.compile("/memory$")) as notes:
        go(page, "Settings")
    assert "quiet mornings" not in notes.value.text()
    expect(page.get_by_role("heading", name="0 rules and 0 notes.")).to_be_visible()
    expect(page.get_by_text("We like quiet mornings")).to_have_count(0)
    go(page, "Work list")
    expect(page.get_by_role("button", name=FILTER, exact=True)).to_be_visible()
    expect(page.get_by_role("button", name=f"Done: {FILTER}")).to_have_count(0)


def test_search(both: Redoubt, visit: Visit) -> None:
    """Every page in every app's menu is in the search. The keyboard alone opens one, in another
    app too, and what is typed is not sent anywhere."""
    page = visit(both)
    enter(page, "Home")
    loaded(page)
    places = [
        f"{name} Home" for name in page.get_by_role("banner").get_by_role("link").all_inner_texts()
    ]
    enter(page, "Allotment")
    loaded(page)
    bar = page.get_by_role("navigation", name="Chat and apps")
    bar.get_by_role("link", name="Allotment").last.focus()
    page.keyboard.press("Control+k")
    field = page.get_by_role("combobox", name="Search, or go to a page")
    options = page.get_by_role("listbox", name="Pages and actions").get_by_role("option")
    expect(field).to_be_focused()
    expect(options.filter(has_text="Work list")).to_be_visible()  # the other app's pages are here
    expect(options.first).to_contain_text("Allotment")  # the open app's come first
    names = [" ".join(text.split()) for text in options.all_inner_texts()]
    for place in places:
        label = re.sub(
            r"\s*\d+ waiting(?= Home$)", "", " ".join(place.split())
        )  # without how many wait
        assert label.startswith("Settings") or label in names, (label, names)
    page.keyboard.press("Escape")
    expect(field).to_have_count(0)
    expect(bar.get_by_role("link", name="Allotment").last).to_be_focused()

    page.keyboard.press("Control+k")
    expect(options.filter(has_text="Work list")).to_be_visible()
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url))
    page.keyboard.type("nothing like it")
    expect(page.get_by_text("No page has that name.")).to_be_visible()
    field.fill("home cost")
    expect(page.get_by_role("status").filter(has_text="1 found.")).to_have_count(1)
    expect(options).to_have_attribute("aria-selected", "true")
    assert asked == []
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile("/apps/home_maintenance/#/Letter/costs$"))
    expect(page.get_by_role("main")).to_be_focused()
    loaded(page)

    page.get_by_role("button", name="Search, or go to a page").click()
    field.fill("show the chat")
    page.keyboard.press("Enter")
    expect(page.get_by_role("button", name="Hide the chat")).to_be_visible()
    page.keyboard.press("Control+k")
    page.evaluate(  # closed and opened again, before the page hears that it closed
        """() => {
            document.querySelector("dialog.finder").close();
            const keys = { key: "k", ctrlKey: true, bubbles: true };
            document.body.dispatchEvent(new KeyboardEvent("keydown", keys));
        }"""
    )
    page.wait_for_timeout(200)
    expect(field).to_be_focused()
    page.keyboard.press("ArrowUp")  # from the first to the last
    expect(options.last).to_have_attribute("aria-selected", "true")


def test_search_closes_a_chat_that_would_hide_the_page(both: Redoubt, visit: Visit) -> None:
    """Return works too before the pages are read."""
    page = visit(both)
    enter(page, "Home")
    page.set_viewport_size({"width": 1000, "height": 700})
    page.get_by_role("button", name="Chat panel").click()
    expect(page.get_by_role("button", name="Hide the chat")).to_be_visible()
    page.keyboard.press("Control+k")
    page.keyboard.type("costs")
    page.keyboard.press("Enter")
    expect(page.get_by_role("button", name="Hide the chat")).to_have_count(0)
    expect(page.get_by_role("main")).to_be_focused()


def test_search_leads_away_from_an_app_that_does_not_open(both: Redoubt, visit: Visit) -> None:
    page = visit(both)
    enter(page, "Home")
    loaded(page)
    page.route("**/api/apps/garden/pack", lambda _: None)  # it never answers
    page.get_by_role("navigation", name="Chat and apps").get_by_role(
        "link", name="Allotment"
    ).last.click()
    expect(page).to_have_url(re.compile("/apps/garden/"))
    page.keyboard.press("Control+k")
    page.keyboard.type("costs")
    options = page.get_by_role("listbox", name="Pages and actions").get_by_role("option")
    expect(options).to_have_count(1)
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile("/apps/home_maintenance/#/Letter/costs$"))
    loaded(page)


def test_search_while_the_app_changes(both: Redoubt, visit: Visit) -> None:
    """A menu that was asked for before the next app is there is dropped when it comes, so it has to
    be asked for again, or the list would stay empty."""
    page = visit(both)
    enter(page, "Home")
    loaded(page)
    page.evaluate(  # the search opens right after the press, and each menu takes a while
        """() => {
            const ask = window.fetch;
            const wait = () => new Promise((go) => setTimeout(go, 300));
            const late = (to, how) => wait().then(() => ask(to, how));
            window.fetch = (to, how) => (String(to).endsWith("/pack") ? late : ask)(to, how);
            document.querySelector('#apps a[href="/apps/garden/"]').click();
            const keys = { key: "k", ctrlKey: true, bubbles: true };
            document.body.dispatchEvent(new KeyboardEvent("keydown", keys));
        }"""
    )
    expect(page).to_have_url(re.compile("/apps/garden/"))
    options = page.get_by_role("listbox", name="Pages and actions").get_by_role("option")
    expect(options.filter(has_text="Work list")).to_be_visible()


def test_search_keeps_the_address_of_the_open_chat(both: Redoubt, visit: Visit) -> None:
    page = visit(both)
    enter(page, "Home")
    loaded(page)
    page.keyboard.press("Control+k")
    page.keyboard.type("chat")
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile("/chat/$"))
    expect(page.get_by_role("main")).to_be_focused()
    # Only then has the page written its own address, which would take this one's place.
    expect(page.get_by_role("main").get_by_role("heading", name="Ask anything.")).to_be_visible()
    page.evaluate("history.replaceState(null, '', '#/a-chat')")  # as the page names an open one
    page.keyboard.press("Control+k")
    page.keyboard.type("chat")
    page.keyboard.press("Enter")
    expect(page.get_by_role("listbox", name="Pages and actions")).to_have_count(0)
    expect(page).to_have_url(re.compile("/chat/#/a-chat$"))


def test_search_on_a_phone_with_one_app(both: Redoubt, visit: Visit) -> None:
    """One app that has no chat has no other names in the bar, and still a search."""
    page = visit(both)

    def one(route: Route) -> None:
        apps = route.fetch().json()["apps"]
        route.fulfill(json={"apps": [{**apps[0], "chat": False}]})

    page.route("**/api/apps", one)
    page.reload()
    loaded(page)
    bar = page.get_by_role("navigation", name="Chat and apps")
    expect(bar.get_by_role("list")).to_have_count(0)  # the brand says which one it is
    page.set_viewport_size({"width": 390, "height": 700})
    bar.get_by_role("button", name="Redoubt").click()
    bar.get_by_role("button", name="Search", exact=True).click()
    expect(page.get_by_role("combobox", name="Search, or go to a page")).to_be_focused()
