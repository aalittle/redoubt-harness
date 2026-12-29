"""The table that sets each part of a total beside another one (web/src/Beside.tsx). This only sees
that the code is there."""

from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
PAGE = (WEB / "Beside.tsx").read_text()
STYLES = (WEB / "app" / "globals.css").read_text()


def test_it_is_still_a_table_on_a_phone() -> None:
    """Rows that are laid out another way are no table to a screen reader, unless it is said."""
    for role in ("table", "rowgroup", "row", "rowheader", "columnheader", "cell"):
        assert f'role="{role}"' in PAGE
    assert '<span className="named">{usual} </span>' in PAGE  # its heading isn't seen there
    assert ".beside .named { display: none; }" in STYLES


def test_what_is_not_shown_is_said_and_can_be_shown() -> None:
    assert '{all ? "Show fewer" : block.every}' in PAGE and "aria-expanded={all}" in PAGE
    assert "block.rows.length > fits" in PAGE
    assert "<Line row={block.whole} usual={before} most={most} whole />" in PAGE  # of all of them


def test_a_difference_has_no_color_of_its_own() -> None:
    rules = [line for line in STYLES.splitlines() if line.startswith((".lean", ".beside"))]
    assert any(".less" in rule for rule in rules)
    assert not any("--error" in rule or "--need" in rule or "--act" in rule for rule in rules)


def test_what_opens_stands_under_its_row_and_the_keyboard_goes_back() -> None:
    assert "{rows && (" in PAGE and '<tr role="row" className="under">' in PAGE
    unfold = (WEB / "SeeRows.tsx").read_text()
    close = unfold.split("const close = () => {")[1].split("};")[0]
    assert "setOpen(false);" in close and "button.current?.focus();" in close
    assert 'event.key !== "Escape"' in unfold and "event.stopPropagation();" in unfold


def test_it_unfolds_by_mouse_and_is_there_at_once_by_keyboard() -> None:
    rows = (WEB / "Figures.tsx").read_text().split("export function Rows(")[1]
    assert 'matches(":focus-visible")' in rows and '"card behind unfolds"' in rows
    moving = STYLES.split("@media (prefers-reduced-motion: no-preference) {")
    assert any(".unfolds { animation: unfold 0.2s" in part.split("\n}")[0] for part in moving[1:])


def test_the_rows_that_are_not_listed_are_counted_and_added_up() -> None:
    rows = (WEB / "Figures.tsx").read_text().split("export function Rows(")[1]
    assert '{sum("Together", total.value)}' in rows  # worked out by the server, from all of them
    assert "`${hidden} more`" in rows and "Open in {elsewhere.title}" in rows
