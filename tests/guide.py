"""Reads docs/build-an-app.md as a person would follow it: files to write, and commands to run."""

import re
import shlex
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

GUIDE = Path(__file__).resolve().parents[1] / "docs" / "build-an-app.md"
START = "uv run python scripts/sample_app.py --app ../loans "
BLOCK = re.compile(r"^```(\w+)\n(.*?)^```$", re.M | re.S)
CHANGE = re.compile(r"((?:from [^\n]*\n)+)\n\n(( *)def (\w+)\(.*)", re.S)


@dataclass(frozen=True)
class Write:
    path: str
    text: str


@dataclass(frozen=True)
class Run:
    args: list[str]
    says: str = ""  # what it has to say, if the page shows that


def steps(page: str | None = None) -> list[list[Write | Run]]:
    """What each step has to do. A block that isn't part of one is an error, not left out."""
    page = GUIDE.read_text() if page is None else page
    found = [step.split("\n## ")[0] for step in page.split("\n## Step ")[1:]]
    read = sum(len(BLOCK.findall(step)) for step in found)
    fences = len(re.findall(r"^[ \t>*+\-\d.]*(?:```|~~~)", page, re.M))
    assert fences == 2 * read, "a block of the page is not read: it has to be ```LANGUAGE in a step"
    return [list(_read(step)) for step in found]


def _read(step: str) -> Iterator[Write | Run]:
    blocks = list(BLOCK.finditer(step))
    end = 0
    for at, block in enumerate(blocks):
        language, text = block.groups()
        before, end = step[end : block.start()], block.end()
        if language == "bash":
            assert text.startswith(START), f"no test runs this command: {text}"
            following = blocks[at + 1] if at + 1 < len(blocks) else None
            says = following[2].strip() if following and following[1] == "text" else ""
            yield Run(shlex.split(text.removeprefix(START)), says)
        elif language == "text":
            assert at and blocks[at - 1][1] == "bash", "this shows the output of no command"
        else:
            named = re.findall(r"`(loans/[\w/.]+)`", before)
            assert named, f"the page does not say which file this is: {text[:80]}"
            yield Write(named[-1], text)


def write(folder: Path, change: Write) -> None:
    """Into `folder`, which stands for `loans`. Imports and one `def` change a file."""
    path = folder / change.path.removeprefix("loans/")
    text = change.text
    part = CHANGE.fullmatch(text)
    if part and path.exists():
        added, new, indent, name = part.groups()
        lines = path.read_text().splitlines(keepends=True)
        (start,) = [at for at, line in enumerate(lines) if line.startswith(f"{indent}def {name}(")]
        end = start + 1
        while end < len(lines) and (not lines[end].strip() or lines[end].startswith(indent + " ")):
            end += 1
        gap = "\n" if indent else "\n\n"
        first = next(at for at, line in enumerate(lines) if line.startswith("from "))
        lines[start:end] = [new, gap if end < len(lines) else ""]
        text = "".join([*lines[:first], added, *lines[first:]])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
