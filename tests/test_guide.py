"""Follows docs/build-an-app.md in a new folder: every file it shows, and every command."""

import sys
import tomllib
from collections.abc import Callable
from importlib.metadata import EntryPoint
from pathlib import Path
from typing import Any

import pytest
from fakes import FakeProvider, calls
from guide import GUIDE, Run, Write, steps, write
from web_world import Browser

from redoubt.api.static import StaticFile
from redoubt.cli import main
from redoubt.db.settings import DbSettings


class Reader:
    """Somebody who follows the page."""

    def __init__(self, folder: Path, patch: pytest.MonkeyPatch, capsys: Any) -> None:
        self.folder, self.patch, self.capsys = folder, patch, capsys
        self.apps: list[Any] = []

    def forget(self) -> None:
        """Each command is a new process for a reader, so it reads the files again."""
        for name in [name for name in sys.modules if name.split(".")[0] == "loans"]:
            del sys.modules[name]

    def run(self, *args: str, code: int = 0) -> str:
        self.forget()
        ended = main(list(args))
        said = self.capsys.readouterr()
        assert ended == code, said.err
        return said.out

    def page(self) -> Browser:
        self.run("web")
        return Browser(self.apps.pop())


@pytest.fixture
def reader(
    fresh_settings: DbSettings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> Reader:
    folder = tmp_path / "loans"
    folder.mkdir()
    made = Reader(folder, monkeypatch, capsys)

    def installed(*, group: str) -> list[EntryPoint]:
        """What the app's own pyproject.toml says, as an install would have it."""
        project = tomllib.loads((folder / "pyproject.toml").read_text())["project"]
        named = project["entry-points"].get(group, {})
        return [EntryPoint(name, value, group) for name, value in named.items()]

    def serve(app: Any, _: Any) -> bool:
        made.apps.append(app)
        return True

    nothing: Callable[..., None] = lambda *_: None  # noqa: E731
    monkeypatch.setattr("redoubt.cli.entry_points", installed)
    monkeypatch.setattr("redoubt.db.packs.entry_points", installed)
    monkeypatch.setattr("redoubt.api.command._serve", serve)
    monkeypatch.setattr("redoubt.api.command._erase_every_hour", nothing)
    monkeypatch.setattr("redoubt.api.command.STATIC", tmp_path)
    shell = {"/": StaticFile(b"<p>hi</p>", "text/html", ())}
    monkeypatch.setattr("redoubt.api.static.load_static", lambda *_: shell)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("REDOUBT_DATABASE", fresh_settings.database)
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(tmp_path / "traces"))
    monkeypatch.syspath_prepend(str(tmp_path))
    return made


LIMIT = "When is it due?"  # the guide asks this to see it refused, which ends with 2


def follow(reader: Reader, step: list[Write | Run]) -> list[str]:
    said: list[str] = []
    for one in step:
        if isinstance(one, Write):
            write(reader.folder, one)
        elif one.args != ["web"]:  # each test of a page opens it itself
            said.append(reader.run(*one.args, code=2 if one.args[-1] == LIMIT else 0))
            assert one.says in said[-1]
    return said


def loans(browser: Browser) -> dict[str, Any]:
    return browser.http.get("/api/screens/loans").json()["view"]


def test_every_step_of_the_guide_works(reader: Reader) -> None:
    tables, page, change, question, agent = steps()

    follow(reader, tables)

    follow(reader, page)
    assert loans(reader.page())["headline"] == "0 things lent"

    follow(reader, change)
    browser = reader.page()
    (add,) = [block for block in loans(browser)["blocks"] if block["type"] == "adding"]
    values = dict(
        zip([field["name"] for field in add["fields"]], ("the ladder", "Ben"), strict=True)
    )
    asked = browser.post(f"/api/forms/{add['form']}", {"values": values}).json()
    assert loans(browser)["blocks"][0]["rows"] == []  # it waits
    assert asked["proposal"] in reader.run("proposals")
    assert browser.post(f"/api/proposals/{asked['proposal']}/approve").status_code == 200
    view = loans(reader.page())
    assert view["headline"] == "1 thing lent"
    assert view["blocks"][0]["rows"][0]["label"] == "the ladder: Ben"

    kept, answer, refused = follow(reader, question)
    assert kept == "loans: each question goes where its purpose says\n"
    assert "What is lent?" in refused  # what to ask instead
    assert "the ladder" in answer
    unknown = reader.run("ask", "What is lent?")
    assert "the ladder" in unknown and "WHERE" not in unknown

    model = FakeProvider(calls(("lend", '{"thing": "the drill", "person": "Ana"}')))
    reader.patch.setattr("redoubt.providers.choice.local_model", lambda: model)
    follow(reader, agent)
    assert "the drill" in reader.run("proposals")
    assert "the drill" not in reader.run("ask", "What is lent?")  # nobody approved it


