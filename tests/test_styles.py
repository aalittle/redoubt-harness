"""Rules about the page's styles that a build doesn't check."""

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web" / "src"


def rules() -> list[tuple[str, str]]:
    """Every selector with what it sets, those inside `@media` too."""
    text = re.sub(r"/\*.*?\*/", "", (WEB / "app" / "globals.css").read_text(), flags=re.DOTALL)
    found = re.findall(r"([^{}]+)\{([^{}]*)\}", text)
    return [(" ".join(which.split()), " ".join(what.split())) for which, what in found]


def test_a_chart_s_amounts_and_the_end_of_a_question_do_not_share_a_style() -> None:
    """Both are called "ending". The chart's rule once caught the other too, and drew "Answered"
    outside the page."""
    ending = [which for which, _ in rules() if re.search(r"\.ending\b", which)]
    assert {which.split()[0] for which in ending} == {".drawing"}
    placed = [which for which, what in rules() if ".ending" in which and "position:" in what]
    assert placed == [".drawing .ending"]
    figures = (WEB / "Figures.tsx").read_text()
    assert '"ending low" : "ending"' in figures.split('className="drawing"')[1]


def test_every_class_that_the_page_gives_has_a_style() -> None:
    """The bar on "Why was it higher?" and the first list lost theirs in the new look, and nothing
    said so: a class with no rule looks right in the source."""
    styled = {name for which, _ in rules() for name in re.findall(r"\.([a-z][\w-]*)", which)}
    for path in sorted(WEB.glob("**/*.tsx")):
        for given in re.findall(r'className="([^"]*)"', path.read_text()):
            assert set(given.split()) <= styled, (path.name, given)
