"""The ticked rows beside their list (#414), as the harness checks it and the page draws it."""

from pathlib import Path

import pytest

from redoubt.surface import Column, Entry, Gather, Sheet, SheetAction

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web" / "src"
GATHERED = (WEB / "Gathered.tsx").read_text()
SHEET = (WEB / "Sheet.tsx").read_text()
STYLES = (WEB / "app" / "globals.css").read_text()
SERVER = (ROOT / "src" / "redoubt" / "api" / "routes" / "pack.py").read_text()


def test_a_list_has_what_stands_beside_it_or_actions() -> None:
    rows = [Entry(["A"], "1")]
    Sheet("S", [Column("Kind")], rows, [], "q", gather=Gather("form", {}))
    with pytest.raises(ValueError, match="not both"):
        actions = [SheetAction("Do", "form", {})]
        Sheet("S", [Column("Kind")], rows, actions, "q", gather=Gather("form", {}))


def test_looking_can_write_nothing() -> None:
    body = SERVER.split('"/api/forms/{name}/together"')[1].split("@routes.")[0]
    look = body.index("form.together(")
    assert body.index('"set transaction read only"') < look
    assert body.index("owner_of(") < look and "create_proposal" not in body


def test_amounts_for_other_rows_are_never_saved_as_if_they_were_for_these() -> None:
    assert "const late = found?.of !== sent;" in GATHERED
    assert "const wait = locked || busy || (late && wrong === null);" in GATHERED
    assert "busy={wait}" in GATHERED and "busy={wait || wrong !== null}" in GATHERED
    assert GATHERED.count("if (mine === newest.current)") == 2  # an old answer changes nothing


def test_one_press_goes_the_one_way_that_saves_with_an_undo() -> None:
    assert GATHERED.count("await ask(form, more)") == 1
    assert GATHERED.count("/api/") == 1 and "/together`" in GATHERED
    after = GATHERED.split("await ask(form, more)")[1]
    assert after.index("onClear()") < after.index("return said")  # a refusal keeps the ticks


def test_what_is_open_and_what_is_ticked_share_one_place() -> None:
    assert "const one = beside !== null;" in SHEET
    assert "block.gather !== null && owner && !one && ticked.length > 0" in SHEET
    assert "block.gather && owner && one && ticked.length > 0" in SHEET
    assert ":is(.opened-one, .gathered) { position: sticky; top: 16px; grid-column: 2;" in STYLES
