"""A list to put in order (ADR 0160): what the server refuses to send, and where a row goes."""

import json
import re
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import nodejs_wheel
import pytest
from garden.screens import GardenScreen

from redoubt.surface import (
    Adding,
    FormField,
    Grid,
    GridColumn,
    GridGroup,
    GridRow,
    Opens,
    ScreenView,
    SurfaceError,
    Together,
    screen_json,
)

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"
GRIDS = (WEB / "Grids.tsx").read_text()
PARTS = ("Rows", "Cell")
SEVERAL = ("Rows", "Several")
FORMS = ("Adder", "Opened")
CARD = ("Card", "Opened")

# A waits for a group. B, C and D are in Now, and E is in Next.
ROWS = [
    {"id": id, "group": group, "name": f"Pot {id}", "cells": [{"name": "size", "value": "Big"}]}
    | {"more": [{"name": "more", "value": "By the door"}], "later": False}
    for id, group in (("A", ""), ("B", "Now"), ("C", "Now"), ("D", "Now"), ("E", "Next"))
]
GROUPS = [
    {"label": label, "waits": not label, "id": label} for label in ("", "Now", "Next", "Empty")
]


def ran(script: str) -> Any:
    names = "changed, stepped, stays, nextOf, has"
    source = f"import {{ {names} }} from {json.dumps((WEB / 'ordering.ts').as_uri())};"
    source += f"const rows = {json.dumps(ROWS)}, groups = {json.dumps(GROUPS)};"
    done = subprocess.run(
        [
            *(NODE, "--experimental-strip-types", "--input-type=module", "-e"),
            f"{source} console.log(JSON.stringify({script}));",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def after(*changes: Mapping[str, object]) -> str:
    rows = ran(f"changed(rows, {json.dumps(changes)})")
    return " ".join(f"{row['id']}{row['group'][:2]}" for row in rows)


def test_a_row_goes_before_another_or_to_the_end() -> None:
    assert after({"row": "D", "group": "Now", "before": "B"}) == "A DNo BNo CNo ENe"
    assert after({"row": "A", "group": "Next", "before": ""}) == "BNo CNo DNo ENe ANe"
    assert after({"row": "B", "gone": True}) == "A CNo DNo ENe"


def test_changes_that_wait_for_the_server_are_shown_together() -> None:
    first = {"row": "D", "group": "Now", "before": "B"}
    assert after(first, {"row": "A", "group": "Now", "before": "D"}) == "ANo DNo BNo CNo ENe"
    assert after({"row": "Z", "gone": True}, first) == "A DNo BNo CNo ENe"
    rows = ran('changed(rows, [{ row: "B", field: "more", value: "Inside" }])')
    assert rows[1]["more"] == [{"name": "more", "value": "Inside"}]
    assert rows[1]["cells"] == ROWS[1]["cells"]


@pytest.mark.parametrize(
    ("id", "by", "place"),
    [
        ("C", -1, ("Now", "B")),
        ("B", 1, ("Now", "D")),
        ("C", 1, ("Now", "")),
        ("D", 1, ("Next", "E")),  # over the edge, to the top of the next group
        ("E", -1, ("Now", "")),  # and back, to the end of the one before
        ("E", 1, ("Empty", "")),
        ("B", -1, None),  # never back among those that wait for a choice
        ("Z", 1, None),
    ],
)
def test_an_arrow_moves_a_row_one_step(id: str, by: int, place: tuple[str, str] | None) -> None:
    said = None if place is None else {"group": place[0], "before": place[1]}
    assert ran(f"stepped(rows, groups, {json.dumps(id)}, {by})") == said


def test_a_row_that_stands_where_it_stood_is_not_a_change() -> None:
    def stays(id: str, group: str, before: str) -> bool:
        return ran(
            f"stays(rows, {json.dumps(id)}, {json.dumps({'group': group, 'before': before})})"
        )

    assert stays("B", "Now", "C") and stays("D", "Now", "") and stays("C", "Now", "C")
    assert not stays("B", "Now", "D") and not stays("B", "Now", "") and not stays("B", "Next", "")


def test_the_next_row_to_choose_for_is_the_one_below_or_else_above() -> None:
    assert ran('["B", "D", "A"].map((id) => nextOf(rows, id))') == ["C", "C", None]


def test_a_row_is_found_by_any_of_its_words() -> None:
    assert ran('["door pot", "BIG", "", "window"].map((words) => has(rows[0], words))') == [
        *(True, True, True, False)
    ]


def grid(**parts: Any) -> dict[str, Any]:
    given: dict[str, Any] = {
        "label": "Pots",
        "questions": ("water",),
        "columns": [GridColumn("name", "Pot")],
        "rows": [GridRow("P1", "Basil", group="Now"), GridRow("P2", "Mint", group="Now")],
        "groups": [GridGroup("Now")],
    }
    view = ScreenView("Pots", "", [Grid(**given | parts)])
    [block] = screen_json(view, GardenScreen().questions())["blocks"]
    return block


def test_a_grid_reaches_the_page_whole() -> None:
    block = json.loads(json.dumps(grid()))
    assert block["type"] == "grid"
    assert [row["name"] for row in block["rows"]] == ["Basil", "Mint"]


def test_what_can_be_changed_for_several_rows_reaches_the_page() -> None:
    fields = [FormField("shelf", "Shelf", options=("Top", "Low"))]
    together = json.loads(json.dumps(grid(together=Together("shelves", fields))))["together"]
    assert (together["form"], together["fields"][0]["options"]) == ("shelves", ["Top", "Low"])
    with pytest.raises(ValueError, match="something to change"):
        Together("shelves", [])


def test_only_rows_that_are_shown_are_changed_together() -> None:
    rows, bar = (GRIDS[GRIDS.index(f"function {n}(") :].split("\n}\n")[0] for n in SEVERAL)
    assert "const ticked = shown.filter(({ id }) => ticks.has(id));" in rows
    assert "rows={ticked}" in rows and "rows.map(({ id }) => id)" in bar
    # In line with the other changes, and only the ticks of the rows that were sent go.
    assert "await inLine(() => ask(together.form, { rows: ids.join" in bar
    assert bar.index("await inLine(") < bar.index("onDone(ids);")
    assert "onDone={(ids) => tick(ids, false)}" in rows


def test_an_opened_row_offers_forms_and_ways() -> None:
    parts = Adding("Split it", "split", [FormField("shelf", "Shelf")], "Split", "")
    rows = [GridRow("P1", "Basil", forms=["split"], ways=[("Its shelf", Opens("shelves", "top"))])]
    block = json.loads(json.dumps(grid(rows=rows, groups=[], forms=[parts])))
    assert block["rows"][0]["forms"] == [block["forms"][0]["form"]] == ["split"]
    assert block["rows"][0]["ways"] == [["Its shelf", {"screen": "shelves", "pick": "top"}]]
    with pytest.raises(SurfaceError, match="doesn't have: P1"):
        grid(rows=rows, groups=[])


def test_a_form_in_a_row_says_which_row_and_is_saved_in_line() -> None:
    adder, opened = (GRIDS[GRIDS.index(f"function {n}(") :].split("\n}\n")[0] for n in FORMS)
    assert "...(row !== undefined && { row })" in adder
    assert "await inLine(() => ask(adding.form" in adder and "inLine={inLine}" in opened


def test_what_is_typed_in_a_row_s_form_outlives_the_row_being_drawn_anew() -> None:
    rows, adder, opened = (
        GRIDS[GRIDS.index(f"function {n}(") :].split("\n}\n")[0] for n in ("Rows", *FORMS)
    )
    # Pressing another tab takes the rows down, so what is typed is kept outside of them.
    grids = GRIDS[GRIDS.index("function Grids(") :].split("\n}\n")[0]
    assert "const [offers, setOffers] = useState" in grids and "offers, setOffers, onLost" in rows
    assert "useState" not in opened and "offer?.values ?? own" in adder
    # Its buttons wait while it is saved, and a refusal is said also where the form is gone.
    assert "busy={offers.now?.sending}" in opened and "&& !formOf(row.id)) (box.current" in rows
    # The keyboard is taken only from the form that was saved, and not from another row's.
    assert "formOf(row.id)?.contains(document.activeElement)" in rows


def test_a_row_with_only_forms_or_ways_can_be_opened() -> None:
    assert "row.ways.length > 0 || (owner && row.forms.length > 0)" in GRIDS
    assert "opens(row, owner) ? (" in GRIDS
    assert "open: open === row.id && opens(row, owner)," in GRIDS


def test_a_grid_with_few_columns_and_no_order_stays_a_table_longer() -> None:
    # Ticks and a last button take room too, so they count.
    assert "const small = (grid: Grid) => !grid.places && across(grid) <= FEW.columns;" in GRIDS
    assert "element.clientWidth < least" in GRIDS and "small(grid) ? FEW.px : NARROW" in GRIDS
    assert GRIDS.count("{leads(grid) && (") == 2 and GRIDS.count("{trails(grid) && ") == 2


def test_a_column_says_whether_its_cell_is_on_a_card() -> None:
    columns = [GridColumn("name", "Pot"), GridColumn("shelf", "Shelf", on_card=True)]
    assert [one["on_card"] for one in grid(columns=columns)["columns"]] == [False, True]
    card, opened = (GRIDS[GRIDS.index(f"function {n}(") :].split("\n}\n")[0] for n in CARD)
    # On the card or in the opened row, and never in both.
    assert "column.on_card || !opens(row, owner)" in card
    assert "filter((column) => !column.on_card)" in opened


def test_text_that_is_required_is_not_sent_empty_for_several_rows() -> None:
    bar = GRIDS[GRIDS.index("function Several(") :].split("\n}\n")[0]
    assert 'one.required && value.trim() === ""' in bar and "if (busy || none) return;" in bar


def test_an_edit_says_what_stood_there_when_the_person_began_to_type() -> None:
    assert "grid.edits, { row, field, value, was })" in GRIDS
    cell = GRIDS[GRIDS.index("function Cell(") :].split("\n}\n")[0]
    assert "text: to, was: now.was ?? cell.value" in cell
    assert "await onEdit(cell.name, value, was ?? cell.value);" in cell


@pytest.mark.parametrize(
    ("parts", "why"),
    [
        ({"rows": [GridRow("P1", "Basil"), GridRow("P1", "Mint")], "groups": []}, "same id"),
        ({"rows": [GridRow("P1", "Basil", group="Never")]}, "no group: P1"),
        ({"questions": ()}, "no question"),
        ({"questions": ("made_up",)}, "did not ask"),
    ],
)
def test_a_grid_that_would_lose_a_row_or_its_source_is_refused(
    parts: dict[str, Any], why: str
) -> None:
    with pytest.raises(SurfaceError, match=why):
        grid(**parts)


def test_the_page_knows_nothing_of_the_app_and_draws_data_as_text() -> None:
    assert "dangerouslySetInnerHTML" not in GRIDS
    assert not re.search(r"repair|priorit|house|season", GRIDS + (WEB / "ordering.ts").read_text())


def test_what_was_typed_outlives_its_field() -> None:
    """A row that goes to another group, or is closed, is drawn anew. The field kept what was typed
    and why it was refused, so both went with it, and the person thought that it was saved."""
    rows, cell = (GRIDS[GRIDS.index(f"function {name}(") :].split("\n}\n")[0] for name in PARTS)
    assert "const typed = useTyped();" in rows
    assert "typed.of(at)" in cell and "useState" not in cell
    assert "if (spot() !== before) setNote({" in rows  # and it says so where the person can see it
