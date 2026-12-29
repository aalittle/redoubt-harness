"""`redoubt web --open`: the link holds a key, so where it goes matters."""

import socket
import subprocess
import threading
from collections.abc import Iterator
from typing import Any

import pytest

from redoubt.api import command

LINK = "http://127.0.0.1:1/open?key=secret"


def free_port() -> int:
    with socket.create_server((command.HOST, 0)) as server:
        return server.getsockname()[1]


@pytest.fixture
def ran(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[tuple[list[str], str]]]:
    seen: list[tuple[list[str], str]] = []

    def run(args: list[str], *, input: str, **_: Any) -> None:
        seen.append((args, input))

    monkeypatch.setattr(subprocess, "run", run)
    yield seen


def openers() -> list[threading.Thread]:
    return [thread for thread in threading.enumerate() if thread.name == "open"]


def test_the_link_opens_once_the_server_answers_and_is_in_no_argument(
    ran: list[tuple[list[str], str]],
) -> None:
    port = free_port()
    command._open_when_ready(LINK, port)  # pyright: ignore[reportPrivateUsage]
    (opener,) = openers()
    opener.join(0.3)
    assert opener.is_alive() and not ran  # nothing answers yet
    with socket.create_server((command.HOST, port)):
        opener.join(5)
    ((args, given),) = ran
    assert "secret" not in " ".join(args)  # any account can read the arguments
    assert LINK in given
