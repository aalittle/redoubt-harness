"""scripts/demo.py and scripts/sample_app.py: the passwords, the names, and what trouble says."""

import importlib
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from guide import Write, steps, write
from home_world import Home

from redoubt.cli import main
from redoubt.db.settings import DbSettings

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def demo(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return importlib.import_module("demo")


@pytest.fixture
def sample(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    return importlib.import_module("sample_app")


def test_what_runs_an_app_has_no_package_that_only_a_check_needs(
    sample: Any, tmp_path: Path
) -> None:
    sample.harness_alone(tmp_path, dict(os.environ))
    packages = (tmp_path / "requirements.txt").read_text()
    assert "httpx==" in packages and "cohere-melody==" not in packages


def test_each_password_is_its_own_and_only_this_account_can_read_them(
    demo: Any, tmp_path: Path
) -> None:
    example = (ROOT / ".env.example").read_text()
    made = tmp_path / ".env"
    assert demo.make_passwords(made, example)
    lines = dict(line.split("=", 1) for line in made.read_text().splitlines() if "=" in line)
    passwords = [value for name, value in lines.items() if name.endswith("_PASSWORD")]
    assert len(passwords) == example.count("_PASSWORD=change-me") == len(set(passwords))
    assert all(len(password) >= 32 for password in passwords)
    assert made.stat().st_mode & 0o777 == 0o600


def test_passwords_that_are_there_are_never_changed(demo: Any, tmp_path: Path) -> None:
    mine = tmp_path / ".env"
    mine.write_text("POSTGRES_PASSWORD=mine\n")
    assert not demo.make_passwords(mine, "POSTGRES_PASSWORD=change-me\n")
    assert mine.read_text() == "POSTGRES_PASSWORD=mine\n"
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "elsewhere")
    assert not demo.make_passwords(link, "")
    assert not (tmp_path / "elsewhere").exists()


def test_two_copies_in_folders_of_one_name_get_a_database_each(demo: Any, tmp_path: Path) -> None:
    """Docker reads this name from .env. Without it, it takes the folder's, and the second copy
    met the first one's database with passwords that can't open it."""
    names: list[str] = []
    for copy in (tmp_path / "redoubt", tmp_path / "redoubt" / "redoubt"):
        copy.mkdir()
        demo.make_passwords(copy / ".env", "POSTGRES_PASSWORD=change-me\n# A=")
        names += re.findall(r"(?m)^COMPOSE_PROJECT_NAME=(.*)$", (copy / ".env").read_text())
    assert len(set(names)) == 2
    assert all(re.fullmatch(r"redoubt-[0-9a-f]{8}", name) for name in names)


@pytest.mark.parametrize("mine", [False, True])
def test_a_database_with_other_passwords_leaves_the_persons_file(
    demo: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mine: bool
) -> None:
    """A new file stays too. It has the only passwords of the database that it names."""
    (tmp_path / ".env.example").write_text("POSTGRES_PASSWORD=change-me\n")
    if mine:
        (tmp_path / ".env").write_text("POSTGRES_PASSWORD=mine\n")

    def do(command: list[str], *_: Any) -> None:
        if "setup" in command:
            raise demo.Stop(f"first\nport 5432 failed: {demo.REFUSED} for user\nlast")

    monkeypatch.setattr(demo, "ROOT", tmp_path)
    monkeypatch.setattr(demo, "do", do)
    monkeypatch.setattr(demo, "require_docker", lambda: None)
    monkeypatch.setattr(demo, "page_is_old", lambda: False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(os, "environ", dict(os.environ))  # the demo takes settings out of it
    with pytest.raises(demo.Stop, match=r"^port 5432 failed") as stopped:
        demo.main([])
    said = str(stopped.value)
    assert ("other passwords" in said, "another Postgres" in said) == (mine, not mine)
    assert "--volumes" not in said  # it could be somebody's real data
    made = (tmp_path / ".env").read_text()
    assert made == "POSTGRES_PASSWORD=mine\n" if mine else "COMPOSE_PROJECT_NAME=" in made


def test_settings_of_another_copy_reach_neither_docker_nor_redoubt(
    demo: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """With another copy's REDOUBT_ENV_FILE, Docker made the database with the new passwords and
    Redoubt tried the old ones."""
    others = {
        "REDOUBT_ENV_FILE": "/other/.env",
        "REDOUBT_DB_HOST": "192.0.2.1",
        "REDOUBT_OWNER_PASSWORD": "secret-1",
        "POSTGRES_PASSWORD": "secret-2",
        "COMPOSE_PROJECT_NAME": "other",
        "COMPOSE_FILE": "/other/compose.yaml",
        "PGHOSTADDR": "192.0.2.1",
    }
    kept = {"REDOUBT_DB_PORT": "5439", "HOME": str(tmp_path)}
    (tmp_path / ".env.example").write_text("POSTGRES_PASSWORD=change-me\n")
    seen: list[dict[str, str]] = []

    def do(command: list[str], _: str, env: dict[str, str] | None = None) -> None:
        seen.append(dict(os.environ if env is None else env))
        if "setup" in command:
            raise demo.Stop("enough")

    monkeypatch.setattr(demo, "ROOT", tmp_path)
    monkeypatch.setattr(demo, "do", do)
    monkeypatch.setattr(demo, "require_docker", lambda: None)
    monkeypatch.setattr(demo, "page_is_old", lambda: False)
    monkeypatch.setattr(os, "environ", {**os.environ, **others, **kept})
    with pytest.raises(demo.Stop, match="enough"):
        demo.main([])
    assert len(seen) == 2  # Docker, then Redoubt
    for env in seen:
        assert not others.keys() & env.keys()
        assert env["REDOUBT_DB_PORT"] == "5439"
    said = capsys.readouterr().err
    assert "REDOUBT_ENV_FILE" in said
    assert "secret" not in said


def test_the_sample_app_uses_the_env_file_of_its_own_folder(
    sample: Any, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    others = {"REDOUBT_ENV_FILE": "/other/.env", "REDOUBT_OWNER_PASSWORD": "secret"}
    kept = {"REDOUBT_DB_PORT": "5439", "REDOUBT_MODEL_DIR": "/models/r7b"}
    seen: list[dict[str, str]] = []

    @contextmanager
    def redoubt_with(app: Path) -> Iterator[tuple[list[str], dict[str, str]]]:
        seen.append(sample.app_environment(dict(os.environ), Path("/home"), "sample"))
        yield ["true"], dict(os.environ)

    monkeypatch.setattr(sample, "redoubt_with", redoubt_with)
    monkeypatch.setattr(os, "environ", {**os.environ, **others, **kept})
    assert sample.main(["db", "setup"]) == 0
    [env] = seen
    assert not others.keys() & env.keys()
    assert kept.items() <= env.items()
    said = capsys.readouterr()
    assert "REDOUBT_ENV_FILE" in said.err
    assert "secret" not in said.err
    assert said.out == ""  # what a command prints may be read by a program


def test_what_failed_is_shown_with_what_to_do(demo: Any) -> None:
    with pytest.raises(demo.Stop, match=r"(?s)broken.*Try this\."):
        demo.do([sys.executable, "-c", "print('broken'); raise SystemExit(1)"], "Try this.")


def test_docker_that_is_missing_or_stopped_is_said(
    demo: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(demo.Stop, match="not installed"):
        demo.require_docker()
    docker = tmp_path / "docker"
    docker.write_text("#!/bin/sh\necho 'no such context' >&2\nexit 1\n")
    docker.chmod(0o755)
    with pytest.raises(demo.Stop, match=r"(?s)^no such context\n.*can't reach Docker"):
        demo.require_docker()


def test_an_app_gets_a_database_and_folder_named_for_it(sample: Any, tmp_path: Path) -> None:
    app = tmp_path / "loans"
    app.mkdir()
    with pytest.raises(SystemExit, match="no pyproject"):
        sample.name_of(app)
    (app / "pyproject.toml").write_text("")
    assert sample.name_of(app) == "app_loans"
    assert sample.name_of(sample.SAMPLE) == "sample"
    for bad in ("..", "My App", "x;y"):
        with pytest.raises(SystemExit, match="small letters"):
            sample.name_of(tmp_path / bad)


def test_the_guides_app_is_built_and_run_from_its_folder(
    sample: Any, fresh_settings: DbSettings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = tmp_path / "loans"
    for step in steps():
        for one in step:
            if isinstance(one, Write):
                write(app, one)
    monkeypatch.setattr(sample.Path, "home", lambda: tmp_path)
    with sample.redoubt_with(app) as (redoubt, env):
        assert env["REDOUBT_DATABASE"] == "redoubt_app_loans"
        env = env | {"REDOUBT_DATABASE": fresh_settings.database}

        def run(*args: str) -> str:
            done = subprocess.run([*redoubt, *args], cwd=ROOT, env=env, capture_output=True)
            assert done.returncode == 0, done.stderr.decode()
            return done.stdout.decode()

        assert "applied loans/0001_init.sql" in run("db", "setup")
        run("household", "create", "Loans", "--owner", "Sam", "--made-up")
        assert "FROM loans.lent" in run("ask", "What is lent?")


def test_two_apps_never_share_a_database(sample: Any, tmp_path: Path) -> None:
    sample.claim(tmp_path, Path("/a/loans"))
    sample.claim(tmp_path, Path("/a/loans"))
    with pytest.raises(SystemExit, match="/a/loans"):
        sample.claim(tmp_path, Path("/b/loans"))


def test_only_the_apps_own_files_are_copied(sample: Any, tmp_path: Path) -> None:
    app, private = tmp_path / "app", tmp_path / "private"
    app.mkdir()
    private.mkdir()
    for name in (".env", "pack.py"):
        (app / name).write_text("")
    shutil.copytree(app, tmp_path / "copy", ignore=sample.left_out)
    assert [file.name for file in (tmp_path / "copy").iterdir()] == ["pack.py"]
    (app / "data").symlink_to(private)
    with pytest.raises(SystemExit, match="links"):
        shutil.copytree(app, tmp_path / "again", ignore=sample.left_out)


def test_a_password_from_the_example_never_reaches_postgres(
    demo: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".env").write_text("POSTGRES_PASSWORD=change-me\nREDOUBT_ASK_PASSWORD=x\n")
    (tmp_path / ".env.example").write_text("")
    ran: list[Any] = []
    monkeypatch.setattr(demo, "ROOT", tmp_path)
    monkeypatch.setattr(demo, "require_docker", lambda: None)
    monkeypatch.setattr(demo, "do", lambda *args: ran.append(args))
    monkeypatch.setattr(os, "environ", dict(os.environ))
    with pytest.raises(demo.Stop, match=r"for: POSTGRES_PASSWORD$"):
        demo.main([])
    assert not ran


def test_a_house_that_is_there_stays(
    home: Home, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("REDOUBT_DATABASE", home.settings.database)
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(home.root))
    assert main(["house", "load", "--if-empty"]) == 0
    home.conn.execute("delete from work")
    home.conn.commit()
    assert main(["house", "load", "--if-empty"]) == 0
    assert "stays as it is" in capsys.readouterr().out
    assert home.rows("work") == []


@pytest.mark.parametrize("here", [True, False])
def test_the_demo_gets_a_model_only_when_asked_and_keeps_the_choice_to_itself(
    demo: Any, sample: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, here: bool
) -> None:
    ran: list[tuple[list[str], dict[str, str]]] = []

    def run(command: list[str], *, env: dict[str, str], **_: Any) -> Any:
        ran.append((command, env))
        return subprocess.CompletedProcess(command, 0, "", "")

    if here:
        model = tmp_path / ".redoubt" / "models" / demo.MODEL_FOLDER
        model.mkdir(parents=True)
        (model / "config.json").write_text("{}")
    (tmp_path / ".env").write_text("POSTGRES_PASSWORD=mine\n")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(os, "environ", dict(os.environ))
    monkeypatch.setattr(demo, "ROOT", tmp_path)
    (tmp_path / ".env.example").write_text("POSTGRES_PASSWORD=change-me\n")
    monkeypatch.setattr(demo, "require_docker", lambda: None)
    monkeypatch.setattr(demo, "page_is_old", lambda: False)
    monkeypatch.setattr(demo, "runs_models", lambda: True)
    monkeypatch.setattr(demo, "do", lambda command, _, env=None: run(command, env=env or {}))
    monkeypatch.setattr(demo.subprocess, "run", run)

    @contextmanager
    def redoubt_with(_: Path) -> Iterator[tuple[list[str], dict[str, str]]]:
        yield ["redoubt"], sample.app_environment(dict(os.environ), tmp_path, "sample")

    monkeypatch.setattr(demo, "redoubt_with", redoubt_with)
    assert demo.main(["--with-model", "--port", "8400"]) == 0
    asked = [command for command, _ in ran if "prepare.sh" in command[0]]
    assert asked == ([] if here else [["scripts/prepare.sh", "gemma-4-e4b"]])
    own = str(tmp_path / ".redoubt" / "sample" / "model.json")
    [(use, chosen)] = [(c, env) for c, env in ran if c[-3:] == ["model", "use", "gemma-4-e4b"]]
    assert chosen["REDOUBT_MODEL_CHOICE"] == own and use
    web, env = ran[-1]
    assert web[-3:] == ["--open", "--port", "8400"] and env["REDOUBT_MODEL_CHOICE"] == own
    ran.clear()
    assert demo.main([]) == 0
    assert not [command for command, _ in ran if "prepare.sh" in command[0] or "use" in command]
    # From then on the sample keeps its own choice, and before that it shares Redoubt's.
    assert "REDOUBT_MODEL_CHOICE" not in sample.app_environment({}, tmp_path, "sample")
    Path(own).parent.mkdir(parents=True)
    Path(own).write_text("{}")
    assert sample.app_environment({}, tmp_path, "sample")["REDOUBT_MODEL_CHOICE"] == own


def test_the_demo_says_where_redoubt_runs_no_model(
    demo: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(demo, "runs_models", lambda: False)
    with pytest.raises(demo.Stop, match="runbook"):
        demo.main(["--with-model"])


def test_the_demo_names_the_model_that_redoubt_downloads(demo: Any) -> None:
    from redoubt.providers.built_in import BUILT_IN

    assert BUILT_IN[demo.MODEL].folder == demo.MODEL_FOLDER
    heading = demo.OTHER_MODELS.split(" under ")[1]
    assert f"## {heading}" in (ROOT / "docs" / "runbook.md").read_text()
