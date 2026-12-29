"""The pages under Settings (#428, ADR 0135). These read the page's source."""

from pathlib import Path

import pytest
from garden.screens import GardenScreen
from garden.surface import CropForm

from redoubt.surface import PackSurface

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
TAUGHT, MEMORY, FIGURES, SHEET, OPENED = (
    (WEB / f"{name}.tsx").read_text() for name in ("Taught", "Memory", "Figures", "Sheet", "Opened")
)
PEOPLE, PAGE, PROOF, LETTER = (
    (WEB / f"{name}.tsx").read_text() for name in ("People", "app/page", "Proof", "Letter")
)


def test_it_still_says_who_sees_a_note() -> None:
    assert "Notes, which only you can see" in TAUGHT


def test_only_what_the_pack_names_adds_a_rule_and_only_for_an_owner() -> None:
    assert "owner ? pack.forms.filter((form) => pack.teaches.includes(form.name)" in TAUGHT
    assert 'block.type === "adding" ? (\n          owner && <Adding' in FIGURES
    # What it adds is saved the one way that has an Undo, or waits in To do.
    assert "await ask(block.form, values, true)" in FIGURES
    assert "/api/forms/" not in TAUGHT


def test_a_long_list_of_rules_has_a_field_and_the_rest_waits() -> None:
    assert "const long = taught.length > FEW;" in TAUGHT and "found.slice(0, FEW)" in TAUGHT
    assert "Show the other {found.length - shown.length}" in TAUGHT


def test_a_way_to_another_screen_is_a_press_and_never_an_address_from_data() -> None:
    for source in (SHEET, OPENED):
        assert "onGo(block.goes.to)" in source and "href" not in source


def test_a_row_that_is_open_and_then_renamed_goes_back_to_the_list() -> None:
    assert "const fresh = !seen.current || beside.current;" in FIGURES


def test_a_pack_cannot_leave_a_screen_without_a_way_to_it() -> None:
    screen = GardenScreen()
    with pytest.raises(ValueError, match="no way to it"):
        PackSurface(setup=(screen,), within={screen.name: "gone"})
    with pytest.raises(ValueError, match="no way to it"):
        PackSurface(setup=(screen,), within={screen.name: screen.name})
    with pytest.raises(ValueError, match="no form of the pack"):
        PackSurface(forms=(CropForm(),), teaches=("gone",))


# --- what a person may do (#429, ADR 0136) ---


def test_only_an_owner_changes_what_someone_else_may_do() -> None:
    assert "owner && member.id !== me && (" in PEOPLE
    assert "owner && open === member.id && <May" in PEOPLE


def test_a_page_that_is_open_finds_out_that_its_person_may_do_other_things() -> None:
    """It asks again after every press and each minute, and the page then starts again."""
    assert "factsFrom(reply, member, role)" in PROOF
    assert 'role: member?.role ?? "",' in PAGE
    assert "`${member.id} ${member.role}`" in PAGE
    # And not because of the first file: nobody was here before the person that it made.
    assert "member && !(owner && member.id === founder)" in PAGE
    assert "changes={changes}" in LETTER.split("<Agent ")[1].split("/>")[0]
