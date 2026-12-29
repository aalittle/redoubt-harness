"""Faults that a try in a browser found (#395). Each was only to be seen there."""

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
CSS = (WEB / "app" / "globals.css").read_text()
QUESTIONS = (WEB / "Questions.tsx").read_text()


def test_a_save_without_a_reply_is_not_called_unchanged_and_cannot_be_pressed_again() -> None:
    assert "if (error instanceof Failed && error.unsure) return setDoubt(true);" in QUESTIONS
    assert "{!doubt && !lost && failed?.group === group.name && (" in QUESTIONS
    # Every control that saves something: Yes, the list, the one beside it, and the offer after it.
    assert QUESTIONS.count("off={wait}") == 2
    assert "off={wait === false ?" in QUESTIONS and "busy={busy || wait !== false ||" in QUESTIONS
    # It asks again once everything has been read again.
    letter = (WEB / "Letter.tsx").read_text()
    assert re.search(r"<Review\s+key=\{mended\}", letter)


def test_the_count_moves_while_answers_follow_each_other() -> None:
    needs = (WEB / "Needs.tsx").read_text()
    assert "if (mine <= seen.current) return;" in needs
    assert "seen.current = newest.current;" in needs  # what the last person asked for is dropped


def test_an_empty_message_has_no_color_of_its_own() -> None:
    filled = CSS.index('[role="status"].note:not(.bad), .note.done {')
    emptied = re.search(r'\[role="status"\]\.note\.empty \{[^}]*background: none;', CSS)
    assert emptied is not None and emptied.start() > filled  # as strong, so the later one counts


def test_undo_can_be_read_under_the_pointer() -> None:
    assert ".note.done button.link:hover:not([aria-disabled]) { background: none;" in CSS
