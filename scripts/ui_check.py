#!/usr/bin/env python3
"""The part of .claude/rules/web-ui.md that a script can check in source. Standard library only.

    python3 scripts/ui_check.py web/src                         # report, exit 1 on any failure
    python3 scripts/ui_check.py web/src --pairs ink/paper       # also contrast of CSS variables
    python3 scripts/ui_check.py web/src --write-baseline FILE   # accept today's counts
    python3 scripts/ui_check.py web/src --baseline FILE         # fail only on what got worse

It reads files and changes nothing but the baseline file you name. It can't see a rendered page:
speed, layout, focus order and real contrast need a browser (the review step in the rules says how).
"""

import argparse
import json
import re
import sys
from pathlib import Path

# Limits for the counts. They are judgment, not a standard: set your own.
LIMITS = {
    "text sizes": 8,
    "text weights": 3,
    "corner sizes": 4,
    "border widths": 3,
    "spacing steps": 12,
    "raw colors outside variables": 0,
    "transition: all": 0,
    "motion longer than its limit": 0,
    "zoom blocked": 0,
    "browser dialogs (alert, confirm, prompt)": 0,
    "positive tabindex": 0,
    "click handler on a div or span with no role": 0,
    "control that disables itself while saving": 0,
    "views share one browser title": 0,
}
RULES = (26, 26, 26, 26, 26, 26, 28, 31, 22, 12, 16, 16, 17, 24)  # in the same order
RULE = dict(zip(LIMITS, RULES, strict=True))

LONGEST, MOMENT = 300, 800  # milliseconds, for any motion and for a `--moment-` variable

HEX = r"#[0-9a-fA-F]{3,8}\b"
DECLARATION = re.compile(r"([\w-]+)\s*:\s*([^;{}]+)(?=[;}])")
BUSY = r"busy|saving|loading|pending|submitting"


def px(values, floor=0.0):
    number = r"(?<![\w.#-])(\d+(?:\.\d+)?)px"
    return {float(n) for value in values for n in re.findall(number, value) if float(n) > floor}


def times(value):
    """How long each part of a transition or an animation takes. The second time is its delay. What
    never ends, such as the sign that something is under way, has no length."""
    while re.search(r"\([^()]*\)", value):
        value = re.sub(r"\([^()]*\)", "", value)
    for part in value.split(","):
        found = re.findall(r"(?<![\w.])(\d*\.?\d+)(m?s)\b", part)
        if found and "infinite" not in part:
            yield float(found[0][0]) * (1 if found[0][1] == "ms" else 1000)


def slow(found, code):
    """Motion that takes too long, in styles and in what scripts animate."""
    moving = ("transition", "animation", "transition-duration", "animation-duration")
    each = [(LONGEST, t) for name, value in found if name in moving for t in times(value)]
    each += [
        (MOMENT, t) for name, value in found if name.startswith("--moment-") for t in times(value)
    ]
    each += [(LONGEST, float(ms)) for ms in re.findall(r"\bduration:\s*(\d+)\b", code)]
    return sum(took > limit for limit, took in each)


def css_counts(css, code=""):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    found = [(name.lower(), value.strip()) for name, value in DECLARATION.findall(css)]

    def of(test):
        return [value for name, value in found if test(name)]

    sizes = {v for v in of(lambda n: n == "font-size") if v not in ("inherit", "0")}
    for value in of(lambda n: n == "font"):
        sizes |= set(re.findall(r"(clamp\([^)]*\)|[\d.]+(?:px|rem|em))(?=[\s/])", value)[:1])
    spacing = of(lambda n: n.endswith("gap") or n.startswith(("padding", "margin")))
    borders = of(lambda n: n.startswith(("border", "outline")) and "radius" not in n)
    raw = [h for n, v in found if not n.startswith("--") for h in re.findall(HEX, v)]
    return {
        "text sizes": len(sizes),
        "text weights": len({v for v in of(lambda n: n == "font-weight") if v != "inherit"}),
        "corner sizes": len(px(of(lambda n: "radius" in n))),
        "border widths": len(px(borders)),
        "spacing steps": len(px(spacing, floor=1)),
        "raw colors outside variables": len(raw),
        "transition: all": sum("all" in v.split() for v in of(lambda n: n == "transition")),
        "motion longer than its limit": slow(found, code),
    }


