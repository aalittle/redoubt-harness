"""The field that finds rows and takes a change (#411), as the page draws it."""

from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
TYPED = (WEB / "Typed.tsx").read_text()
FIGURES = (WEB / "Figures.tsx").read_text()


def test_someone_who_can_only_look_finds_and_is_offered_no_change() -> None:
    assert 'typing && (owner || typing.viewer !== "") && (' in FIGURES
    take = TYPED[TYPED.index("const take =") : TYPED.index("const read =")]
    looks = "if (!owner && heard.search !== null) return onFound(heard.search);"
    assert take.index(looks) < take.index("onFound(heard.pick)")
    assert "const label = owner ? block.label : block.viewer;" in TYPED


def test_what_could_be_both_opens_nothing_without_a_press() -> None:
    assert "if (heard.declined || heard.pick === null) setStop({ heard, text: typed });" in TYPED
    assert "onClick={() => go(pick)}" in TYPED and "onClick={() => go(search)}" in TYPED
    assert "{heard.opens}" in TYPED and "Find these words" in TYPED


def test_a_search_can_be_cleared_back_to_where_the_person_was() -> None:
    assert "if (!check && !typing.text) unsought.current = pick;" in FIGURES
    assert "load(unsought.current ?? all)" in FIGURES
    clear = TYPED[TYPED.index("onClear(clear.pick);") - 60 :][:140]
    assert 'setText("");' in clear and "box.current?.focus();" in clear


def test_a_list_with_a_field_above_it_has_none_of_its_own() -> None:
    sheet = (WEB / "Sheet.tsx").read_text()
    assert sheet.index("{block.find && (") < sheet.index('name="Find in this list"')
