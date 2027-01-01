"""Choosing a model that another program on this computer runs, and using it for real work.

`Program` is a real server on this computer, in the form that LM Studio, llama.cpp and Ollama share.
"""

import json
import os
import shlex
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import nodejs_wheel
import pytest
from garden.pack import build_pack
from test_promises_page import judge
from web_world import Browser, World, promises

from redoubt.api import command
from redoubt.api.app import create_app
from redoubt.cli import main
from redoubt.db.bootstrap import APP_ROLE
from redoubt.db.settings import DbSettings, SettingsError
from redoubt.messages import AssistantMessage, TextContent, UserMessage
from redoubt.providers import built_in, choice
from redoubt.providers.base import ChatRequest, ChatResponse, Usage
from redoubt.providers.built_in import BUILT_IN, COMMAND_R7B, GEMMA_4_E4B, command_to_get
from redoubt.providers.choice import Choice, Ours, local_model, read_choice, save_choice
from redoubt.providers.local_server import LocalServerProvider
from redoubt.providers.mlx_local import MlxProvider
from redoubt.providers.one_thread import OTHER, ModelNotChanged, Models
from redoubt.trace import Blocked, ModelCall, RouteEvent, read_trace

ROUTE = Path(__file__).resolve().parents[1] / "web" / "src" / "route.ts"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"


