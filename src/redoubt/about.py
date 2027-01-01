"""What a question in the chat is about: a row of a page, or the page. The words come from the page
as the server draws it for this member, and never from the browser. The model gets them as data.

See docs/adr/0164-the-chat-can-be-asked-about-a-row.md.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

MOST = 60  # lines of a page. A small model loses the thread in more

Shown = Mapping[str, Any]  # a part of what `screen_json` gives


@dataclass(frozen=True)
class About:
    label: str  # for the person, beside their question
    what: str  # for the model, in words of code
    data: dict[str, Any]


def about_row(title: str, view: Shown, id: str) -> About | None:
    """The row of a grid with this id, or None if the page has none like it."""
    for block in view["blocks"]:
        if block["type"] != "grid":
            continue
        heads = {column["name"]: column["label"] for column in block["columns"]}
        for row in block["rows"]:
            if row["id"] != id:
                continue
            facts = {"name": row["name"], "page": title}
            if row["record"]:
                facts["record"] = row["record"]
            if row["note"]:
                facts["about"] = row["note"]
            if row["group"]:
                facts["group"] = row["group"]
            for cell in (*row["cells"], *row["more"]):
                if cell["value"]:
                    label = cell["label"] or heads.get(cell["name"]) or cell["name"]
                    facts[label] = _with(cell["value"], cell["note"])
            data: dict[str, Any] = {"row": facts}
            if row["said"]:
                data["more"] = [f"{head}: {line}" for head, line in row["said"]]
            return About(row["name"], "one row of a page", data)
    return None


def about_page(title: str, view: Shown) -> About:
    """What the page says, a line for each thing on it."""
    lines = [line for block in view["blocks"] for line in _lines(block) if line]
    data: dict[str, Any] = {"page": title, "headline": view["headline"], "lines": lines[:MOST]}
    if len(lines) > MOST:
        data["left_out"] = f"{len(lines) - MOST} more lines, which a query can find"
    return About(f"the page {title}", "the page that they look at", data)


def _with(value: str, note: str) -> str:
    return f"{value} ({note})" if note else value


def _said(paragraph: Shown) -> str:
    pieces = [one if isinstance(one, str) else one["text"] for one in paragraph["said"]]
    return " ".join(f"{paragraph['start']} {''.join(pieces)}".split())


def _step(block: Shown, step: Shown) -> str:
    """What a column shows. Each amount has its name where there is more than one."""
    if not block["columns"]:
        return f"{step['label']}, {step['value']}"
    named = ((block["columns"], step["value"]), (block["under"], step["under_value"]))
    each = (*named, (block["line"], step["line_value"]))
    return f"{step['label']}, " + "; ".join(f"{name}, {value}" for name, value in each if value)


def _lines(block: Shown) -> Iterator[str]:
    kind = block["type"]
    if kind == "figure":
        yield f"{block['label']}: {_with(block['value'], block['note'])}"
    elif kind == "paragraph":
        yield _said(block)
    elif kind == "listing":
        yield from (f"{block['label']}: {row['label']}, {row['value']}" for row in block["rows"])
    elif kind == "past":
        yield from (f"{block['label']}: {_step(block, one)}" for one in block["steps"])
    elif kind == "flow":
        yield f"{block['label']}: {block['whole']}, {block['value']}"
        for branch in block["branches"]:  # a line for each, or its parts push out what comes after
            parts = "; ".join(f"{part['label']}, {part['value']}" for part in branch["parts"])
            value = _with(branch["value"], parts)
            yield f"{block['label']}: {branch['label']}, {value}"
    elif kind == "bars":
        for bar in block["bars"]:
            parts = "; ".join(f"{part['label']}, {part['value']}" for part in bar["parts"])
            yield f"{block['label']}: {bar['label']}, {_with(bar['value'], parts)}"
    elif kind == "notices":
        yield from (f"{one['label']}: {one['detail']}" for one in block["items"])
    elif kind == "inquiry":
        yield _said(block["about"])
    elif kind == "suggestions":
        yield _said(block["state"])
        yield from (f"{one['label']}: {_said(one['about'])}" for one in block["items"])
    elif kind == "grid":
        later = sum(1 for row in block["rows"] if row["later"])
        if later:  # first, so that a long list can't push it out
            words = block["later"][0 if later == 1 else 1]
            yield f"{block['label']}: {later} {words.rstrip('.')}. They are not in these lines."
        yield from (
            f"{block['label']}, {row['group'] or 'one list'}: {row['name']}"
            + (f", {row['line']}" if row["line"] else "")
            for row in block["rows"]
            if not row["later"]
        )