def opening_tag(text, start):
    """What stands in a tag up to its own `>`. One inside braces, as in `() =>`, doesn't end it."""
    deep = 0
    for at in range(start, len(text)):
        deep += (text[at] == "{") - (text[at] == "}")
        if text[at] == ">" and deep <= 0:
            return text[start:at]
    return ""


def markup_counts(files):
    counts = dict.fromkeys(list(LIMITS)[8:], 0)
    where = {name: [] for name in counts}
    tests = {
        "zoom blocked": r"user-scalable\s*[=:]\s*[\"']?(?:no|0|false)"
        r"|maximum-?[sS]cale\s*[=:]\s*[\"']?1\b",
        "browser dialogs (alert, confirm, prompt)": r"(?<![\w.])(?:window\.)?"
        r"(?:alert|confirm|prompt)\(\s*[\"'`]",
        "positive tabindex": r"tab[iI]ndex=\{?[\"']?[1-9]",
        "control that disables itself while saving": rf"(?<![\w-])disabled=\{{[^}}]*\b(?:{BUSY})\b",
    }
    titled = False
    for path, text in files:
        titled |= bool(re.search(r"document\.title\s*=|<title>|generateMetadata", text))
        hits = [(name, m.start()) for name, test in tests.items() for m in re.finditer(test, text)]
        for m in re.finditer(r"<(?:div|span)\b", text):
            inside = opening_tag(text, m.end())
            if "onClick" in inside and "role=" not in inside:
                hits.append(("click handler on a div or span with no role", m.start()))
        for name, at in hits:
            counts[name] += 1
            where[name].append(f"{path}:{text.count(chr(10), 0, at) + 1}")
    counts["views share one browser title"] = int(not titled)
    return counts, where


def luminance(color):
    digits = color.lstrip("#")
    digits = "".join(c * 2 for c in digits) if len(digits) in (3, 4) else digits
    parts = [int(digits[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    parts = [p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(one, other):
    high, low = sorted((luminance(one), luminance(other)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def pairs(css, wanted):
    """Each pair in each rule that sets both variables, so light and dark are checked apart."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    for body in re.findall(r"\{([^{}]*)\}", css):
        colors = dict(re.findall(rf"--([\w-]+)\s*:\s*({HEX})", body))
        for pair in wanted:
            names, _, least = pair.partition(":")
            text, back = names.split("/")
            if text in colors and back in colors:
                one, other = colors[text], colors[back]
                yield names, one, other, contrast(one, other), float(least or 4.5)


def main():
    plain = argparse.RawDescriptionHelpFormatter
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=plain)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--pairs", nargs="*", default=[], help="text/back, or text/back:3")
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--write-baseline", type=Path)
    given = parser.parse_args()

    skip = {"node_modules", ".next", "dist", "build", "out"}
    files = [
        path
        for path in sorted(given.folder.rglob("*"))
        if path.is_file() and not skip & set(path.relative_to(given.folder).parts)
    ]
    code = (".tsx", ".jsx", ".ts", ".js", ".html", ".vue", ".svelte")
    css = "\n".join(p.read_text("utf-8") for p in files if p.suffix in (".css", ".scss"))
    markup = [(p, p.read_text("utf-8")) for p in files if p.suffix in code]
    if not css and not markup:
        print(f"nothing to check in {given.folder}", file=sys.stderr)
        return 2
    marked, where = markup_counts(markup)
    counts = css_counts(css, "\n".join(text for _, text in markup)) | marked
    if given.write_baseline:
        given.write_baseline.write_text(json.dumps(counts, indent=2) + "\n")
    allowed = LIMITS | (json.loads(given.baseline.read_text()) if given.baseline else {})

    failed = 0
    for name, count in counts.items():
        limit = max(allowed[name], LIMITS[name])
        ok = count <= limit
        failed += not ok
        print(f"{'pass' if ok else 'FAIL'}  rule {RULE[name]}  {name}: {count} (limit {limit})")
        if not ok and where.get(name):
            more = f" and {count - 3} more" if count > 3 else ""
            print("               " + ", ".join(where[name][:3]) + more)
    for names, text, back, ratio, least in pairs(css, given.pairs):
        ok = ratio >= least
        failed += not ok
        print(
            f"{'pass' if ok else 'FAIL'}  rule 19  contrast {names} ({text} on {back}):"
            f" {ratio:.2f} (needs {least})"
        )
    print(f"\n{failed} failed. This covers only source files. Rendered checks are still to do.")
    return int(failed > 0)


if __name__ == "__main__":
    sys.exit(main())
