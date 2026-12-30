"""See the harness work: set up, load a made-up house, and open the page.

    uv run python scripts/demo.py

It needs Docker, and no model. Run it again whenever you like: it does only what isn't done yet. The
house is in a database of its own, so a household of yours is not touched.
"""

import os
import re
import secrets
import subprocess
import sys
import time
from collections.abc import MutableMapping, Sequence
from pathlib import Path

from sample_app import SAMPLE, redoubt_with
from test_harness import ROOT

PAGE = ROOT / "src" / "redoubt" / "api" / "page" / "index.html"
REFUSED = "password authentication failed"
OTHER = (
    "This database was made with other passwords than those in .env. Nothing in it was changed. If"
    " you have the .env file that it was made with, put that one here. Or leave this database as it"
    " is and get a new one: rename .env to .env.old, and run this again."
)
NOT_OURS = (
    "Redoubt just made this database, and something refused the passwords that it was made with. So"
    " another Postgres probably answered on that port. Nothing in it was changed. Use another port:"
    " add REDOUBT_DB_PORT=5439 to .env, and run this again."
)
PORT_TAKEN = (
    "If port 5432 is in use, another database has it. `docker ps` shows its name, and `docker stop"
    " NAME` stops it and keeps its data. Or use another port: add REDOUBT_DB_PORT=5433 to .env."
)


class Stop(Exception):
    """What went wrong, and what to do about it."""


def step(said: str) -> None:
    print(f"==> {said}", flush=True)


def do(command: Sequence[str], otherwise: str, env: dict[str, str] | None = None) -> None:
    """Run it, and show what it said only if it failed."""
    done = subprocess.run(
        command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    if done.returncode != 0:
        raise Stop(f"{done.stdout.strip()}\n\n{otherwise}")


def drop_settings(environment: MutableMapping[str, str]) -> list[str]:
    """Take out what this Terminal says about a database, such as `REDOUBT_ENV_FILE` of another copy
    of Redoubt. Both Docker and Redoubt would put it before `.env`, and not in the same way: Docker
    made the database with one copy's passwords, and Redoubt tried the other's. The port stays,
    because both read it alike. Returns the names, and never a value: it could be a password."""
    about = re.compile(r"(REDOUBT|COMPOSE|POSTGRES|PG)[A-Z_]*")
    names = sorted(n for n in environment if about.fullmatch(n) and n != "REDOUBT_DB_PORT")
    for name in names:
        del environment[name]
    return names


def refusal(said: str) -> str:
    """The line that names the port and the role. Postgres never puts a password in it."""
    return next(line.strip() for line in said.splitlines() if REFUSED in line)


def require_docker() -> None:
    ask = ["docker", "ps", "--quiet"]  # `docker info` ends well in some versions with no server
    try:
        asked = subprocess.run(ask, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        raise Stop(
            "Docker is not installed. The database runs in it. Docker Desktop is one way to get"
            " it: https://docs.docker.com/desktop/"
        ) from None
    if asked.returncode != 0:
        raise Stop(
            f"{asked.stderr.strip()}\n\nThis Terminal can't reach Docker. Start it, or quit and"
            " open it again if it says it is running. `docker ps` works once it can be reached."
        )


def make_passwords(env_file: Path, example: str) -> bool:
    """A random password for each role, in a file that only this account can read. A file that is
    there is never changed.

    Docker names a database after its folder, so two copies in folders of one name would share one.
    New passwords can't open it, so a new file also names a database that nobody else has."""
    text = re.sub(
        r"(?m)^(\w+_PASSWORD)=.*$", lambda m: f"{m[1]}={secrets.token_urlsafe(24)}", example
    )
    text = f"{text.rstrip()}\n# Docker's name for this copy's database.\n{own_database()}\n"
    try:
        opened = os.open(env_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    with os.fdopen(opened, "w") as file:
        file.write(text)
    return True


def own_database() -> str:
    return f"COMPOSE_PROJECT_NAME=redoubt-{secrets.token_hex(4)}"


def unset_passwords(text: str) -> list[str]:
    found = re.findall(r"(?m)^(\w+_PASSWORD)=(.*)$", text)
    return [name for name, value in found if value.strip(" \"'") in ("", "change-me")]


def page_is_old() -> bool:
    if not PAGE.is_file():
        return True
    web = ROOT / "web"
    sources = [*(web / "src").rglob("*"), web / "package-lock.json"]
    return max(file.stat().st_mtime for file in sources) > PAGE.stat().st_mtime


def main(args: Sequence[str]) -> int:
    """`args` go to `redoubt web`, such as `--port 8400`."""
    started = time.monotonic()
    if dropped := drop_settings(os.environ):
        step(
            f"Left out settings of this Terminal, because .env has the demo's: {', '.join(dropped)}"
        )
    require_docker()
    new = make_passwords(ROOT / ".env", (ROOT / ".env.example").read_text())
    if not new and (unset := unset_passwords((ROOT / ".env").read_text())):
        # Postgres would keep the one from .env.example as the real password of its new database.
        raise Stop(f"Set a password of your own in .env for: {', '.join(unset)}")
    if new:
        step("Made a password for each role, in .env")
    step("Starting Postgres")
    do(["docker", "compose", "up", "-d", "--wait"], PORT_TAKEN)
    if page_is_old():
        step("Building the page. The first time, this downloads its packages")
        do([sys.executable, "web/build.py"], "The page could not be built.")
    step("Putting together Redoubt and the sample app, Redoubt Home")
    with redoubt_with(SAMPLE) as (redoubt, env):
        try:
            do([*redoubt, "db", "setup"], "The database is not set up.", env)
        except Stop as stopped:
            if REFUSED not in str(stopped):
                raise
            # A new .env stays: it is the only one with the passwords of the database it names.
            raise Stop(f"{refusal(str(stopped))}\n\n{NOT_OURS if new else OTHER}") from None
        do([*redoubt, "house", "load", "--if-empty"], "The made-up house is not loaded.", env)
        step(f"Ready after {time.monotonic() - started:.0f} seconds")
        print("On the page, press Find out. Then approve the reminder in To do.\n", flush=True)
        try:
            web = [*redoubt, "web", "--open", *args]
            env = env | {"REDOUBT_STARTED_AS": "uv run python scripts/demo.py"}
            return subprocess.run(web, cwd=ROOT, env=env, check=False).returncode
        except KeyboardInterrupt:  # how it is stopped
            return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Stop as stopped:
        sys.exit(f"error: {stopped}")
