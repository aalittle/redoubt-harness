"""The rows that open under a number. This only sees that the code is there."""

from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
STYLES = (WEB / "app" / "globals.css").read_text()


def test_the_keyboard_goes_back_to_the_number_when_its_rows_close() -> None:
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
