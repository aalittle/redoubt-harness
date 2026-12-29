"""Faults that a closer try of To do in a browser found (#395): each press was followed into the
stored rows. What only a browser shows is held here by the code that prevents it."""

import json
import re
import subprocess
from pathlib import Path

import nodejs_wheel

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"
SOURCE = {path.name: path.read_text() for path in WEB.glob("*.ts*")}
CSS = (WEB / "app" / "globals.css").read_text()


def test_a_press_that_comes_too_soon_was_meant_for_the_question_before() -> None:
    """Seen with 60 to 450 ms between two presses. Each saved an answer nobody had given."""
    script = (
        f"import {{ isMeant }} from {json.dumps((WEB / 'meant.ts').as_uri())};"
        "console.log(JSON.stringify([0, 60, 450, 500, 900].map((ms) => isMeant(1000, 1000 + ms))));"
    )
    run = subprocess.run(
        [str(NODE), "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(run.stdout) == [False, False, False, True, True]


def test_every_answer_with_another_question_after_it_asks_whether_it_was_meant() -> None:
    page = SOURCE["Questions.tsx"]
    # The question is another one when its group is, or when what it suggests is.
    assert "useMeant(`${now?.group.name} ${now?.suggested}`)" in page
    assert "meant() && answer(now, suggested)" in page and "meant() && aside(now)" in page
    assert "onClick={() => answer(" not in page and "onClick={() => aside(" not in page
    assert "meant() && change(async () => {" in SOURCE["Review.tsx"]
    figures = SOURCE["Figures.tsx"]
    assert "meant() && void act(() => ask(item.form, item.values))" in figures
    assert "meant() && answer(one.values)" in figures


def test_a_key_that_is_held_down_is_one_press() -> None:
    parts = SOURCE["parts.tsx"]
    assert 'repeat && (key === "Enter" || key === " ")' in parts
    button = parts[parts.index("export function Button(") : parts.index("export function Field(")]
    assert "if (held(event)) event.preventDefault();" in button
    assert "if (held(event)) return event.preventDefault();" in parts[parts.index("const onKey") :]


def test_the_question_stays_when_the_records_cannot_be_read_again() -> None:
    review = SOURCE["Review.tsx"]
    assert re.search(r"pack\.queue && ever && \(\s+<Questions", review)
    assert "lost={!read}" in review and "setEver(false)" not in review
    page = SOURCE["Questions.tsx"]
    assert 'const wait = (doubt || lost) && "";' in page  # and nothing can be pressed


def test_look_again_says_what_to_do_now() -> None:
    """After a restart the page said only that it had tried. What it needed was the new link."""
    banner = SOURCE["Banner.tsx"]
    assert "error.trouble" in banner and "WORDS[now].todo" in banner
    assert 'reply.status, why === "unsure", why)' in SOURCE["api.ts"]


def test_try_again_answers_for_the_rows_that_are_there_now() -> None:
    page = SOURCE["Questions.tsx"]
    assert "onAgain={() => failed.again(now)}" in page
    assert "(now) => answer(now, choice)" in page and "}, aside);" in page


def test_a_refused_answer_is_said_when_its_question_is_gone() -> None:
    """Someone settled it in another window, so the list that is read again doesn't have it."""
    page = SOURCE["Questions.tsx"]
    assert "!all.some((one) => one.group.name === failed.group) && (" in page
    assert page.count("{gone}") == 2  # before the next question, and when there is none


def test_a_failure_says_once_that_nothing_was_changed() -> None:
    assert 'why.replace(/ ?Nothing was changed\\.$/, "")' in SOURCE["messages.tsx"]


def test_opened_rows_never_widen_the_page() -> None:
    assert re.search(r"\.behind \.scroll \{[^}]*contain: inline-size;", CSS)
    assert re.search(r"\.beside \{[^}]*grid-template-columns: minmax\(0, 1fr\);", CSS)


def test_the_keyboard_stays_in_the_rows_after_show_all() -> None:
    figures = SOURCE["Figures.tsx"]
    show = figures[figures.index("setAll(true);") :][:120]
    assert "list.current?.focus({ preventScroll: true });" in show


def test_a_saved_message_covers_neither_the_keyboard_nor_an_older_message() -> None:
    room = [int(px) for px in re.findall(r"\.saves > .*scroll-padding-bottom: .* (\d+)px", CSS)]
    assert room == sorted(room) and len(room) == 3  # more for each one that shows
    low = 'html:has(.saves > .note) [role="status"].note.low:not(.empty) { position: static; }'
    assert low in CSS
