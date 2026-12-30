"""Rules about the page's styles that a build doesn't check."""

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web" / "src"


def rules() -> list[tuple[str, str]]:
    """Every selector with what it sets, those inside `@media` too."""
    text = re.sub(r"/\*.*?\*/", "", (WEB / "app" / "globals.css").read_text(), flags=re.DOTALL)
    found = re.findall(r"([^{}]+)\{([^{}]*)\}", text)
    return [(" ".join(which.split()), " ".join(what.split())) for which, what in found]


def test_every_class_that_the_page_gives_has_a_style() -> None:
    """The bar on "Why was it higher?" and the first list lost theirs in the new look, and nothing
    said so: a class with no rule looks right in the source."""
    styled = {name for which, _ in rules() for name in re.findall(r"\.([a-z][\w-]*)", which)}
    for path in sorted(WEB.glob("**/*.tsx")):
        for given in re.findall(r'className="([^"]*)"', path.read_text()):
            assert set(given.split()) <= styled, (path.name, given)
