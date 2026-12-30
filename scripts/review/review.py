"""The two ends of the automated review of a pull request (docs/pull-request-reviews.md).

    review.py gather FOLDER          write down what the reviewer may read
    review.py post FINDINGS_FILE     check what it found, number it, and post it as one review

Claude runs between the two, in .github/workflows/adversarial-review.yml. It can only read files,
and holds no GitHub token. So whatever a change talks it into, all that leaves is what `post` lets
through: a fixed number of comments, as text, that approve nothing.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

MOST_FINDINGS = 8
BOT = "github-actions[bot]"  # whose name the workflow's own token posts under
MARK = re.compile(r"<!-- adversarial-review (?:R(\d+)|summary) -->")
MAINTAINERS = {"OWNER", "MEMBER", "COLLABORATOR"}
SEVERITIES = ("high", "medium", "low")

Json = dict[str, Any]


def gh(path: str, *options: str, body: Json | None = None) -> Any:
    sent = [] if body is None else ["--input", "-"]
    done = subprocess.run(
        ["gh", "api", path, *options, *sent],
        input=None if body is None else json.dumps(body),
        text=True,
        stdout=subprocess.PIPE,
        check=True,
    )
    return json.loads(done.stdout)


def all_pages(path: str) -> list[Json]:
    pages = gh(f"{path}?per_page=100", "--paginate", "--slurp")
    return [one for page in pages for one in page]


def git(*args: str) -> str:
    done = subprocess.run(["git", *args], capture_output=True, check=True)
    # Not text=True, which would make two lines of one with a carriage return in it.
    return done.stdout.decode(errors="replace")


def the_diff(base: str, head: str) -> str:
    """What the pull request changes, whatever has landed on its base since. The attributes are
    those of an empty tree: a `.gitattributes` in the change could call code binary and hide it."""
    nothing = git("hash-object", "-t", "tree", "/dev/null").strip()
    plain = ("--no-ext-diff", "--no-textconv", "--no-color", "--src-prefix=a/", "--dst-prefix=b/")
    return git(
        "--attr-source", nothing, "-c", "core.quotePath=false", "diff", *plain, f"{base}...{head}"
    )


# What the reviewer reads


def ours(one: Json) -> bool:
    """Posted by an earlier run. Anyone can write the mark, so the author counts too."""
    return (one.get("user") or {}).get("login") == BOT and bool(MARK.search(one["body"] or ""))


def by_maintainer(one: Json) -> bool:
    return one["author_association"] in MAINTAINERS and not ours(one)


def earlier_findings(comments: list[Json], reviews: list[Json], talk: list[Json]) -> str:
    """Findings that are already on the pull request, with what maintainers answered. On a public
    repository anyone can comment, so nobody else's words get in."""
    parts: list[str] = []
    for finding in comments:
        if finding.get("in_reply_to_id") or not ours(finding):
            continue
        answers = [
            f"Maintainer: {one['body']}"
            for one in comments
            if one.get("in_reply_to_id") == finding["id"] and by_maintainer(one)
        ]
        place = f"{finding['path']}:{finding.get('line') or finding.get('original_line')}"
        body = MARK.sub("", finding["body"]).strip()
        parts.append("\n\n".join([f"## {place}", body, *(answers or ["No answer yet."])]))
    # A finding about a file outside the diff has no thread. It is in the review's own text.
    parts += [f"## A review\n\n{MARK.sub('', one['body']).strip()}" for one in reviews if ours(one)]
    if parts:
        parts += [f"## Maintainer\n\n{one['body']}" for one in talk if by_maintainer(one)]
    return "\n\n".join(parts) or "None."


def on_base(base: str, name: str) -> str:
    """A file as it is on the branch the change goes into, so a change can't loosen its review."""
    try:
        return git("show", f"{base}:{name}")
    except subprocess.CalledProcessError:
        return f"There is no {name} yet."


def gather(folder: Path, event: Json) -> bool:
    """Write the reviewer's files. False when this pull request has had its one review."""
    pull = event["pull_request"]
    repo = f"repos/{event['repository']['full_name']}"
    path = f"{repo}/pulls/{pull['number']}"
    asked_again = event["action"] == "labeled"
    reviews = all_pages(f"{path}/reviews")
    if not asked_again and any(ours(one) for one in reviews):
        return False
    base, head = pull["base"]["sha"], pull["head"]["sha"]
    files = {
        "change.diff": the_diff(base, head),
        "about.md": f"# {pull['title']}\n\n{pull['body'] or 'No description.'}\n",
        "earlier.md": earlier_findings(
            all_pages(f"{path}/comments"),
            reviews,
            all_pages(f"{repo}/issues/{pull['number']}/comments"),
        ),
        "CLAUDE.md": on_base(base, "CLAUDE.md"),
        "REVIEW.md": on_base(base, "REVIEW.md"),
    }
    folder.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (folder / name).write_text(text)
    return True


# What gets posted


