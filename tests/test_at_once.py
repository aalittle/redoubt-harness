"""What has a way back is saved on the press, in one way for the whole page."""

from pathlib import Path

from redoubt.surface import Draft

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
AT_ONCE = (WEB / "AtOnce.tsx").read_text()


def test_every_button_with_nothing_to_fill_in_goes_one_way() -> None:
    for name in ("Figures.tsx", "Ways.tsx", "Taught.tsx"):
        text = (WEB / name).read_text()
        assert "useAsk()" in text, name
        for own in ("item.form", "way.form", "one.form", "action?.form"):
            assert f"/api/forms/${{{own}}}" not in text, name
    assert "<AtOnce view={open}" in (WEB / "Letter.tsx").read_text()


def test_only_what_the_pack_gave_a_way_back_is_approved() -> None:
    waits, approves = AT_ONCE.index("if (!undo) {"), AT_ONCE.index("await approve(proposal);")
    assert waits < approves
    assert "onAsked(pressed(form, values), proposal);" in AT_ONCE[waits:approves]
    assert "return" in AT_ONCE[waits:approves]


def test_a_form_has_no_way_back_unless_it_says_so() -> None:
    assert Draft("weed", {}).undo == ""


def test_an_undo_is_the_only_way_back_unless_the_form_says_otherwise() -> None:
    assert not Draft("weed", {}, undo="unweed").mendable
    assert "stands: way ? !way.mendable : false" in AT_ONCE
