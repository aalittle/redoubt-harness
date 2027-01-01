"""The chat, with a stand-in for the model: what the page shows of what it did, and what it asks."""

import re

from model import Model
from playwright.sync_api import Page, expect
from served import Redoubt, Visit
from steps import enter, press, said

from redoubt.api.guard import COOKIE

JOBS = "select count(*) from pack_home_maintenance.job"
BASEMENT = "SELECT item FROM home.jobs WHERE place = 'Basement' GROUP BY item ORDER BY item"


def ask(page: Page, question: str) -> None:
    field = page.get_by_role("textbox", name=re.compile("^(Your question|What next)"))
    field.fill(question)
    expect(page.get_by_role("button", name="Send")).to_be_enabled()
    field.press("Enter")


def beside(page: Page) -> None:
    """Redoubt Home, with the chat beside its page."""
    enter(page, "Home")
    page.get_by_role("button", name="Chat panel").click()


def test_an_answer_and_what_it_rests_on(both: Redoubt, model: Model, visit: Visit) -> None:
    """Each query is beside the answer with its rows. A query that fails is said to have failed."""
    page = visit(both)
    beside(page)
    chat = page.get_by_role("complementary", name="Chat")
    model.calls("run_query", looking_for="What is in the basement", sql=BASEMENT)
    model.says("The furnace and the water heater.")
    ask(page, "What is in the basement?")
    expect(chat.get_by_text("The furnace and the water heater.", exact=True).first).to_be_visible()
    step = chat.get_by_text("Looked up")
    expect(step).to_contain_text("What is in the basement 2 rows")
    step.click()
    expect(chat.get_by_role("row", name="Water heater")).to_be_visible()
    expect(chat.get_by_text("Check them against the rows above.")).to_be_visible()

    model.calls("run_query", looking_for="Who is here", sql="SELECT * FROM public.membership")
    model.says("I can't see that.", "I can't see that.")
    chat.get_by_role("button", name="What is late now?").click()  # one that it offers
    expect(chat.get_by_text("The database refused it")).to_be_visible()
    chat.get_by_role("button", name="See every step").last.click()
    expect(
        page.get_by_role("main").get_by_role("button", name=re.compile("^Question received")).first
    ).to_be_visible()


def test_a_change_waits_for_a_yes(both: Redoubt, model: Model, visit: Visit) -> None:
    """What the model proposes is stored when the person says so, and can be undone. No means no."""
    before = both.stored(JOBS)
    page = visit(both)
    beside(page)
    chimney = {"item": "Chimney", "name": "Have it swept", "every_days": 365, "risk": "danger"}
    card = page.get_by_role("region", name="A change that waits for you")
    model.calls("propose_job", **chimney)
    ask(page, "Add a yearly chimney check")
    expect(card).to_contain_text("Have it swept")
    press(card.get_by_role("button", name=re.compile("^Don.t save it")))
    expect(card).to_have_count(0)
    assert both.stored(JOBS) == before

    model.calls("propose_job", **chimney)
    ask(page, "Add it after all")
    press(card.get_by_role("button", name="Save it", exact=True))
    expect(card).to_have_count(0)
    assert both.stored(JOBS) == [(before[0][0] + 1,)]
    chat = page.get_by_role("complementary", name="Chat")
    press(chat.get_by_role("button", name=re.compile("^Undo")))
    expect(chat.get_by_role("button", name=re.compile("^Undo"))).to_have_count(0)
    assert both.stored(JOBS) == before


def test_stopping_an_answer(both: Redoubt, model: Model, visit: Visit) -> None:
    page = visit(both)
    beside(page)
    chat = page.get_by_role("complementary", name="Chat")
    model.calls("run_query", looking_for="What is in the attic", sql=BASEMENT)
    with model.thinking():
        ask(page, "What is in the attic?")
        expect(chat.get_by_role("progressbar", name="Answer")).to_be_visible()
        chat.get_by_role("button", name="Stop").click()
        expect(chat.get_by_text("It stops after this step.")).to_be_visible()
    expect(chat.get_by_role("progressbar")).to_have_count(0)
    expect(chat.get_by_text("There is no answer", exact=True)).to_be_visible()


