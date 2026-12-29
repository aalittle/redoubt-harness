"""A list of rows on a phone: every cell is on the page, with its name, and it is still a table."""

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web" / "src"


def narrow() -> str:
    """The rules for a list on a phone."""
    styles = (WEB / "app" / "globals.css").read_text()
    blocks = re.findall(r"@media \(max-width: 700px\) \{[^\n]*\n(.*?)\n\}", styles, re.DOTALL)
    return next(block for block in blocks if ".stacks" in block)


def test_a_row_is_no_wider_than_the_phone() -> None:
    """The list is 720 px wide at least anywhere else, so the amount was off the side."""
    styles = (WEB / "app" / "globals.css").read_text()
    assert ".sheet-rows { min-width: 720px; }" in styles
    rules = narrow()
    assert "min-width: 0;" in rules.split(".stacks {")[1].split("}")[0]
    # The later of two equal rules wins, so these stand below the one for a wide page.
    assert styles.index(".sheet-rows { min-width") < styles.index(".stacks {")


def test_a_long_name_or_amount_can_break() -> None:
    """On a wide page the second column and the amounts don't, by rules with two classes' weight.
    This one has the same and stands lower, or they would push a row off the side again."""
    styles = (WEB / "app" / "globals.css").read_text()
    cell = narrow().split(".sheet-rows.stacks tbody td {")[1].split("}")[0]
    assert "white-space: normal;" in cell and "text-align: left;" in cell and "padding:" in cell
    for wide in (".sheet-rows td:nth-child(2) { white-space: nowrap; }", ".sheet-rows .number {"):
        assert styles.index(wide) < styles.index(".sheet-rows.stacks tbody td {")


def test_every_cell_but_the_name_says_what_it_is() -> None:
    sheet = (WEB / "Sheet.tsx").read_text()
    assert "data-label={column?.label}" in sheet
    assert "td:not(.box, .name)::before { content: attr(data-label);" in narrow()


def test_it_is_still_a_table_to_a_screen_reader() -> None:
    """A browser drops what a table's parts are once they are drawn as anything else."""
    sheet = (WEB / "Sheet.tsx").read_text()
    for part, role in (
        ("table", "table"),
        ("thead", "rowgroup"),
        ("tbody", "rowgroup"),
        ("tr", "row"),
        ("th", "columnheader"),
        ("td", "cell"),
    ):
        opened = re.findall(rf"<{part}\b(.*?)>", sheet, re.DOTALL)
        assert opened and all(f'role="{role}"' in one for one in opened), part


def test_a_heading_that_can_be_pressed_stays_in_reach() -> None:
    assert ".stacks thead th:not(:has(button, input))" in narrow()
