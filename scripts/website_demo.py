"""Build the website's demo: the app's own page, and what a real Redoubt said to it.

    uv run python web/build.py
    uv run python scripts/website_demo.py            # into site/demo/, for the website
    uv run python scripts/website_demo.py --at /     # the same for a server of its own, to look at
    uv run python scripts/website_demo.py answers    # asks the model again: web/demo/answers.json

It starts Redoubt with the made-up house, on a day that never changes, and writes down every reply
that the demo can need. So it needs Postgres, like the tests, and it can't get older than the app.
What the model said is the exception: `answers` records that, from the model that `redoubt model`
is set to. web/demo/demo.js gives the replies back in the visitor's browser. See docs/website.md.
"""

import argparse
import json
import re
import shutil
import sys
import tempfile
import threading
import time
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from itertools import combinations
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import NAMESPACE_URL, uuid4, uuid5

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [
    str(ROOT / folder) for folder in ("tests/browser", "tests/home_maintenance", "tests")
]

from databases import build_database, drop_database, new_name, template_database  # noqa: E402
from home_maintenance.deciding import TAKEN_BACK  # noqa: E402
from home_maintenance.demo import HOUSE, REPAIRS, load_house  # noqa: E402
from home_maintenance.pack import DB, build_pack  # noqa: E402
from served import running  # noqa: E402

from redoubt.approvals import create_proposal  # noqa: E402
from redoubt.db.bootstrap import APP_ROLE  # noqa: E402
from redoubt.db.settings import DbSettings, load_settings  # noqa: E402
from redoubt.members import find_member  # noqa: E402
from redoubt.providers.choice import Choice, choice_file, read_choice  # noqa: E402
from redoubt.trace import TraceWriter, trace_path  # noqa: E402

PAGE = ROOT / "src" / "redoubt" / "api" / "page"
SOURCE = ROOT / "web" / "demo"
ANSWERS = SOURCE / "answers.json"
SITE = ROOT / "site" / "demo"
AT = "/redoubt-harness/demo/"  # where the website has it
NAME = "home_maintenance"
AT_ONCE = 8  # requests
SMALL = 80  # letters. A part this short is not worth keeping once
# The browser refuses every request but those for the demo's own files.
POLICY = (
    "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline';"
    " font-src 'self'; img-src 'self' data:; connect-src 'none'; base-uri 'none';"
    " form-action 'none'"
)

CHAT = (
    "The kitchen tap drips. Add it to the repairs, about 150 dollars.",
    "What should we do first, and why?",
    "What have we spent on each thing in the house?",
    "What did we notice about the water heater?",
)
FIRST = "What should be fixed first in this house?"  # Find out, on the first page
LOOKS = (
    FIRST,
    "What is the most important thing to fix next?",
    "How do I get the house ready for winter?",
    "How expensive will the maintenance be next year?",
)
# The changes that a visitor can approve. The first two are the model's, and the rest are late jobs.
TAP, REMINDER = "tap", "reminder"

Json = dict[str, Any]


class Redoubt:
    """A browser's side of a running Redoubt, without the browser."""

    def __init__(self, link: str) -> None:
        base, door = link.split("/open", 1)
        self._http = httpx.Client(
            base_url=base, headers={"origin": base}, timeout=60, trust_env=False
        )
        self._http.get(f"/open{door}", follow_redirects=True)
        self._token = self.get("/api/session")["csrf"]
        if self.get("/api/session")["member"] is None:
            [member] = self.get("/api/session")["members"]
            self.post("/api/session", {"member": member["id"]})
            self._token = self.get("/api/session")["csrf"]

    def get(self, path: str) -> Json:
        return self._said(path, self._http.get(path))

    def post(self, path: str, body: Json | None = None) -> Json:
        sent = self._http.post(path, json=body or {}, headers={"x-csrf-token": self._token})
        return self._said(path, sent)

    def _said(self, path: str, reply: httpx.Response) -> Json:
        if reply.status_code != 200:
            raise SystemExit(f"error: {path}: {reply.status_code} {reply.text[:300]}")
        return reply.json()


# --- what the model says, once ---


