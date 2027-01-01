"""The brand in the bar along the top, and the name of what is open beside it (ADR 0175)."""

import json
import re
import subprocess
from pathlib import Path

import nodejs_wheel
import pytest

SRC = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"
BAR = (SRC / "Apps.tsx").read_text()
STYLES = (SRC / "app" / "globals.css").read_text()


@pytest.mark.parametrize(
    ("called", "said"),
    [
        ("Redoubt Garden", "Garden"),
        ("The garden", "The garden"),  # an app needn't have the brand in its name
        ("Redoubtable", "Redoubtable"),
        ("Redoubt", "Redoubt"),
        ("Redoubt  ", "Redoubt  "),
    ],
)
def test_an_app_is_called_by_what_follows_the_brand(called: str, said: str) -> None:
    source = f"import {{ short }} from {json.dumps((SRC / 'brand.ts').as_uri())};"
    done = subprocess.run(
        [
            *(NODE, "--experimental-strip-types", "--input-type=module", "-e"),
            f"{source} console.log(JSON.stringify(short({json.dumps(called)})));",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(done.stdout) == said


def test_the_brand_leads_to_the_first_page_and_is_a_button_on_a_phone() -> None:
    assert '<a className="brand" href={now?.to ?? "/"}' in BAR
    assert '<Button className="brand" aria-expanded={open} aria-controls="apps"' in BAR
    narrow = STYLES.split("@media (max-width: 959px) {\n  .apps")[1].split("\n}")[0]
    assert ":has(> button.brand) > a.brand { display: none; }" in narrow
    assert ".apps > button.brand { display: none; }" in STYLES
    # The app stays as it is, so its page hears that the address is its first one's again.
    assert 'if (same) window.dispatchEvent(new HashChangeEvent("hashchange"));' in BAR


def test_the_bar_and_the_places_are_one_surface_and_no_name_moves() -> None:
    for name in (".apps", ".side"):
        rules: list[str] = re.findall(rf"\n *{re.escape(name)} {{([^}}]*)}}", STYLES)
        assert any("background: var(--side);" in rule for rule in rules), name
    # One width for every page, also where the side is wider.
    assert ".apps > a.brand { flex: none; width: 200px;" in STYLES
    # A copy in bold holds the room, and is not read aloud.
    assert 'content: attr(data-t) / "";' in STYLES and "data-t={name}" in BAR


def test_both_menus_of_a_phone_close_the_same_way() -> None:
    # The button that is open, because the one of the chat stands before Menu.
    menu = (SRC / "useMenu.ts").read_text()
    for name in ("Apps", "Nav"):
        assert "useMenu<" in (SRC / f"{name}.tsx").read_text(), name
    assert (
        'event.key !== "Escape"' in menu
        and "'button[aria-controls][aria-expanded=\"true\"]'" in menu
    )
    assert menu.count('"pointerdown", outside') == menu.count('"focusin", outside') == 2


def test_on_the_page_of_the_chat_a_phone_shows_what_has_the_keyboard_and_what_is_off() -> None:
    assert ".chats > .who :focus-visible { outline-color: var(--ink); }" in STYLES
    off = ".chats > button[data-off] { color: var(--side-quiet); text-decoration: none; }"
    plain = STYLES.index("  .chats > button { min-height: 44px;")
    assert STYLES.index(off) > plain  # the later of the two counts
