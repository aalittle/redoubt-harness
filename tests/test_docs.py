"""The docs name files that exist. A path that was renamed or never built fails here, so the page a
reader opens first can't send them to nothing. Decision records are left out: each one says what was
true on its day."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = [
    *ROOT.glob("*.md"),
    *(ROOT / "docs").glob("*.md"),
    *(ROOT / "docs" / "design").glob("*.md"),
    *(ROOT / "examples").glob("*/*.md"),
]
FOLDERS = ("src/", "tests/", "web/", "scripts/", "docs/", "examples/", ".github/", ".claude/")
# Made by a command, and not in the repository.
BUILT = ("web/out", "web/node_modules", "src/redoubt/api/page")


def tree(text: str) -> list[str]:
    """The paths of the package layout, which is drawn with lines."""
    drawn = text.split("```")
    (block,) = (one for one in drawn if "├── src/redoubt/" in one)
    above: list[str] = []
    paths: list[str] = []
    for line in block.splitlines():
        found = re.match(r"((?:│   |    )*)(?:├── |└── )(.*)", line)
        if found is None:
            continue
        depth = len(found[1]) // 4
        names = [n for n in found[2].split("#")[0].split() if n != "..."]
        above[depth:] = [names[0]]
        paths += ["/".join([*above[:depth], name]).replace("//", "/") for name in names]
    return paths


def test_the_package_layout_is_the_one_there_is() -> None:
    paths = tree((ROOT / "docs" / "architecture.md").read_text())
    assert "src/redoubt/providers/base.py" in paths and len(paths) > 40
    assert [path for path in paths if not (ROOT / path).exists()] == []


@pytest.mark.parametrize("doc", DOCS, ids=lambda doc: str(doc.relative_to(ROOT)))
def test_every_file_a_doc_names_exists(doc: Path) -> None:
    text = re.sub(r"```.*?```", "", doc.read_text(), flags=re.DOTALL)
    links = [t.split("#")[0] for t in re.findall(r"\]\(([^)\s]+)\)", text) if "://" not in t]
    missing = [link for link in links if link and not (doc.parent / link).exists()]
    named = [
        n for n in re.findall(r"`([\w./-]+)`", text) if n.startswith(FOLDERS) and "NNNN" not in n
    ]
    missing += [n for n in named if not n.startswith(BUILT) and not (ROOT / n).exists()]
    assert missing == []


def test_every_decision_a_doc_names_is_here() -> None:
    here = {path.name[:4] for path in (ROOT / "docs" / "adr").glob("*.md")}
    named = {
        (doc.name, number)
        for doc in DOCS
        for number in re.findall(r"\bADR (\d{4})\b", doc.read_text())
        if number not in here
    }
    assert named == set()


def test_no_two_decisions_share_a_number() -> None:
    numbers = [path.name[:4] for path in (ROOT / "docs" / "adr").glob("*.md")]
    assert sorted({number for number in numbers if numbers.count(number) > 1}) == []


def test_every_decision_that_a_decision_names_is_here_or_listed_as_left_out() -> None:
    records = list((ROOT / "docs" / "adr").glob("*.md"))
    here = {path.name[:4] for path in records}
    named = set[str]()
    for path in records:
        for some in re.findall(r"\bADRs? (\d{4}(?:(?:, | and |, and )\d{4})*)", path.read_text()):
            named |= set(re.findall(r"\d{4}", some))
    listed = re.findall(r"^\| (\d{4}) \|", (ROOT / "docs" / "README.md").read_text(), re.MULTILINE)
    assert sorted(named - here) == sorted(listed)


@pytest.mark.parametrize(
    "record", sorted((ROOT / "docs" / "adr").glob("*.md")), ids=lambda path: path.name[:4]
)
def test_a_decision_says_whether_it_holds(record: Path) -> None:
    """ "Proposed" is only for what is not built. Sixty records once said it of code that ran."""
    found = re.search(r"^Status: (.*)$", record.read_text(), re.MULTILINE)
    assert found is not None
    known = r"accepted, |replaced by \[ADR \d{4}\]|proposed, .*\. Not built: "
    assert re.match(known, found[1]), found[1]