def record_answers() -> None:
    """Ask each question in a new house and write down what came of it, steps and all."""
    chosen = read_choice()
    if chosen is None:
        raise SystemExit("error: choose a model first: uv run redoubt model use NAME")
    day = date.today()  # the model's queries ask Postgres what day it is
    found: Json = {"day": day.isoformat(), "chat": {}, "looks": {}, "changes": {}}
    with house(day) as (_, redoubt, _home):
        for question in CHAT:
            print(question, flush=True)
            redoubt.post("/api/chat/new")
            redoubt.post("/api/chat", {"text": question, "chat": None, "about": None, "others": []})
            turn = wait(lambda: redoubt.get("/api/chat")["turns"][-1])
            if turn["problem"]:
                raise SystemExit(f"error: no answer: {turn['problem']}")
            found["chat"][question] = {"turn": turn, **redoubt.get(f"/api/runs/{turn['run_id']}")}
            take_proposal(redoubt, found, TAP, question)
        for question in LOOKS:
            print(question, flush=True)
            body = {"question": question, "corrections": {}, "corrects": None}
            pick = redoubt.post("/api/ask", body)["inquiry"]["pick"]
            redoubt.post("/api/look", {"pick": pick})
            look = wait(lambda pick=pick: redoubt.get(f"/api/look?pick={quote(pick)}"))
            if look["found"] is None:
                raise SystemExit(f"error: no answer: {look['problem']}")
            run = redoubt.get(f"/api/runs/{look['found']['run_id']}")
            tried = look["found"]["tried"]  # the agent's own run, where it isn't the same one
            own = redoubt.get(f"/api/runs/{tried}") if tried else None
            look["found"]["note"] = ""  # the tokens that the recording used
            found["looks"][question] = {"pick": pick, "look": look, **run, "tried": own}
            take_proposal(redoubt, found, REMINDER, question)
    if set(found["changes"]) != {TAP, REMINDER}:
        raise SystemExit("error: the model did not propose both changes. Run it again")
    ANSWERS.write_text(json.dumps(found, indent=1, ensure_ascii=False) + "\n")


def wait(look: Any) -> Json:
    while (now := look())["working"]:
        time.sleep(0.5)
    return now


def take_proposal(redoubt: Redoubt, found: Json, name: str, question: str) -> None:
    """What was proposed is noted and rejected, so the next question finds the house as it was."""
    for one in redoubt.get("/api/proposals")["proposals"]:
        found["changes"][name] = {**one, "from": question}
        redoubt.post(f"/api/proposals/{one['id']}/reject")


# --- what the pages say, each time ---


@contextmanager
def house(day: date, model: Choice | None = None) -> Iterator[tuple[DbSettings, Redoubt, Path]]:
    """A Redoubt of its own with the made-up house, as it is on that day."""
    base = load_settings()
    settings = replace(base, database=new_name())
    with (
        template_database(base, [DB]) as template,
        tempfile.TemporaryDirectory() as made,
    ):
        try:
            build_database(settings, template, [DB])
            with settings.connect(APP_ROLE, autocommit=True) as conn:
                load_house(conn, day, [*HOUSE, *REPAIRS])
            home = Path(made)
            choice = home / ".redoubt" / "model.json"
            choice.parent.mkdir(mode=0o700)
            chosen = choice_file().read_text() if model is None else model.model_dump_json()
            choice.write_text(chosen)
            choice.chmod(0o600)
            with running(settings, home, NAME, "--day", day.isoformat()) as redoubt:
                yield settings, Redoubt(redoubt.link), home
        finally:
            drop_database(base, settings.database)


class Offers(BaseHTTPRequestHandler):
    """A program that offers the model and is never asked anything, so the pages say what they say
    where a model is on."""

    def do_GET(self) -> None:
        body = json.dumps({"data": [{"id": "gemma-4-e4b"}]}).encode()
        self.send_response(200 if self.path == "/v1/models" else 404)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        self.send_error(404)

    def log_message(self, format: str, *args: object) -> None:
        pass


@contextmanager
def offered() -> Iterator[Choice]:
    server = HTTPServer(("127.0.0.1", 0), Offers)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield Choice(model="gemma-4-e4b", port=server.server_port)
    finally:
        server.shutdown()
        server.server_close()


