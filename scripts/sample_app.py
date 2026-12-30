"""Run `redoubt` with one app: the sample, or one of your own.

    uv run python scripts/sample_app.py db setup
    uv run python scripts/sample_app.py house load
    uv run python scripts/sample_app.py web
    uv run python scripts/sample_app.py --app ../loans db setup

An install shows one app, and this repository's own environment has the sample. So this makes
an environment with the harness and that app alone. It also keeps the app apart from your own data:
it has a database of its own, `redoubt_sample`, and its traces, files, backups and test results are
in ~/.redoubt/sample/. With `--app` both are named for its folder: `redoubt_app_loans` and
~/.redoubt/app_loans/. The key that signs tokens is shared. So is the model you chose, until
`scripts/demo.py --with-model` gives the sample a choice of its own.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator, MutableMapping, Sequence
from contextlib import contextmanager
from pathlib import Path

from test_harness import ROOT, harness_alone

SAMPLE = ROOT / "examples" / "home_maintenance"
COMMAND = "uv run python scripts/sample_app.py"
# The port, and where the models are.
KEPT = ("REDOUBT_DB_PORT", "REDOUBT_MODEL_DIR", "REDOUBT_GEMMA_DIR")


def drop_settings(environment: MutableMapping[str, str]) -> None:
    """Take out what this Terminal says about a database, such as `REDOUBT_ENV_FILE` of another copy
    of Redoubt. Both Docker and Redoubt would put it before `.env`, and not in the same way: Docker
    made the database with one copy's passwords, and Redoubt tried the other's. What
    is in `KEPT` stays: both read the port alike. It says the names, and never a value, because
    that could be a password."""
    about = re.compile(r"(REDOUBT|COMPOSE|POSTGRES|PG)[A-Z_]*")
    names = sorted(n for n in environment if about.fullmatch(n) and n not in KEPT)
    for name in names:
        del environment[name]
    if names:
        why = "Left out settings of this Terminal, to use this folder's .env"
        print(f"{why}: {', '.join(names)}", file=sys.stderr, flush=True)


def app_environment(outer: dict[str, str], home: Path, name: str) -> dict[str, str]:
    """Nothing here is taken from `outer`: a database named there is somebody's own."""
    folder = home / ".redoubt" / name
    own = folder / "model.json"
    choice = {"REDOUBT_MODEL_CHOICE": str(own)} if own.exists() else {}
    return {name: value for name, value in outer.items() if name != "VIRTUAL_ENV"} | {
        "REDOUBT_DATABASE": f"redoubt_{name}",
        "REDOUBT_TRACE_DIR": str(folder / "traces"),
        "REDOUBT_BACKUP_DIR": str(folder / "backups"),
        "REDOUBT_EVALS_DIR": str(folder / "evals"),
        "REDOUBT_APPS_DIR": str(folder / "apps"),
        "REDOUBT_FILES_DIR": str(folder / "files"),
        **choice,
    }


def name_of(app: Path) -> str:
    """It becomes the name of a database and a folder. `app_` keeps it from being one of Redoubt's
    own, such as `traces`."""
    if app == SAMPLE:
        return "sample"
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", app.name):
        raise SystemExit(f"error: name the folder with small letters, digits and _: {app.name}")
    if not (app / "pyproject.toml").is_file():
        raise SystemExit(f"error: there is no app in {app}: it has no pyproject.toml")
    return f"app_{app.name}"


def claim(folder: Path, app: Path) -> None:
    """Two apps whose folders have the same name would share a database. So the first is noted."""
    note = folder / "app"
    if not note.exists():
        note.write_text(f"{app}\n")
    elif (first := note.read_text().strip()) != str(app):
        raise SystemExit(
            f"error: {folder.name} is the data of the app in {first}. Give this app's folder"
            f" another name. If you moved the app, delete {note}"
        )


def left_out(folder: str, names: list[str]) -> set[str]:
    """Not copied: what starts with a dot, such as .env, and caches. A link is refused, because
    what it leads to would be copied."""
    out = {name for name in names if name.startswith(".") or name == "__pycache__"}
    for name in names:
        if name not in out and (Path(folder) / name).is_symlink():
            raise SystemExit(f"error: an app can't have links in its folder: {Path(folder) / name}")
    return out


@contextmanager
def redoubt_with(app: Path) -> Iterator[tuple[list[str], dict[str, str]]]:
    """The start of a `redoubt` command where only this app is installed, and its environment."""
    name = name_of(app)
    env = app_environment(dict(os.environ), Path.home(), name)
    for folder in (Path.home() / ".redoubt", Path.home() / ".redoubt" / name):
        folder.mkdir(mode=0o700, exist_ok=True)  # `parents` would leave the first open to others
    if app != SAMPLE:
        claim(Path.home() / ".redoubt" / name, app)
    with tempfile.TemporaryDirectory() as made:
        # From a new folder each time: uv would keep using what it built from the old one.
        copy = Path(made) / "app"
        shutil.copytree(app, copy, ignore=left_out)
        yield [*harness_alone(Path(made), env), "--with", str(copy), "redoubt"], env


def main(args: Sequence[str]) -> int:
    app, command = SAMPLE, COMMAND
    drop_settings(os.environ)
    if args and args[0] == "--app":
        if len(args) < 2:
            raise SystemExit("error: --app needs the folder of an app")
        app, command, args = Path(args[1]).resolve(), f"{COMMAND} --app {args[1]}", args[2:]
    with redoubt_with(app) as (redoubt, env):
        print(f"In what follows, `redoubt` stands for: {command}", file=sys.stderr, flush=True)
        env = env | {"REDOUBT_STARTED_AS": f"{command} web"}
        try:
            return subprocess.run([*redoubt, *args], cwd=ROOT, env=env, check=False).returncode
        except KeyboardInterrupt:  # how `redoubt web` is stopped. It has said so itself
            return 130


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