class Program:
    """A model server. `asked` is every question that reached its model."""

    def __init__(self) -> None:
        self.models = ["mini", "olla:latest", "big:cloud"]
        self.away: set[str] = set()  # names that it passes on to another computer
        self.says = "1: Beans\n2: Beans"
        self.looks: str | None = None  # SQL that it runs before it answers
        self.asked: list[dict[str, Any]] = []
        program = self

        class Handler(BaseHTTPRequestHandler):
            def _reply(self, body: object, status: int = 200) -> None:
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self) -> None:
                self._reply({"data": [{"id": name} for name in program.models]})

            def do_POST(self) -> None:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path == "/api/show":
                    away = {"remote_host": "https://ollama.com"}
                    self._reply(away if body["model"] in program.away else {})
                    return
                program.asked.append(body)
                message: dict[str, Any] = {"role": "assistant", "content": program.says}
                if program.looks is not None and body["messages"][-1]["role"] != "tool":
                    arguments = json.dumps({"sql": program.looks})
                    call = {"function": {"name": "ask_garden", "arguments": arguments}}
                    message = {"role": "assistant", "content": None, "tool_calls": [call]}
                self._reply(
                    {
                        "model": body["model"],
                        "choices": [{"message": message, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 5, "completion_tokens": 2},
                    }
                )

            def log_message(self, format: str, *args: Any) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port: int = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def program() -> Iterator[Program]:
    program = Program()
    yield program
    program.stop()


@pytest.fixture(autouse=True)
def traces(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(tmp_path / "traces"))
    return tmp_path / "traces"


def use(name: str, program: Program) -> int:
    return main(["model", "use", name, "--port", str(program.port)])


def test_a_model_is_chosen_seen_and_given_back(
    both_here: None, program: Program, traces: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["model"]) == 0
    assert "Command R7B" in capsys.readouterr().out
    assert main(["model", "list", "--port", str(program.port)]) == 0
    assert capsys.readouterr().out.split() == ["mini", "olla:latest"]  # not the cloud one

    assert use("mini", program) == 0
    assert "can't see whether the program keeps a log or passes it on" in capsys.readouterr().out
    model = local_model()
    assert isinstance(model, LocalServerProvider) and model.name == "server:mini"
    assert choice.choice_file().stat().st_mode & 0o777 == 0o600
    assert main(["model", "status"]) == 0
    assert f"mini, run by another program on port {program.port}" in capsys.readouterr().out
    assert use("olla", program) == 0  # Ollama's short form of a name
    assert read_choice() == Choice(model="olla:latest", port=program.port)

    assert main(["model", "reset"]) == 0
    assert isinstance(local_model(), MlxProvider)
    assert main(["model", "reset"]) == 0  # nothing to give back is no error
    said = "".join(path.read_text() for path in traces.glob("*/*.jsonl"))
    assert "the model is mini, from the program on port" in said
    assert "the model is Command R7B" in said


def test_a_model_that_cannot_be_used_is_not_chosen(
    program: Program, capsys: pytest.CaptureFixture[str]
) -> None:
    assert use("other", program) == 1
    assert "has no model named other. It has: mini, olla:latest" in capsys.readouterr().err
    program.away.add("mini")
    assert use("mini", program) == 1
    assert "runs on another computer" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        use("big:cloud", program)
    program.stop()
    assert use("mini", program) == 1
    assert "no model server answers on port" in capsys.readouterr().err
    assert read_choice() is None and program.asked == []


def test_a_choice_that_cannot_be_traced_is_not_made(
    program: Program, traces: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    traces.write_text("a file where the folder should be")
    assert use("mini", program) == 1
    assert read_choice() is None


@pytest.mark.parametrize(
    "written",
    [
        "{",
        "{}",
        '{"model": "mini", "host": "192.0.2.1"}',
        '{"model": "mini", "port": "80@192.0.2.1"}',
        '{"model": "mini", "port": 0}',
        '{"model": "big:cloud"}',
        '{"model": "a b"}',
        '{"built_in": "another"}',
        '{"built_in": "gemma-4-e4b", "port": 1234}',
        '{"built_in": "gemma-4-e4b", "model": "mini"}',
    ],
)
def test_no_file_can_point_at_another_computer_or_be_passed_over(
    both_here: None, written: str, capsys: pytest.CaptureFixture[str]
) -> None:
    choice.choice_file().write_text(written)
    choice.choice_file().chmod(0o600)
    with pytest.raises(SettingsError, match="redoubt model use"):
        local_model()
    assert main(["model"]) == 1 and "error: cannot use" in capsys.readouterr().err
    assert main(["evals"]) == 1 and "error: cannot use" in capsys.readouterr().err
    assert main(["model", "reset"]) == 0  # the way out works


def test_a_file_that_others_can_change_is_not_used() -> None:
    save_choice(Choice(model="mini"))
    choice.choice_file().chmod(0o622)
    with pytest.raises(SettingsError, match="other accounts can change"):
        local_model()


def test_a_file_of_another_account_is_not_used(monkeypatch: pytest.MonkeyPatch) -> None:
    save_choice(Choice(model="mini"))
    monkeypatch.setattr(os, "getuid", lambda: 12345)
    with pytest.raises(SettingsError, match="other accounts can change"):
        local_model()


def test_a_program_that_is_not_running_is_said_without_asking_it(program: Program) -> None:
    model = LocalServerProvider("mini", program.port)
    assert model.missing() is None and model.loaded()
    with socket.create_server(("127.0.0.1", 0)) as busy:  # it listens, and answers nothing
        assert LocalServerProvider("mini", busy.getsockname()[1]).missing() is None
    program.stop()
    assert model.missing() == f"the program that runs mini does not answer on port {program.port}"


# --- the made-up garden app on such a model ---


@pytest.fixture
def world(
    built_settings: DbSettings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[World]:
    monkeypatch.setenv("REDOUBT_DATABASE", built_settings.database)
    monkeypatch.setenv("HOME", str(tmp_path))
    with built_settings.connect(APP_ROLE, autocommit=True) as conn:
        yield World(built_settings, conn, tmp_path, build_pack)


def on_the_chosen_model(world: World) -> Browser:
    """The page, as `redoubt web` puts it together."""
    services = replace(
        world.services,
        local=Models(read_choice()),
        pack=lambda: build_pack(world.settings),
    )
    return Browser(create_app(services))


def import_and_approve(browser: Browser) -> None:
    from test_web_server import IMPORT

    assert browser.add(IMPORT).status_code == 200
    browser.reload()
    added = browser.post("/api/forms/crop", {"values": {"names": "Beans"}}).json()["proposal"]
    assert browser.post(f"/api/proposals/{added}/approve").status_code == 200


def test_an_app_runs_on_a_model_that_another_program_serves(
    world: World, program: Program, traces: Path
) -> None:
    assert use("mini", program) == 0
    page = on_the_chosen_model(world)
    import_and_approve(page)
    assert page.http.get("/api/pack").json()["no_model"] is None
    found = page.post("/api/queue/guess", {"asked": []}).json()
    assert (found["suggested"], found["failed"]) == (2, None)
    (asked,) = program.asked
    assert asked["model"] == "mini"

    runs = [read_trace(path) for path in traces.glob("*/*.jsonl")]
    named = {
        event.provider
        for events in runs
        for event in events
        if isinstance(event, RouteEvent | ModelCall)
    }
    assert named == {"server:mini"}
    allowed = {
        limit["what"]: limit["allowed"] for limit in page.http.get("/api/agent").json()["limits"]
    }
    assert allowed["Use a model on this computer"].startswith("Yes: mini, run by another program")
    # Redoubt can't vouch for that program, so the page doesn't.
    facts = promises(page)
    assert facts["runs"]["by_route"] == {"server": 1}
    cloud = judge({**facts, "member": "me"})["cloud"]
    assert cloud["state"] == "unknown" and "1 question was meant for it" in cloud["why"][0]


def test_the_ask_command_uses_it_and_a_model_passed_on_gets_nothing(
    world: World, program: Program, traces: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import_and_approve(Browser(world.app))
    assert use("mini", program) == 0
    program.says = "Forty two."
    program.looks = "select sum(amount) from ask.harvests"
    asking = ["ask", "How much did I pick in total?", "--model-sql"]
    assert main(asking) == 0
    assert "Forty two." in capsys.readouterr().out and len(program.asked) == 2
    program.away.add("mini")  # since it was chosen, the name came to mean a cloud model
    assert main(asking) == 0
    said = capsys.readouterr()
    assert "runs on another computer" in said.err and "from fixed rules" in said.out
    runs = [read_trace(path) for path in traces.glob("*/*.jsonl")]
    blocked = [event for events in runs for event in events if isinstance(event, Blocked)]
    assert [event.what for event in blocked] == ["cloud"]
    # The first question went to the program, and the refused one did not.
    counted = promises(Browser(world.app))["runs"]["by_route"]
    assert counted == {"server": 1, "local": 1, "rules": 1}
    assert len(program.asked) == 2


def test_the_web_command_uses_the_chosen_model(
    world: World, program: Program, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import_and_approve(Browser(world.app))
    assert use("mini", program) == 0
    seen: dict[str, Any] = {}
    folder = tmp_path / "page"
    folder.mkdir()
    (folder / "index.html").write_text("<p>hi</p>")
    monkeypatch.setattr(command, "STATIC", folder)
    monkeypatch.setattr(command, "_serve", lambda app, _: seen.update(app=app) or True)
    assert main(["web"]) == 0
    page = Browser(seen["app"])
    page.become(str(world.owner()))
    limits = {one["what"]: one["allowed"] for one in page.http.get("/api/agent").json()["limits"]}
    assert limits["Use a model on this computer"].startswith("Yes: mini")
    assert page.post("/api/queue/guess", {"asked": []}).json()["suggested"] == 2
    assert [asked["model"] for asked in program.asked] == ["mini"]


def test_the_page_says_what_to_do_when_the_program_stops(world: World, program: Program) -> None:
    assert use("mini", program) == 0
    page = on_the_chosen_model(world)
    import_and_approve(page)
    program.stop()
    pack = page.http.get("/api/pack").json()
    assert pack["no_model"].startswith("the program that runs mini does not answer")
    assert "redoubt model reset" in pack["model_fix"]


@pytest.mark.parametrize(
    ("route", "provider", "says"),
    [
        ("local", "server:me/mini:8b", "me/mini:8b, which another program on this computer runs"),
        ("local", "mlx:command-r7b-4bit", "The model on this computer: command-r7b-4bit"),
        ("api", "server:mini", "A cloud model"),
        ("rules", "rules", "Code only, no model"),
    ],
)
def test_the_trace_names_the_model_that_answered(route: str, provider: str, says: str) -> None:
    chosen = {"type": "route", "route": route, "provider": provider}
    called = [] if route == "rules" else [{"type": "model_call", "provider": provider}]
    assert handled_by(chosen, *called) == says


@pytest.mark.parametrize(
    ("reason", "says"),
    [
        ("there is no model to ask", "Code only, no model: there is no model to ask"),
        # An id is for `redoubt trace`. The page opens the other run with a press.
        (
            "the agent did not finish: its reply was empty"
            " (its run is 1a2b3c4d-0000-4000-8000-9fe914d51337)",
            "Code only, no model: the agent did not finish: its reply was empty",
        ),
        (
            "the program on port 1234 does not offer a model named mini:8b-q4_K_M",
            "Code only, no model: the program on port 1234 does not offer a model named"
            " mini:8b-q4_K_M",
        ),
        ("degraded:local_budget_exhausted", "Code only, no model: the token budget is used up"),
        ("degraded:local_failed", "Code only, no model: the model could not run"),
        ("", "Code only, no model"),
    ],
)
def test_the_trace_says_why_no_model_answered(reason: str, says: str) -> None:
    code = {"type": "route", "route": "rules", "provider": "rules", "reason": reason}
    assert handled_by(code) == says


def test_the_trace_names_no_model_that_did_not_answer() -> None:
    chosen = {"type": "route", "route": "local", "provider": "server:mini"}
    then = {"type": "route", "route": "rules", "provider": "rules"}
    assert handled_by(chosen, then) == "Nothing: the model gave no answer"


def handled_by(*steps: dict[str, str]) -> str:
    """The page's own words for what answered a run with these steps."""
    run = (
        "const { answeredBy } = await import(process.argv[1]);"
        "console.log(answeredBy(JSON.parse(process.argv[2])));"
    )
    events = [{**step, "seq": n} for n, step in enumerate([*steps, {"type": "run_end"}])]
    node = [str(NODE), "--input-type=module", "-e", run, ROUTE.as_uri(), json.dumps(events)]
    done = subprocess.run(node, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


# --- the models that Redoubt runs itself, and changing the model on the page ---


@pytest.fixture
def both_here(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    for model in BUILT_IN.values():
        model.path.mkdir(parents=True)
        (model.path / "config.json").write_text("{}")


def test_a_model_of_our_own_is_chosen_by_name(
    both_here: None, traces: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["model", "list"]) == 0
    listed = capsys.readouterr().out
    assert "gemma-4-e4b" in listed and "command-r7b" in listed
    assert main(["model", "use", "gemma-4-e4b"]) == 0
    assert "Commercial use is allowed" in capsys.readouterr().out
    assert read_choice() == Ours(built_in="gemma-4-e4b")
    assert local_model().name == GEMMA_4_E4B.provider
    assert main(["model", "use", "command-r7b"]) == 0
    assert "Not for commercial use" in capsys.readouterr().out
    assert local_model().name == COMMAND_R7B.provider
    said = "".join(path.read_text() for path in traces.glob("*/*.jsonl"))
    assert "the model is Gemma 4 E4B" in said


def test_a_model_that_is_not_downloaded_is_not_chosen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    assert main(["model", "use", "gemma-4-e4b"]) == 1
    assert "scripts/prepare.sh gemma-4-e4b" in capsys.readouterr().err
    assert read_choice() is None and local_model().name == COMMAND_R7B.provider


def test_nobody_is_told_to_download_a_model_that_nobody_chose(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, traces: Path
) -> None:
    """Command R7B is only what answers without a choice, and it is not for commercial use. The
    script asks which one, and shows both licences."""
    monkeypatch.setenv("HOME", str(tmp_path))
    assert local_model().missing() is not None
    assert "“scripts/prepare.sh”" in local_model().fix and "r7b" not in local_model().fix
    assert "restart" in local_model().fix  # a server reads the choice once, when it starts
    choice.make_choice(Ours(built_in="command-r7b"), traces, "chosen")
    assert "“scripts/prepare.sh command-r7b”" in local_model().fix


def test_reset_never_picks_a_model_that_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    assert main(["model", "reset"]) == 1
    assert "scripts/prepare.sh gemma-4-e4b" in capsys.readouterr().err
    GEMMA_4_E4B.path.mkdir(parents=True)
    (GEMMA_4_E4B.path / "config.json").write_text("{}")
    assert main(["model", "reset"]) == 0
    assert read_choice() == Ours(built_in="gemma-4-e4b")


def test_with_a_port_the_same_name_is_another_programs_model(
    both_here: None, program: Program
) -> None:
    program.models.append("gemma-4-e4b")
    assert use("gemma-4-e4b", program) == 0
    assert read_choice() == Choice(model="gemma-4-e4b", port=program.port)


def test_the_page_changes_the_model_and_takes_it_back(
    world: World, both_here: None, traces: Path
) -> None:
    page = on_the_chosen_model(world)
    page.become(str(import_owner(page)))
    shown = page.http.get("/api/models").json()
    assert shown["chosen"] == "command-r7b"
    assert {one["id"]: one["ready"] for one in shown["models"]} == dict.fromkeys(BUILT_IN, True)

    there = {"was": "command-r7b", "to": "gemma-4-e4b"}
    assert page.post("/api/models", there).json() == {"label": "Gemma 4 E4B"}
    assert read_choice() == Ours(built_in="gemma-4-e4b")  # for the next start too
    assert page.http.get("/api/models").json()["chosen"] == "gemma-4-e4b"
    limits = {one["what"]: one["allowed"] for one in page.http.get("/api/agent").json()["limits"]}
    assert limits["Use a model on this computer"].startswith("Yes: Gemma 4 E4B")  # no restart
    assert page.post("/api/models", there).status_code == 409  # pressed on an old page

    back = {"was": "gemma-4-e4b", "to": "command-r7b"}
    assert page.post("/api/models", back).status_code == 200
    assert read_choice() == Ours(built_in="command-r7b")
    said = "".join(path.read_text() for path in world.traces.glob("*/*.jsonl"))
    assert f"{world.owner()} changed the model to Gemma 4 E4B, on the page" in said


def import_owner(page: Browser) -> str:
    import_and_approve(page)
    return page.reload()["member"]["id"]


def test_only_an_owner_changes_it_and_everyone_sees_it(world: World, both_here: None) -> None:
    page = on_the_chosen_model(world)
    import_and_approve(page)
    page.become(world.add_viewer())
    assert page.http.get("/api/models").json()["chosen"] == "command-r7b"
    refused = page.post("/api/models", {"was": "command-r7b", "to": "gemma-4-e4b"})
    assert refused.status_code == 403 and read_choice() is None


@pytest.mark.parametrize("to", ["gemma-4-e4b", "command-r7b", OTHER, "mini", "", "../x"])
def test_the_page_can_only_pick_what_is_there(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, to: str
) -> None:
    page = on_the_chosen_model(world)
    import_and_approve(page)
    monkeypatch.setenv("HOME", str(tmp_path / "empty"))  # nothing is downloaded there
    refused = page.post("/api/models", {"was": "command-r7b", "to": to})
    assert refused.status_code == 409 and read_choice() is None
    assert page.http.get("/api/models").json()["chosen"] == "command-r7b"


def test_the_page_goes_back_to_another_programs_model_and_to_no_new_one(
    world: World, program: Program, both_here: None
) -> None:
    assert use("mini", program) == 0
    page = on_the_chosen_model(world)
    import_and_approve(page)
    shown = page.http.get("/api/models").json()
    assert shown["chosen"] == OTHER and shown["models"][-1]["label"] == "mini"
    assert shown["problem"] == ""
    assert page.post("/api/models", {"was": OTHER, "to": "gemma-4-e4b"}).status_code == 200
    back = {"was": "gemma-4-e4b", "to": OTHER}
    program.away.add("mini")  # meanwhile the name came to mean a cloud model
    assert page.post("/api/models", back).status_code == 409
    assert read_choice() == Ours(built_in="gemma-4-e4b")
    program.away.clear()
    assert page.post("/api/models", back).status_code == 200
    assert read_choice() == Choice(model="mini", port=program.port)
    assert page.post("/api/queue/guess", {"asked": []}).json()["suggested"] == 2
    assert [asked["model"] for asked in program.asked] == ["mini"]


def test_a_change_that_cannot_be_traced_or_saved_is_not_made(
    both_here: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    models = Models(None)
    blocked = tmp_path / "file"
    blocked.write_text("a file where the folder should be")
    with pytest.raises(OSError):
        models.change("command-r7b", "gemma-4-e4b", blocked, "me")

    def full(_: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(choice, "save_choice", full)
    with pytest.raises(OSError):
        models.change("command-r7b", "gemma-4-e4b", tmp_path / "traces", "me")
    assert models.chosen == "command-r7b" and models.now().name == COMMAND_R7B.provider
    assert read_choice() is None
    (trace,) = (tmp_path / "traces").glob("*/*.jsonl")
    assert "could not be saved, so the model was not changed" in trace.read_text()


class Weights:
    """A model that says what it does, and can be made to wait in the middle of an answer."""

    route = "local"
    about = fix = ""

    def __init__(self, name: str, did: list[str]) -> None:
        self.name, self.did, self.held = name, did, False
        self.asked, self.go_on = threading.Event(), threading.Event()
        self.go_on.set()

    def chat(self, request: ChatRequest) -> ChatResponse:
        self.held = True
        self.asked.set()
        assert self.go_on.wait(30)
        self.did.append(f"{self.name} answers")
        message = AssistantMessage(content=[TextContent(text=self.name)])
        used = Usage(tokens_in=1, tokens_out=1)
        return ChatResponse(message=message, usage=used, latency_ms=1)

    def missing(self) -> str | None:
        return None

    def loaded(self) -> bool:
        return self.held

    def close(self) -> None:
        self.held = False
        self.did.append(f"{self.name} closes")


def test_one_model_is_in_memory_and_a_run_ends_with_the_one_it_began_with(
    both_here: None, traces: Path
) -> None:
    did: list[str] = []
    made = {one.id: Weights(one.id, did) for one in BUILT_IN.values()}

    def build(picked: Ours | Choice | None) -> Any:
        assert not isinstance(picked, Choice)
        return made["command-r7b" if picked is None else picked.built_in]

    models = Models(None, build)
    ask = ChatRequest(messages=[UserMessage(content="hi")], tools=[])
    running, old = models.now(), made["command-r7b"]
    old.go_on.clear()
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(running.chat, ask)
        assert old.asked.wait(30)
        # It answers at once, though the old model is in the middle of a sentence.
        assert models.change("command-r7b", "gemma-4-e4b", traces, "me") == "Gemma 4 E4B"
        assert did == []
        old.go_on.set()
        assert first.result(30).message.content == [TextContent(text="command-r7b")]
    deadline = time.monotonic() + 30
    while len(did) < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert did == ["command-r7b answers", "command-r7b closes"]  # before anyone asks the new one
    models.now().chat(ask)
    assert did[2:] == ["gemma-4-e4b answers"]
    assert running.name == "command-r7b"
    running.chat(ask)  # the next step of the run that began before the change
    models.now().chat(ask)
    assert did[3:] == [
        *("gemma-4-e4b closes", "command-r7b answers"),
        *("command-r7b closes", "gemma-4-e4b answers"),
    ]
    assert [one.held for one in made.values()].count(True) == 1
    with pytest.raises(ModelNotChanged, match="already"):
        models.change("gemma-4-e4b", "gemma-4-e4b", traces, "me")


def test_the_page_never_says_that_a_model_answers_when_it_cannot(
    world: World, program: Program, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert use("mini", program) == 0
    page = on_the_chosen_model(world)
    import_and_approve(page)
    program.stop()
    problem = page.http.get("/api/models").json()["problem"]
    assert "the program that runs mini does not answer" in problem.lower()
    monkeypatch.setenv("HOME", str(tmp_path / "empty"))
    save_choice(None)
    nothing = on_the_chosen_model(world)
    nothing.become(str(world.owner()))
    shown = nothing.http.get("/api/models").json()
    assert "has not been downloaded" in shown["problem"]
    gemma = shown["models"][0]
    assert gemma["ready"] is False and gemma["get"] == command_to_get(GEMMA_4_E4B)


def test_of_two_changes_at_once_one_is_refused(both_here: None, traces: Path) -> None:
    """Both pages showed the same model, so the second one no longer says what is so."""
    together = threading.Barrier(2)

    def build(picked: Ours | Choice | None) -> Any:
        if picked is not None:
            time.sleep(0.2)  # long enough for the other one to get in, if nothing held it back
        return Weights("any", [])

    models = Models(None, build)

    def change() -> str:
        together.wait(30)
        try:
            return models.change("command-r7b", "gemma-4-e4b", traces, "me")
        except ModelNotChanged:
            return "refused"

    with ThreadPoolExecutor(max_workers=2) as pool:
        got = [one.result(30) for one in [pool.submit(change), pool.submit(change)]]
    assert sorted(got) == ["Gemma 4 E4B", "refused"]


def test_the_command_that_gets_a_model_works_from_any_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "my apps; rm"
    monkeypatch.setattr(built_in, "__file__", str(home / "src/redoubt/providers/built_in.py"))
    assert command_to_get(GEMMA_4_E4B) == ""  # a copy without the script has no command to give
    (home / "scripts").mkdir(parents=True)
    (home / "scripts" / "prepare.sh").write_text("")
    folder, script = command_to_get(GEMMA_4_E4B).split(" && ")
    assert shlex.split(folder) == ["cd", str(home.resolve())]
    assert script == "scripts/prepare.sh gemma-4-e4b"


def test_a_copy_can_keep_a_choice_of_its_own_by_the_same_rules(tmp_path: Path) -> None:
    """In a process of its own: `conftest.py` puts another file in the place of the usual one."""
    named = tmp_path / "own.json"
    named.write_text('{"built_in":"gemma-4-e4b"}')
    env = os.environ | {"REDOUBT_MODEL_CHOICE": str(named), "HOME": str(tmp_path)}
    ask = "from redoubt.providers.choice import read_choice; print(read_choice())"

    def read() -> subprocess.CompletedProcess[str]:
        command = [sys.executable, "-c", ask]
        return subprocess.run(command, env=env, capture_output=True, text=True, check=False)

    named.chmod(0o600)
    assert "gemma-4-e4b" in read().stdout
    named.chmod(0o622)
    assert "other accounts can change" in read().stderr
