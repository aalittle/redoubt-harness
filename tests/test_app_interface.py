"""An app says which version of the harness's interface it is made for. See ADR 0100."""

import importlib
from importlib.metadata import EntryPoint
from itertools import count
from pathlib import Path

import pytest

import redoubt
from redoubt.apps import INTERFACE, STATED
from redoubt.cli import main
from redoubt.db.packs import discover_packs

NUMBERS = count()


def install(
    monkeypatch: pytest.MonkeyPatch, folder: Path, stated: str, only: str | None = None
) -> str:
    """A made-up app, as if it were the only one installed. Both its parts ask the harness for a
    name that isn't there, as an app for another version would."""
    package = f"other_app_{next(NUMBERS)}"
    (folder / package).mkdir()
    (folder / package / "__init__.py").write_text(stated)
    (folder / package / "parts.py").write_text("from redoubt.app import NotInThisVersion\n")
    monkeypatch.syspath_prepend(str(folder))
    importlib.invalidate_caches()

    def installed(*, group: str) -> list[EntryPoint]:
        return [EntryPoint("other", f"{package}.parts:X", group)] if only in (None, group) else []

    monkeypatch.setattr("redoubt.cli.entry_points", installed)
    monkeypatch.setattr("redoubt.db.packs.entry_points", installed)
    return package


@pytest.mark.parametrize("group", ["redoubt.commands", "redoubt.packs"])
@pytest.mark.parametrize(
    ("version", "update"), [(INTERFACE + 1, "Redoubt"), (INTERFACE - 1, "app")]
)
def test_an_app_for_another_version_is_refused_by_name(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    group: str,
    version: int,
    update: str,
) -> None:
    package = install(monkeypatch, tmp_path, f"{STATED} = {version}\n", only=group)
    assert main(["db", "setup"]) == 1
    said = capsys.readouterr().err
    assert package in said
    assert f"version {version} " in said and f"has version {INTERFACE}." in said
    assert said.strip().endswith(f"Update the {update}")


@pytest.mark.parametrize("stated", ["", f"{STATED} = '1'\n", f"{STATED} = True\n"])
def test_an_app_that_states_no_version_is_refused(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    stated: str,
) -> None:
    install(monkeypatch, tmp_path, stated)
    assert main(["proposals"]) == 1
    assert "doesn't say which version" in capsys.readouterr().err


def test_an_app_for_this_version_is_loaded(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """It gets as far as its own mistake, so the refusals above are about the number."""
    install(monkeypatch, tmp_path, f"{STATED} = {INTERFACE}\n")
    with pytest.raises(ImportError, match="NotInThisVersion"):
        discover_packs()


def app_commands(
    monkeypatch: pytest.MonkeyPatch, folder: Path, *names: str, below: str = "pack"
) -> None:
    """One made-up app for each name, with a command of that name and one under it."""
    entries: list[EntryPoint] = []
    for name in names:
        package = f"other_app_{next(NUMBERS)}"
        (folder / package).mkdir()
        (folder / package / "__init__.py").write_text(f"{STATED} = {INTERFACE}\n")
        (folder / package / "command.py").write_text(
            "def configure(parser):\n"
            f"    parser.add_subparsers(required=True).add_parser({below!r}).set_defaults(\n"
            "        handler=lambda args: 7)\n"
        )
        entries.append(EntryPoint(name, f"{package}.command:configure", "redoubt.commands"))
    monkeypatch.syspath_prepend(str(folder))
    importlib.invalidate_caches()
    monkeypatch.setattr("redoubt.cli.entry_points", lambda *, group: entries)


def test_two_apps_can_have_commands_of_the_same_name(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    app_commands(monkeypatch, tmp_path, "boat", "tent")
    assert main(["boat", "pack"]) == main(["tent", "pack"]) == 7
    with pytest.raises(SystemExit):  # it can't tell which one is meant
        main(["pack"])
    assert "invalid choice: 'pack'" in capsys.readouterr().err


def test_an_apps_command_typed_without_its_name_says_where_it_is(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    app_commands(monkeypatch, tmp_path, "boat")
    assert main(["pack", "--now"]) == 2
    assert capsys.readouterr().err == "error: use `redoubt boat pack`\n"


@pytest.mark.parametrize(
    ("names", "whose"), [(["ask"], "Redoubt has"), (["boat", "boat"], "another app has")]
)
def test_an_app_can_not_take_a_command_that_is_there(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    names: list[str],
    whose: str,
) -> None:
    app_commands(monkeypatch, tmp_path, *names)
    assert main(["proposals"]) == 1
    assert f"wants the command `redoubt {names[0]}`, which {whose} already" in (
        capsys.readouterr().err
    )


def test_the_version_carries_the_number_of_the_interface() -> None:
    """An app's package asks for `redoubt-harness>=0.7,<0.8`, so the two have to agree."""
    assert redoubt.__version__.split(".")[:2] == ["0", str(INTERFACE)]


@pytest.mark.parametrize("name", ["redoubt.app", "redoubt.app.screens", "redoubt.app.evals"])
def test_every_public_name_is_there_once(name: str) -> None:
    module = importlib.import_module(name)
    names: list[str] = module.__all__
    assert len(names) == len(set(names))
    assert all(hasattr(module, one) for one in names)
