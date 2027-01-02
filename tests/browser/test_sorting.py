"""Sorting what was imported, one question at a time and by signing for what is known."""

from playwright.sync_api import expect
from served import Redoubt, Visit
from steps import choose, enter, press, said, undo

SORTED = (
    "select h.note, c.name from pack_garden.harvest h join pack_garden.crop c on c.id = h.crop_id"
    " order by h.note, h.grams"
)


def test_one_question_at_a_time(planted: Redoubt, visit: Visit) -> None:
    """An answer is saved at once. Undo asks it again, and a row that was unticked is asked next."""
    page = visit(planted)
    enter(page, "Allotment", "Review")
    squash = page.get_by_role("region", name="What is mystery squash?")
    expect(squash).to_be_visible()
    choose(page, "Choose a crop or hint for mystery squash", "Leeks")
    said(page, "2 harvests at mystery squash are in Leeks.")
    assert planted.stored(SORTED) == [("mystery squash", "Leeks")] * 2
    expect(page.get_by_text("Always file mystery squash there?")).to_be_visible()
    undo(page)
    expect(squash).to_be_visible()
    assert planted.stored(SORTED) == []

    squash.get_by_text("See the 2 harvests").click()
    squash.get_by_role("checkbox").first.click()
    expect(squash).to_contain_text("1 of its 2 harvests.")
    choose(page, "Choose a crop or hint for mystery squash", "Leeks")
    said(page, "1 harvest at mystery squash is in Leeks.")
    expect(squash).to_be_visible()
    page.get_by_role("button", name="Answer pumpkin first").click()
    choose(page, "Choose a crop or hint for pumpkin", "Beans")
    said(page, "1 harvest at pumpkin is in Beans.")
    press(page.get_by_role("button", name="Always file it there"))
    said(page, "The next one like pumpkin is suggested as Beans.")
    assert planted.stored("select hint from pack_garden.crop where name = 'Beans'") == [
        ("pumpkin",)
    ]


def test_signing_for_what_is_known(planted: Redoubt, visit: Visit) -> None:
    """What matches an earlier choice is signed for together. One can be asked about first."""
    page = visit(planted)
    enter(page, "Allotment", "Review")
    press(page.get_by_role("button", name="Ask me about small leeks instead"))
    press(page.get_by_role("button", name="Yes, Leeks"))
    said(page, "1 harvest at small leeks is in Leeks.")
    press(page.get_by_role("button", name="Sign for this one"))
    said(page, "Signed. 2 harvests saved.")
    expect(page.get_by_role("button", name="Ask me about runner beans instead")).to_have_count(0)
    assert planted.stored(SORTED) == [("runner beans", "Beans")] * 2 + [("small leeks", "Leeks")]
    press(page.get_by_role("button", name="Take it back"))
    expect(page.get_by_role("button", name="Ask me about runner beans instead")).to_be_visible()
    assert planted.stored(SORTED) == [("small leeks", "Leeks")]


def test_looking_for_suggestions(planted: Redoubt, visit: Visit) -> None:
    """With no model, the rules are still looked at, and the page says what they found."""
    page = visit(planted)
    enter(page, "Allotment", "Review")
    page.get_by_role("button", name="Look for suggestions").click()
    said(page, "0 suggested.")