def test_a_purpose_that_is_not_kept_is_named(reader: Reader) -> None:
    for step in steps()[:4]:
        follow(reader, [one for one in step if isinstance(one, Write) or one.args[0] == "db"])
    said = reader.run("purpose", code=1)  # nothing is lent yet
    assert said == "loans: LookUp: an example has a name that is not in the records\n"
    asking = reader.folder / "asking.py"
    asking.write_text(asking.read_text().replace('"what is lent"', '"what did I lend"'))
    said = reader.run("purpose", code=1)
    assert "'What is lent?' goes to nobody, not rules" in said
    assert "Limit: 'What is lent?' goes to nobody" in said
    reading = reader.folder / "reading.py"
    asking.write_text(asking.read_text().replace('"what did I lend"', '"what is lent"'))
    reading.write_text(reading.read_text().replace("SELECT thing,", "SELECT thingy,"))
    said = reader.run("purpose", code=1)
    assert "'What is lent?' goes to a query that fails, not rules" in said


def test_records_that_cannot_be_read_are_an_error_and_no_crash(reader: Reader) -> None:
    for step in steps()[:4]:
        follow(reader, [one for one in step if isinstance(one, Write) or one.args[0] == "db"])
    asking = reader.folder / "asking.py"
    raises = (
        "from redoubt.reading import ReadingUnavailable\n\n        raise ReadingUnavailable('x')"
    )
    asking.write_text(asking.read_text().replace('people["anyone"] = "anyone"', raises))
    assert reader.run("purpose", code=1) == ""  # the error is said apart


def test_the_guides_reader_cannot_be_talked_into_another_query(reader: Reader) -> None:
    """The guide is copied, so what it teaches about SQL has to be right."""
    asks = ("ask", "purpose")  # what is saved below is not there yet
    for step in steps()[:4]:
        follow(reader, [one for one in step if isinstance(one, Write) or one.args[0] not in asks])
    name = "o'x'or'1'='1"
    browser = reader.page()
    for thing, person in (("the saw", name), ("the ladder", "Ben")):
        values = {"values": {"thing": thing, "person": person}}
        asked = browser.post("/api/forms/lend", values).json()
        assert browser.post(f"/api/proposals/{asked['proposal']}/approve").status_code == 200
    said = reader.run("ask", f"What does {name} have?")
    assert "the saw" in said and "the ladder" not in said
    for unread in ("What does Zoe have?", "What does Ben, my brother, have?", "Should I ask Ben?"):
        assert "the ladder" not in reader.run("ask", unread, code=2)  # declined


@pytest.mark.parametrize(
    "block",
    [
        "```\nnonsense\n```",
        "```bash title=x\nno\n```",
        "~~~bash\nno\n~~~",
        "- ```bash\n  no\n  ```",
    ],
)
@pytest.mark.parametrize("before", ["## Step 1", "Open the page:", "## Where to go next"])
def test_no_block_of_the_page_is_left_out(block: str, before: str) -> None:
    page = GUIDE.read_text()
    assert before in page
    with pytest.raises(AssertionError):
        steps(page.replace(before, f"{block}\n\n{before}", 1))


def test_a_command_with_no_test_is_an_error() -> None:
    page = GUIDE.read_text()
    with pytest.raises(AssertionError, match="no test runs"):
        steps(page.replace("Open the page:", "```bash\nrm -r loans\n```\n\nOpen the page:", 1))


def test_the_guide_says_all_that_is_not_run() -> None:
    commands = [" ".join(one.args) for step in steps() for one in step if isinstance(one, Run)]
    assert commands.count("web") == 2 and len(commands) == 9
