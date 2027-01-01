"""The last app's page stays until the next one can be seen (ADR 0176). These read the source."""

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "web" / "src"
KEEP = (SRC / "useKeep.ts").read_text()
APPS = (SRC / "Apps.tsx").read_text()
PAGE = (SRC / "app" / "page.tsx").read_text()
STYLES = (SRC / "app" / "globals.css").read_text()


def test_the_picture_is_taken_before_the_last_page_goes() -> None:
    follow = APPS.split("const follow = ")[1].split("}, [keep]);")[0]
    assert follow.index("keep(pointer);") < follow.index("setApp(")
    # And the page still waits for what the last app has to save, and only then is the next one's.
    assert (
        APPS.index("void quiet().then") < APPS.index("enter(next &&") < APPS.index("setApp(next);")
    )


def test_it_is_only_a_picture() -> None:
    assert '<div ref={stage} className="last" aria-hidden="true" inert />' in PAGE
    # Last, or what looks for a part of the page would find the one in the picture.
    assert PAGE.index("<InApp key={app}") < PAGE.index("<div ref={stage}")
    assert "cloneNode(true)" in KEEP and "box.replaceChildren();" in KEEP


def test_it_keeps_every_color_that_a_theme_changes() -> None:
    [look] = re.findall(r"const LOOK = \[(.*?)\n\]\.map", KEEP, re.DOTALL)
    first = STYLES.split(":root {")[1].split("}")[0]
    colors = set(re.findall(r"--([\w-]+): #", first))
    sizes = {"beside", "under", "chat", "top"}
    assert set(re.findall(r'"([\w-]+)"', look)) == colors | sizes


def test_it_never_stays_for_good() -> None:
    assert re.search(r"const LONGEST = 1500;", KEEP)
    assert "window.setTimeout(show, box.firstChild ? LONGEST : 0)" in KEEP


def test_the_fade_is_short_and_not_for_a_keyboard_or_less_motion() -> None:
    assert 'onOpen(id, "", event.detail > 0);' in APPS  # a key press has no count of clicks
    assert "(prefers-reduced-motion: reduce)" in KEEP
    assert ".last.fades { animation: leave 0.12s forwards;" in STYLES
    assert "if (event && event.target !== box) return;" in KEEP  # not one that ends inside it


def test_nothing_of_the_chats_own_page_lies_over_the_list_of_apps() -> None:
    """A part of a flex box has its z-index without a position too, and the panel has 30."""
    assert ".whole > .talk { position: static; z-index: auto;" in STYLES


def test_a_press_on_the_picture_reaches_nothing() -> None:
    """The picture is inert, so a press goes through it, to a page that nobody can see yet."""
    assert (
        "body:has(> .last:not(:empty, .fades)) > .desk { pointer-events: none; }" in STYLES
    )  # and not while it fades: the page can be seen then


def test_the_next_page_does_not_start_at_nothing() -> None:
    show = KEEP.split("const show = ")[1].split("else clear();")[0]
    assert show.index("one.finish();") < show.index("shown.current();")


def test_the_picture_does_not_change_the_size_of_the_page() -> None:
    """A copy is in the same document, so a rule on `:root` has to ask for the page's own parts."""
    asked = re.findall(r":root:has\((.*?)\) \{", STYLES)
    about_page = [one for one in asked if ".alone" in one or ".talk" in one]
    assert len(about_page) == 3 and all(one.startswith("body > ") for one in about_page)


def test_a_picture_that_was_scrolled_is_not_drawn_over_the_bar() -> None:
    assert 'window.scrollY > 0 ? "last moved" : "last"' in KEEP
    assert ".last.moved { clip-path: inset(var(--bar) 0 0); }" in STYLES