class Recorder:
    """Makes each change, in every combination, and asks for every page after each."""

    def __init__(
        self, answers: Json, settings: DbSettings, redoubt: Redoubt, home: Path, late: int
    ) -> None:
        self.answers, self.redoubt = answers, redoubt
        self._settings, self._traces = settings, home / ".redoubt" / "traces"
        self._kinds = {kind.name: kind for kind in build_pack().proposal_kinds}
        self.late = {
            f"job-{item['question'].removeprefix('times-')}": item
            for block in redoubt.get("/api/screens/to_do")["view"]["blocks"]
            if block["type"] == "notices"
            for item in block["items"]
        }
        self.late = dict([*self.late.items()][:late])
        self.names = [TAP, REMINDER, *self.late]
        self.changes: Json = {}

    def propose(self, name: str) -> Json:
        """The reply to asking for it. The model's own are put in as it wrote them."""
        if name in self.late:
            late = self.late[name]
            return self.redoubt.post(f"/api/forms/{late['form']}", {"values": late["values"]})
        wrote, trace = self.answers["changes"][name], uuid4()
        with (
            self._settings.connect(APP_ROLE, autocommit=True) as conn,
            TraceWriter(trace_path(self._traces, trace, date.today()), trace) as writer,
        ):
            made = create_proposal(
                conn,
                self._kinds,
                writer,
                kind=wrote["kind"],
                payload=wrote["payload"],
                reason=wrote["reason"],
                proposed_by=find_member(conn, None).id,
                source=wrote["source"],
            )
        return {"proposal": str(made)}

    def decide(self, asked: Json, how: str = "approve") -> Json:
        return self.redoubt.post(f"/api/proposals/{asked['proposal']}/{how}")

    def undo(self, asked: Json) -> Json:
        values = {"values": {"change": asked["proposal"]}}
        return self.redoubt.post(f"/api/forms/{TAKEN_BACK}", values)

    def record(self) -> Json:
        # A page says nothing of a change that waits, so only those that are saved count.
        always = {
            path: self.redoubt.get(path)
            for path in (
                *("/api/session", "/api/apps", "/api/pack", "/api/import", "/api/promises"),
                *("/api/models", "/api/model", "/api/memory", "/api/agent", "/api/chat"),
            )
        }
        always["/api/visit"] = self.redoubt.post("/api/visit")
        purpose = always["/api/pack"]["purpose"]
        asks = [one for part in purpose["answers"] for one in part["examples"]]
        asks += [one[words] for one in purpose["limits"] for words in ("question", "instead")]
        asks = [one for one in dict.fromkeys(asks) if self._can_ask(one)]
        offer(purpose, asks)
        # The chat is there beside each page. On a page of its own it would need an address.
        for app in always["/api/apps"]["apps"]:
            app["chat"] = False
        for name in self.names:
            self.changes[name] = self.follow(name)
        states: dict[str, Json] = {}
        self.runs: Json = {}
        for count in range(len(self.names) + 1):
            for saved in combinations(self.names, count):
                made = [self.propose(name) for name in saved]
                for one in made:
                    self.decide(one)
                states[" ".join(saved)] = self.pages(asks)
                for one in reversed(made):
                    self.decide(self.undo(one))
        return {"always": always | self.runs, "changes": self.changes, "states": states}

    def follow(self, name: str) -> Json:
        """One change, from asking for it to taking it back, and every reply on the way."""
        get, late = self.redoubt.get, self.late.get(name)
        asked = self.propose(name)
        [waiting] = get("/api/proposals")["proposals"]
        steps = {"waiting": get(f"/api/runs/{asked['proposal']}")}
        rejected = self.decide(asked, "reject")
        steps["rejected"] = self._as(asked, waiting, get(f"/api/runs/{asked['proposal']}"))
        again = self.propose(name)
        saved = self.decide(again)
        steps["saved"] = self._as(again, waiting, get(f"/api/runs/{again['proposal']}"))
        [decided] = [
            one
            for one in get("/api/promises")["changes"]["decided"]
            if one["id"] == again["proposal"]
        ]
        undo = self.undo(again)
        undone = self.decide(undo)
        steps["undone"] = self._as(again, waiting, get(f"/api/runs/{undo['proposal']}"))
        found: Json = {
            "form": None if late is None else late["form"],
            "values": None if late is None else late["values"],
            "asked": asked,
            "proposal": waiting,
            "rejected": rejected,
            "saved": self._as(again, waiting, saved),
            "decided": self._as(again, waiting, decided),
            "undo": self._as(again, waiting, undo),
            "undone": self._as(again, waiting, undone),
            "steps": steps,
        }
        if late is not None:  # the work list has a button for it too, which saves at once
            row = f"J{name.removeprefix('job-')}"
            form, values = self.ends, {"row": row}
            at_once = self.redoubt.post(f"/api/forms/{form}", {"values": values})
            saved = self.decide(at_once)
            self.decide(self.undo(at_once))
            found["at_once"] = {
                "form": form,
                "values": values,
                "asked": self._as(at_once, waiting, at_once),
                "saved": self._as(at_once, waiting, saved),
            }
        return found

    def _as(self, made: Json, waiting: Json, reply: Json) -> Json:
        """The same change was made more than once. It has one id in the demo."""
        return json.loads(json.dumps(reply).replace(made["proposal"], waiting["id"]))

    @property
    def ends(self) -> str:
        blocks = self.redoubt.get("/api/screens/work")["view"]["blocks"]
        return next(block["ends"] for block in blocks if block["type"] == "grid" and block["ends"])

    def _can_ask(self, question: str) -> bool:
        """Whether the demo has the answer: one from code, or one that the model gave."""
        body = {"question": question, "corrections": {}, "corrects": None}
        said = self.redoubt.post("/api/ask", body)
        picks = {one["pick"] for one in self.answers["looks"].values()}
        return said["inquiry"] is None or said["inquiry"]["pick"] in picks

    def pages(self, asks: Sequence[str]) -> Json:
        """Every page, the rows behind its figures, and each page that one of its buttons opens."""
        found: Json = {"/api/needs": self.redoubt.get("/api/needs")}
        next_up = [
            f"/api/screens/{screen}" for screen in ("house", "to_do", "work", "add", "costs")
        ]
        with ThreadPoolExecutor(AT_ONCE) as pool:
            while new := [one for one in dict.fromkeys(next_up) if one not in found]:
                next_up = []
                for address, reply in zip(new, pool.map(self.redoubt.get, new), strict=True):
                    self._keep(found, address, reply)
                    next_up += behind(address, reply)
            bodies = [{"question": one, "corrections": {}, "corrects": None} for one in asks]
            said = pool.map(lambda body: self.redoubt.post("/api/ask", body), bodies)
            for question, reply in zip(asks, said, strict=True):
                self._keep(found, f"ask {question}", reply)
        return found

    def _keep(self, found: Json, address: str, reply: Json) -> None:
        """A reply with an id for its run that is the same in every state, and its steps once."""
        if run := reply.get("run_id") or reply.get("told"):
            same = str(uuid5(NAMESPACE_URL, address))
            if f"/api/runs/{same}" not in self.runs:
                steps = self.redoubt.get(f"/api/runs/{run}")
                self.runs[f"/api/runs/{same}"] = json.loads(json.dumps(steps).replace(run, same))
            reply = json.loads(json.dumps(reply).replace(run, same))
        found[address] = reply


