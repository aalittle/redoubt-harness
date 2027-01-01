"""The public website in site/. See docs/website.md."""

import re
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
PAGE = (SITE / "index.html").read_text()
REPOSITORY = "https://github.com/aalittle/redoubt-harness"


class Page(HTMLParser):
    """The links on the page, what the browser loads by itself, and the ids."""

    def __init__(self) -> None:
        super().__init__()
        self.links: set[str] = set()
        self.loads: set[str] = set()
        self.ids: set[str] = set()
        self.feed(PAGE)
        self.loads |= set(re.findall(r"""url\(["']?([^"')]+)""", PAGE))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        named = {name: value or "" for name, value in attrs}
        pictures = [one.split()[0] for one in named.get("srcset", "").split(",") if one.strip()]
        self.loads |= set(pictures)
        if "id" in named:
            self.ids.add(named["id"])
        if tag == "a":
            self.links.add(named["href"])
        elif found := named.get("src") or named.get("href"):
            self.loads.add(found)


def test_the_site_loads_only_its_own_files() -> None:
    loads = {one for one in Page().loads if not one.startswith("data:")}
    assert {
        "three.min.js",
        "fonts/mona-sans.woff2",
        "img/fort.webp",
        "logo/redoubt-logo-small.svg",
        "logo/tab.svg",
        "logo/touch.png",
        "img/hub-home-phone.webp",
    } <= loads
    assert [one for one in loads if not (SITE / one).is_file()] == []


def test_the_script_asks_no_other_site_for_anything() -> None:
    script = PAGE[PAGE.index("<script>") :]
    assert not re.search(r"https?:|fetch\(|XMLHttpRequest|sendBeacon|import\(", script)


def test_links_lead_somewhere() -> None:
    page = Page()
    inside = {link[1:] for link in page.links if link.startswith("#")}
    assert "why" in inside
    assert inside - page.ids == set()
    files = [re.match(rf"{REPOSITORY}/(?:blob|tree)/main/([^#]+)", link) for link in page.links]
    paths = {found[1] for found in files if found}
    assert "SECURITY.md" in paths
    assert [path for path in paths if not (ROOT / path).exists()] == []
    others = {link for link in page.links if not link.startswith(("#", "https://"))}
    assert others == {"demo/"}  # made from this folder when the site is published
    assert (ROOT / "web" / "demo" / "index.html").is_file()
