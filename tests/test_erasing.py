"""Erasing a note can't be taken back, so the page asks first. These read the page's source."""

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
MEMORY = WEB / "Memory.tsx"
MESSAGES = (WEB / "messages.tsx").read_text()
QUESTION = MESSAGES.split("export function Question(")[1].split("\n}\n")[0]


def test_the_first_press_only_asks() -> None:
    erase = MEMORY.read_text().split("function Erase(")[1]
    first, asked = erase.split("if (!asking) {")[1].split("<Question")
    assert "onClick={() => setAsking(true)}" in first and "onErase" not in first
    assert 'title="Erase this note for good?"' in asked and 'act="Erase this note"' in asked
    assert "onAct={onErase}" in asked and "onKeep={() => setAsking(false)}" in asked


def test_only_the_second_button_of_a_question_does_it() -> None:
    """The first stands about where the one was that asked, so a double click does nothing."""
    buttons = re.findall(r"<Button busy=\{busy\} onClick=\{(\w+)\}>\s+\{(\w+)\}", QUESTION)
    assert buttons == [("onKeep", "keep"), ("onAct", "act")]


def test_escape_still_works_after_a_click_beside_the_buttons() -> None:
    """The second click of a double click lands there. The keyboard stays in the question."""
    group = QUESTION.split('role="group"')[1].split("<p ")[0]
    assert "tabIndex={-1}" in group and 'event.key !== "Escape" || busy) return' in group
    assert "onKeep();" in group


def test_a_note_is_erased_in_one_place_only() -> None:
    source = MEMORY.read_text()
    assert source.count("/delete`") == 1
    assert re.search(r"onErase=\{\(\) =>\s+void change\(async \(\) => \{\s+await post", source)


def test_the_question_opens_closed() -> None:
    erase = MEMORY.read_text().split("function Erase(")[1]
    assert "const [asking, setAsking] = useState(false);" in erase