def behind(address: str, shown: Json) -> Iterator[str]:
    """The addresses that a page can ask for next."""
    if "view" not in shown:
        return
    path, _, pick = address.partition("?")
    for question in {one["id"] for one in shown["questions"]} | {*named(shown, "question")}:
        yield f"{path}/{quote(question, safe='')}" + (f"?{pick}" if pick else "")
    for block in shown["view"]["blocks"]:
        if block["type"] == "filters":
            for option in block["words"][0]["options"]:
                yield f"{path}?pick={quote(option['pick'], safe='')}"
    for to in opened(shown):
        yield f"/api/screens/{to['screen']}?pick={quote(to['pick'], safe='')}"


def offer(purpose: Json, asks: Sequence[str]) -> None:
    """The page offers only what the demo can answer."""
    for part in purpose["answers"]:
        part["examples"] = [one for one in part["examples"] if one in asks]
    purpose["answers"] = [part for part in purpose["answers"] if part["examples"]]
    purpose["limits"] = [one for one in purpose["limits"] if one["instead"] in asks]


def named(value: Any, name: str) -> Iterator[str]:
    """Every text under that name, however deep."""
    if isinstance(value, dict):
        for key, inner in value.items():
            if key == name and isinstance(inner, str) and inner:
                yield inner
            yield from named(inner, name)
    elif isinstance(value, list):
        for inner in value:
            yield from named(inner, name)


