"""A running `redoubt web` for one test, and what it stored."""

import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from model import NAME
from playwright.sync_api import Page

from redoubt.db.settings import SUPERUSER, DbSettings

PATIENCE = 20.0  # seconds for one step. A step that works takes far less, also on a slow computer.
SERVE = Path(__file__).with_name("serve.py")


@dataclass(frozen=True)
class Redoubt:
    settings: DbSettings
    link: str  # the one it prints, which lets a browser in

    def stored(self, query: str) -> list[tuple[Any, ...]]:
        with self.settings.connect(SUPERUSER, autocommit=True) as conn:
            return conn.execute(query.encode()).fetchall()

    def add_viewer(self, name: str) -> None:
        with self.settings.connect(SUPERUSER, autocommit=True) as conn:
            conn.execute(
                "with u as (insert into app_user (display_name) values (%s) returning id)"
                " insert into membership (household_id, user_id, role)"
                " select h.id, u.id, 'viewer' from household h, u",
                (name,),
            )


Visit = Callable[[Redoubt], Page]


@contextmanager
def running(
    settings: DbSettings, folder: Path, apps: str, *more: str, model_port: int | None = None
) -> Iterator[Redoubt]:
    """Without a port it has no model, as on a computer where nobody has downloaded one."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    env = {
        **settings.secrets,
        "PATH": os.environ["PATH"],
        "HOME": str(folder),
        "PYTHONUNBUFFERED": "1",
        "REDOUBT_DB_HOST": settings.host,
        "REDOUBT_DB_PORT": str(settings.port),
        "REDOUBT_DATABASE": settings.database,
        "REDOUBT_ENV_FILE": str(folder / "none"),
    }
    if model_port is not None:
        choice = folder / "model.json"
        choice.write_text(json.dumps({"model": NAME, "port": model_port}))
        choice.chmod(0o600)
        env["REDOUBT_MODEL_CHOICE"] = str(choice)
    said = folder / "server.log"
    with said.open("w") as log:
        command = [sys.executable, str(SERVE), apps, *more, "--port", str(port)]
        server = subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT)
    try:
        yield Redoubt(settings, _link(server, port, said))
    finally:
        server.terminate()
        try:
            server.wait(PATIENCE)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


def _link(server: "subprocess.Popen[bytes]", port: int, said: Path) -> str:
    """The link, once the server answers. It is printed a moment before that."""
    until = time.monotonic() + PATIENCE * 3
    while time.monotonic() < until and server.poll() is None:
        links = [line.split()[-1] for line in said.read_text().splitlines() if "/open?" in line]
        if links:
            with socket.socket() as knock:
                if knock.connect_ex(("127.0.0.1", port)) == 0:
                    return links[0]
        time.sleep(0.05)
    pytest.fail(f"`redoubt web` did not start:\n{said.read_text()}")
