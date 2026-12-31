"""Overview answers, and stops: what stands on it, in which order, and where the rest is (#410)."""

from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
LETTER = (WEB / "Letter.tsx").read_text()
CSS = (WEB / "app" / "globals.css").read_text()
HOME = LETTER.split('<article className="sheet" hidden={!home}>')[1].split("</article>")[0]


def test_the_sentence_the_count_and_the_table_come_in_that_order() -> None:
    order = [
        "all.slice(0, Math.min(1, ends)).map(part)",
        "all.slice(1, ends).map(part)",
        "<Needed needs={needs} onOpen={onReview} />",
        "rest.filter((one) => !isSide(one)).map(part)",
        "side.map(part)",
        "Added up by code. No model was used.",
        "<Changed news={news} />",
        "<Ending limits={view.limits}",
    ]
    places = [HOME.index(one) for one in order]
    assert places == sorted(places)


def test_what_left_the_page_is_not_on_it() -> None:
    for gone in ("<Sentence", "<NoModel", "view.headline", "reader"):
        assert gone not in HOME, gone
    assert ") : open === STEPS ? (\n            <Ask" in LETTER


def test_what_changed_since_the_last_visit_is_one_line_until_it_is_opened() -> None:
    changed = (WEB / "Figures.tsx").read_text().split("export function Changed(")[1]
    assert "<summary>Since you last looked, {plural(" in changed.split("\n}\n")[0]


def test_a_person_who_can_only_look_is_told_who_can_settle_it() -> None:
    needs = (WEB / "Needs.tsx").read_text().split("export function Theirs(")[1].split("\n}\n")[0]
    assert "can settle this." in needs and "<Button" not in needs
    page = (WEB / "app" / "page.tsx").read_text()
    # The number at To do is for an owner. A viewer has no To do.
    assert 'const needs = member?.role === "owner" ? waits : null;' in page
    assert "<Theirs needs={theirs} who={settlers} />" in HOME


def test_each_state_of_the_board_has_its_words() -> None:
    assert "Adding up {thisMonth()}." in LETTER  # words first, then the shape of the page
    assert 'aria-hidden="true"' in LETTER.split("function Coming(")[1].split("\n}\n")[0]
    assert "view.starts && owner && files !== null" in HOME  # nothing yet, and the way to start
    assert "be added up." in HOME and "onAgain={() => void load()}" in HOME
    offer = (WEB / "Inquiry.tsx").read_text().split("export function Offer(")[1].split("\n}\n")[0]
    assert "The model is off. The same checks still run, in a fixed order." in offer
    assert "It is from ${clock(from)}." in (WEB / "Banner.tsx").read_text()


def test_the_box_on_the_chart_never_covers_the_sentence_under_it() -> None:
    assert ".drawing .tip { top: auto; bottom: calc(100% + 4px); }" in CSS


def test_what_the_agent_answers_is_not_all_about_money() -> None:
    """The shared page has no word of one app, and draws no bar for parts that have no size."""
    inquiry = (WEB / "Inquiry.tsx").read_text()
    assert "payment" not in inquiry and "plural(part.rows.length, detail)" in inquiry
    assert "{all > 0 && (" in inquiry and "{most > 0 && (" in LETTER
    assert "!found.instead && fromRecords(found) && shown.follow_ups && <More" in inquiry


def test_an_answer_that_proposed_a_change_is_counted_at_once() -> None:
    inquiry = (WEB / "Inquiry.tsx").read_text()
    assert "if (came !== undefined) void onFound();" in inquiry
    assert "onFound={look}" in LETTER