def opened(value: Any) -> Iterator[Json]:
    """Every other page that a part of this one leads to, with its lists set."""
    if isinstance(value, dict):
        if isinstance(to := value.get("opens"), dict) and to.get("pick"):
            yield to
        value = list(value.values())
    if isinstance(value, list):
        for inner in value:
            yield from opened(inner)


# --- the files ---


def steady(recorded: Json, day: date, port: int) -> Json:
    """Without what differs each time: when and where it was recorded."""
    text = json.dumps(recorded, ensure_ascii=False)
    later = (day + timedelta(days=1)).isoformat()
    text = re.sub(r'"20\d\d-\d\d-\d\dT[\d:.]+(\+00:00|Z)"', f'"{day}T12:00:00+00:00"', text)
    text = re.sub(r'("expires_at": ")[^"]+', rf"\g<1>{later}T12:00:00+00:00", text)
    text = text.replace(str(ROOT), "~/redoubt-harness")  # in the commands that Settings shows
    return json.loads(text.replace(f"port {port}", "port 1234"))


def packed(recorded: Json) -> Json:
    """Each part that is there more than once is kept once. demo.js puts them back."""
    parts: dict[str, int] = {}
    table: list[Any] = []

    def pack(value: Any) -> Any:
        if isinstance(value, dict):
            value = {key: pack(inner) for key, inner in value.items()}
        elif isinstance(value, list):
            value = [pack(inner) for inner in value]
        else:
            return value
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        if len(text) < SMALL:
            return value
        if text not in parts:
            parts[text] = len(table)
            table.append(value)
        return {"$": parts[text]}

    return {"top": pack(recorded), "parts": table}


def build(at: str, out: Path, late: int = 3) -> None:
    """`late`: how many of the late jobs can be said to be done. Each one doubles the work."""
    if not (PAGE / "index.html").is_file():
        raise SystemExit("error: build the page first: uv run python web/build.py")
    answers = json.loads(ANSWERS.read_text())
    day = date.fromisoformat(answers["day"])
    with offered() as model, house(day, model) as (settings, redoubt, home):
        recorded = steady(
            Recorder(answers, settings, redoubt, home, late).record(), day, model.port
        )
    shutil.rmtree(out, ignore_errors=True)
    (out / "app").mkdir(parents=True)
    shutil.copy(SOURCE / "index.html", out)
    for name in ("demo.js", "demo.css"):
        shutil.copy(SOURCE / name, out / "app")
    told = json.dumps(packed(recorded | {"answers": answers}), ensure_ascii=False)
    (out / "app" / "recorded.js").write_text(f"window.recorded = {told};\n")
    shutil.copytree(PAGE / "_next", out / "app" / "_next")
    shutil.copy(PAGE / "font-licenses.txt", out / "app")
    # The page is made to be at the start of an address, and here it is further down.
    for file in (out / "app").rglob("*.js"):
        text = file.read_text()
        if '"/_next/' in text:
            file.write_text(text.replace('"/_next/', f'"{at}app/_next/'))
    page = (PAGE / "index.html").read_text().replace("/_next/", f"{at}app/_next/")
    start = f'<head><meta http-equiv="content-security-policy" content="{POLICY}"/>'
    start += '<link rel="stylesheet" href="demo.css"/>'
    start += '<script src="recorded.js"></script><script src="demo.js"></script>'
    (out / "app" / "index.html").write_text(page.replace("<head>", start, 1))


def main(args: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(description="Build the demo on the website.")
    parser.add_argument("what", nargs="?", choices=["build", "answers"], default="build")
    parser.add_argument("--at", default=AT, help=f"the address it will have (default {AT})")
    parser.add_argument("--out", type=Path, default=SITE, help="the folder (default site/demo)")
    chosen = parser.parse_args(args)
    if chosen.what == "answers":
        record_answers()
    else:
        build(chosen.at, chosen.out)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