def commentable(diff: str) -> dict[str, tuple[str, list[int]]]:
    """For each changed file, the lines GitHub takes a comment on, and the side they are on: the new
    file's lines, or the old one's for a file that only lost lines."""
    lines: dict[str, dict[str, list[int]]] = {}
    old_name = name = ""
    old = new = old_left = new_left = 0
    for line in diff.split("\n"):  # splitlines() also cuts at form feeds
        if old_left > 0 or new_left > 0:  # inside a hunk, where "--- a/x" is a line of code
            sides = lines[name]
            if line.startswith("-"):
                sides["LEFT"].append(old)
            elif not line.startswith("\\"):
                sides["RIGHT"].append(new)
            if line[:1] in ("-", " ", ""):
                old, old_left = old + 1, old_left - 1
            if line[:1] in ("+", " ", ""):
                new, new_left = new + 1, new_left - 1
        elif line.startswith("--- "):
            old_name = line[4:].removeprefix("a/").rstrip("\t")
        elif line.startswith("+++ "):
            name = line[4:].removeprefix("b/").rstrip("\t")
            name = old_name if name == "/dev/null" else name
            lines[name] = {"LEFT": [], "RIGHT": []}
        elif found := re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line):
            old, new = int(found[1]), int(found[3])
            old_left, new_left = int(found[2] or 1), int(found[4] or 1)
    return {
        name: ("RIGHT", sides["RIGHT"]) if sides["RIGHT"] else ("LEFT", sides["LEFT"])
        for name, sides in lines.items()
        if sides["RIGHT"] or sides["LEFT"]
    }


def harmless(text: str) -> str:
    """The reviewer's words, unable to notify anyone, load an image, link, or hide something. A
    space of no width breaks each of these up, and shows the same. In code too: where code starts
    and ends is Markdown's to say, and a guess that differs from it is a way through."""
    text = re.sub(r"sk-ant-[\w-]+", "[removed]", text)
    text = re.sub(
        r"[@<!&]|(#|GH-)(?=\d)|\](?=[(\[:])|:(?=//)|www(?=\.)",
        lambda m: m[0] + "\u200b",
        text,
        flags=re.I,
    )
    return text.strip()


def review(found: Json, diff: str, number: int, first: int) -> Json:
    """The review to post, as GitHub's API takes it. `first` is the number of its first finding."""
    places = commentable(diff)
    comments: list[Json] = []
    elsewhere: list[str] = []
    worst_first = sorted(found["findings"], key=lambda one: SEVERITIES.index(one["severity"]))
    for n, one in enumerate(worst_first[:MOST_FINDINGS], start=first):
        path, line = one["path"].removeprefix("./"), one["line"]
        title = harmless(" ".join(one["title"].split()))
        text = [
            f"**R{n} · {one['severity']} · {title}**",
            f"**Trigger:** {harmless(one['trigger'])}",
            f"**Evidence:** {harmless(one['evidence'])}",
            f"**Smallest fix:** {harmless(one['fix'])}",
        ]
        if path not in places:
            place = harmless(path).replace("`", "")
            elsewhere.append("\n\n".join([*text, f"In `{place}`, line {line}."]))
            elsewhere.append(f"<!-- adversarial-review R{n} -->")
            continue
        side, lines = places[path]
        nearest = min(lines, key=lambda candidate: abs(candidate - line))
        if nearest != line:
            text.append(f"This is about line {line}, which is not in the diff.")
        text.append(f"<!-- adversarial-review R{n} -->")
        comments.append({"path": path, "line": nearest, "side": side, "body": "\n\n".join(text)})
    count = min(len(worst_first), MOST_FINDINGS)
    if count:
        names = f"R{first}" if count == 1 else f"R{first} to R{first + count - 1}"
        heading = f"**Adversarial review: {count} finding{'s' * (count > 1)}, {names}.**"
        ask = (
            "Reply `fix` or `ignore: reason` on each, then run "
            f"`/address-review {number}` in Claude Code."
        )
    else:
        heading = "**Adversarial review: nothing it could back with a concrete failure.**"
        ask = "That is not proof that there is no fault."
    note = "A Claude that did not write this change read it and ran nothing. It approves nothing."
    checked = f"What it tried: {harmless(found['checked'])}"
    body = [heading, checked, *elsewhere, ask, note, "<!-- adversarial-review summary -->"]
    return {"event": "COMMENT", "body": "\n\n".join(body), "comments": comments}


def next_number(posted: list[Json]) -> int:
    """Numbers go on from the last review, so that R2 is one finding for the whole pull request."""
    used = [int(n) for one in posted if ours(one) for n in MARK.findall(one["body"] or "") if n]
    return max(used, default=0) + 1


def post(findings: Path, event: Json) -> None:
    pull = event["pull_request"]
    path = f"repos/{event['repository']['full_name']}/pulls/{pull['number']}"
    posted = [*all_pages(f"{path}/reviews"), *all_pages(f"{path}/comments")]
    head = pull["head"]["sha"]
    diff = the_diff(pull["base"]["sha"], head)
    found = json.loads(findings.read_text())
    body = review(found, diff, pull["number"], next_number(posted))
    done = gh(f"{path}/reviews", body={**body, "commit_id": head})
    print(f"Posted {len(body['comments'])} comments: {done['html_url']}")


def main() -> int:
    match sys.argv[1:]:
        case ["gather", folder]:
            event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
            wanted = gather(Path(folder), event)
            with Path(os.environ["GITHUB_OUTPUT"]).open("a") as out:
                out.write(f"wanted={str(wanted).lower()}\n")
            if not wanted:
                print("This pull request had its review. Add the label re-review for another.")
        case ["post", findings]:
            post(Path(findings), json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text()))
        case _:
            print(__doc__, file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
