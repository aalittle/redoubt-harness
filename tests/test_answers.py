"""What the fields of a form hold. Runs web/src/answers.ts as it is, as test_held.py does."""

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import nodejs_wheel

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"


def field(name: str, *options: str, default: str = "", **more: Any) -> dict[str, Any]:
    plain = {"details": [], "only_if": None, "required": True}
    return {**plain, "name": name, "options": options, "default": default, **more}


BED = field("bed", "North", "South", "A new one", details=["Dry", "Wet", ""])
NAME = field("name", only_if=["bed", "A new one"])
KIND = field("kind", "Choose one", "raised", "ground", only_if=["bed", "A new one"])
FIELDS = [BED, NAME, KIND]


def ran(what: str, *given: Any) -> Any:
    held = ", ".join(json.dumps(each) for each in given)
    code = f"import {{ {what} }} from '{WEB}/answers.ts';"
    code += f"console.log(JSON.stringify({what}({held})))"
    done = subprocess.run(
        [str(NODE), "--input-type=module", "-e", code], capture_output=True, text=True, check=True
    )
    return json.loads(done.stdout)


def test_a_choice_in_view_is_never_made_for_the_person() -> None:
    assert ran("filled", FIELDS, {}) == {"bed": "", "name": "", "kind": "Choose one"}
    assert ran("blank", FIELDS, {}) is True
    assert ran("blank", FIELDS, {"bed": "South"}) is False
    # One in a list shows its first option, so that is what it holds.
    assert ran("filled", [field("kind", "raised", "ground")], {}) == {"kind": "raised"}


def test_what_opens_under_a_choice_counts_only_while_it_is_open() -> None:
    new = {"bed": "A new one"}
    assert ran("blank", FIELDS, new) is True
    assert ran("blank", FIELDS, {**new, "name": "  "}) is True
    assert ran("blank", FIELDS, {**new, "name": "East"}) is False
    left = {"bed": "North", "name": "East", "kind": "raised"}
    assert ran("filled", FIELDS, left) == {"bed": "North", "name": "", "kind": "Choose one"}


def test_an_answer_stays_when_the_question_comes_back() -> None:
    answers = {"file": "x", "bed": "A new one", "name": "Ea"}
    assert ran("kept", FIELDS, answers) == {**answers, "kind": "Choose one"}
    # Its choices are others now, so what the server says holds.
    part = field("date", "1. Day: 3 May", "2. Note: BEANS", default="1. Day: 3 May")
    assert ran("kept", [part], {"date": "1. Day: 2 May"}) == {"date": "1. Day: 3 May"}


ADDING = (WEB / "adding.ts").read_text()
IMPORT = (WEB / "Import.tsx").read_text()


def test_a_file_on_its_way_in_outlives_its_screen() -> None:
    """The page holds it, so the other places can be opened meanwhile."""
    page = (WEB / "app" / "page.tsx").read_text()
    assert "const adding = useAdding(" in page and "adding={adding}" in page
    assert not re.search(r"use(?:State|Ref)<File", IMPORT)
    assert "adding.drop();" in page.split("const become =")[1].split("setToken(")[0]


def test_only_the_last_button_says_that_they_are_sure() -> None:
    assert ADDING.count('("/api/import", body') == 1
    assert "question?.saves ?? false)" in ADDING
    assert "adding.next()" in IMPORT and "sure" not in IMPORT
    # Losing the reply to a question leaves nothing unknown. Losing the last one does.
    assert '"/api/import", body, sure)' in ADDING


def test_every_question_can_be_left() -> None:
    asks = IMPORT.split("function Asks(")[1].split("\n}\n")[0]
    assert "Stop, and add nothing" in asks and ">\n            Back\n" in asks
    assert "Question ${question?.number ?? 1} of ${question?.of ?? importer.questions}" in IMPORT


def test_the_count_is_real_and_is_not_read_out_each_time() -> None:
    assert "`${counted(done)} so far.`" in IMPORT and '<span aria-hidden="true">' in IMPORT
    assert 'getQuietly("/api/import", signal)' in ADDING