def test_asking_about_a_row(both: Redoubt, model: Model, visit: Visit) -> None:
    """A row of the page goes into the question, and the model gets what stands in it."""
    page = visit(both)
    enter(page, "Home", "Work list")
    page.get_by_role("button", name="Furnace: Change the filter", exact=True).click()
    page.get_by_role("button", name=re.compile("^Ask about this: Furnace")).click()
    chat = page.get_by_role("complementary", name="Chat")
    expect(chat.get_by_text("About Furnace: Change the filter")).to_be_visible()
    chat.get_by_role("button", name=re.compile("^Take it off")).click()
    chat.get_by_role("button", name="Ask about this page").click()
    expect(chat.get_by_text("About the page Work list")).to_be_visible()
    page.get_by_role("button", name=re.compile("^Ask about this: Furnace")).click()
    model.says("It keeps dust out of the furnace.")
    ask(page, "What is it for?")
    expect(chat.get_by_text("It keeps dust out of the furnace.", exact=True).first).to_be_visible()
    expect(chat.get_by_text("from what stands there")).to_be_visible()
    assert "every 90 days" in str(model.asked[-1]["messages"]).lower()


def test_earlier_chats(both: Redoubt, model: Model, visit: Visit) -> None:
    """On the chat's own page a chat is kept, opened again, and deleted once the person is sure."""
    chats = "select count(*) from chat"
    page = visit(both)
    page.get_by_role("link", name="Chat", exact=True).click()
    latest = page.get_by_role("navigation", name="Latest chats")
    model.says("One.", "Two.")
    ask(page, "The first question")
    expect(page.get_by_text("One.", exact=True).first).to_be_visible()
    page.get_by_role("button", name="New chat").click()
    expect(page.get_by_role("heading", name="Ask anything.")).to_be_visible()
    page.get_by_role("checkbox", name="Redoubt Home").click()
    expect(page.get_by_text("It can suggest changes in Redoubt Home only.")).to_be_visible()
    ask(page, "The second question")
    expect(page.get_by_text("Two.", exact=True).first).to_be_visible()

    latest.get_by_role("button", name="The first question").click()
    expect(page.get_by_text("One.", exact=True).first).to_be_visible()
    page.go_back()
    expect(page.get_by_text("Two.", exact=True).first).to_be_visible()

    page.get_by_role("button", name="All chats").click()
    first = page.get_by_role("button", name=re.compile("^Delete.*The first question"))
    first.click()
    page.get_by_role("button", name="Keep it").click()
    assert both.stored(chats) == [(2,)]
    first.click()
    press(page.get_by_role("button", name="Delete it"))
    said(page, "The chat is deleted.")
    expect(first).to_have_count(0)
    assert both.stored(chats) == [(1,)]
    page.get_by_role("button", name="Delete all").click()
    press(page.get_by_role("button", name="Delete them all"))
    expect(page.get_by_text("There are none yet.")).to_be_visible()
    assert both.stored(chats) == [(0,)]


def test_the_chat_asks_who_it_is(both: Redoubt, model: Model, visit: Visit) -> None:
    """With two people it asks who is there. Each has only their own chats, and a viewer's chat
    can't change anything."""
    both.add_viewer("Robin")
    page = visit(both)
    page.get_by_role("link", name="Chat", exact=True).click()
    page.get_by_role("button", name="Sam, owner").click()
    model.says("One.")
    ask(page, "A question of Sam")
    expect(page.get_by_text("One.", exact=True).first).to_be_visible()
    page.get_by_role("combobox", name=re.compile("^Who uses")).click()
    page.get_by_role("option", name="Robin, viewer").click()
    expect(page.get_by_role("heading", name="Ask anything.")).to_be_visible()
    expect(page.get_by_text("A question of Sam")).to_have_count(0)
    expect(page.get_by_text("It can only read.")).to_be_visible()


def test_the_address_of_a_chat_outlasts_the_question_of_who_it_is(
    both: Redoubt, model: Model, visit: Visit
) -> None:
    """The page forgets who is there after twelve hours. A bookmark still leads to its own chat."""
    both.add_viewer("Robin")
    page = visit(both)
    page.get_by_role("link", name="Chat", exact=True).click()
    page.get_by_role("button", name="Sam, owner").click()
    model.says("One.", "Two.")
    ask(page, "The first question")
    expect(page.get_by_text("One.", exact=True).first).to_be_visible()
    expect(page).to_have_url(re.compile("/chat/#/.+"))
    bookmark = page.url
    page.get_by_role("button", name="New chat").click()
    expect(page.get_by_role("heading", name="Ask anything.")).to_be_visible()
    ask(page, "The second question")
    expect(page.get_by_text("Two.", exact=True).first).to_be_visible()

    page.goto("about:blank")
    page.context.clear_cookies(name=COOKIE)
    page.goto(bookmark)
    page.get_by_role("button", name="Sam, owner").click()
    expect(page.get_by_text("One.", exact=True).first).to_be_visible()
    expect(page).to_have_url(bookmark)
