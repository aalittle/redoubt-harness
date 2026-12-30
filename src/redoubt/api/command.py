"""`redoubt web`: start the local server."""

import argparse
import contextlib
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

import psycopg

from redoubt.agents import AgentSpec, PackSpec, Registry, RegistryError
from redoubt.ask import choose_agent, trace_dir
from redoubt.db.audit import AuditError
from redoubt.db.command import command_connection, record_failure, require_sound_database
from redoubt.db.packs import PackDb, discover_packs
from redoubt.db.settings import DbSettings, SettingsError, load_settings
from redoubt.evals import results_dir
from redoubt.folder import files_dir
from redoubt.memory import MemorySetup, erase_expired, memory_setup
from redoubt.providers.choice import read_choice
from redoubt.providers.one_thread import Models
from redoubt.purpose import Purpose
from redoubt.reading import Reader
from redoubt.retention import RetentionError, sweep
from redoubt.signing import load_or_create_key
from redoubt.surface import PackSurface, Screen

if TYPE_CHECKING:  # the web framework loads only when the server starts
    from redoubt.api.guard import Guard

HOST = "127.0.0.1"  # not a setting, on purpose
DEFAULT_PORT = 8321
# Inside the package, so an installed copy has it too. `web/build.py` puts it here. See ADR 0098.
STATIC = Path(__file__).resolve().parent / "page"
BUILDER = Path(__file__).resolve().parents[3] / "web" / "build.py"  # only in the repository


def configure(parser: argparse.ArgumentParser) -> None:
    parser.description = f"Serve the web UI on {HOST}. Nothing else on the network can reach it."
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument(
        "--open", action="store_true", dest="opens", help="open the page in your browser (Mac only)"
    )
    parser.set_defaults(handler=run)


def _open_when_ready(link: str, port: int) -> None:
    """Open the page once the server answers. The link holds the key that keeps other accounts out,
    so it goes to `osascript` through its input. As an argument of a command, any account could
    read it in the list of what runs. That is why this is for a Mac only. This server has the port
    by now, so nothing else can answer there and get the link."""

    def work() -> None:
        end = time.monotonic() + 30
        while time.monotonic() < end:
            with contextlib.suppress(OSError), socket.create_connection((HOST, port), timeout=1):
                break
            time.sleep(0.1)
        else:
            return
        with contextlib.suppress(OSError):  # the link is printed too, so nothing is lost
            subprocess.run(
                ["/usr/bin/osascript", "-"],
                input=f'open location "{link}"',
                text=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )

    threading.Thread(target=work, daemon=True, name="open").start()


def _erase_every_hour(settings: DbSettings) -> None:
    """Expired notes and old traces go while the server runs, not only when it starts."""

    def work() -> None:
        while True:
            time.sleep(3600)
            try:
                erase_expired(settings, trace_dir())
            except (psycopg.Error, OSError) as error:
                record_failure(trace_dir(), "web", f"could not erase expired notes: {_name(error)}")
            _sweep()

    # A daemon thread ends with the process. Each round is one transaction, so nothing is half done.
    threading.Thread(target=work, daemon=True, name="retention").start()


def _sweep() -> str | None:
    """Old traces staying a while longer is no reason to stop, or not to start."""
    try:
        return sweep(trace_dir())
    except (RetentionError, OSError) as error:
        why = str(error) if isinstance(error, RetentionError) else _name(error)
        record_failure(trace_dir(), "web", f"could not delete old traces: {why}")
        return f"Old traces were not deleted: {why}"


def _no_page() -> str:
    if BUILDER.is_file():
        return "The screens are not built yet. Run: uv run python web/build.py"
    return (
        "This copy of Redoubt was packaged without its screens, so there is no page to open."
        " Install one that has them. The other commands work."
    )


def _name(error: Exception) -> str:
    return type(error).__name__  # a database error's words can quote its data


def _take(port: int) -> socket.socket | None:
    """The port, held until the server listens on it. None if another program has it."""
    taken = socket.socket()
    # As a server does, so that Redoubt can start again right after it was stopped.
    taken.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        taken.bind((HOST, port))
    except (OSError, OverflowError):
        taken.close()
        return None
    return taken


def _port_in_use(port: int) -> str:
    """What to type is what the person typed, which can be a script (REDOUBT_STARTED_AS)."""
    started = os.environ.get("REDOUBT_STARTED_AS", "uv run redoubt web")
    for other in range(port + 1, port + 100):
        if (free := _take(other)) is not None:
            free.close()
            return (
                f"port {port} is in use. Redoubt may be running already: look for the terminal"
                f" where you started it. To start this one beside it: {started} --port {other}"
            )
    return f"port {port} is in use, and so are those after it. Pick another with --port"


def run(args: argparse.Namespace) -> int:
    # Before anything is printed: a link to somebody else's program would not work.
    taken = _take(args.port)
    if taken is None:
        print(f"error: {_port_in_use(args.port)}", file=sys.stderr)
        return 1
    with taken:
        return _run(args, taken)


def _serve(app: object, taken: socket.socket) -> bool:
    """Until it is stopped. False if it never started."""
    # Imported here: only this command needs the web server, and the others should start fast.
    import uvicorn

    # proxy_headers would let a request claim another address. The access log would put ids from
    # URLs in the terminal.
    config = uvicorn.Config(
        app,  # pyright: ignore[reportArgumentType]
        log_level="warning",
        access_log=False,
        proxy_headers=False,
        server_header=False,
    )
    server = uvicorn.Server(config)
    with contextlib.suppress(KeyboardInterrupt):
        server.run(sockets=[taken])
    return server.started


def _parts_of(
    packs: Sequence[PackDb],
) -> tuple[Registry, PackSurface | None, MemorySetup, Purpose | None]:
    """What the installed apps give the page: their proposals, the one with screens, memory, and
    what the one with screens answers."""
    registry, memory, purpose = Registry(), MemorySetup(), None
    surfaces: list[PackSurface] = []
    for pack in packs:
        if pack.build is not None:
            spec = pack.build()
            registry.add_pack(spec)
            if spec.memory_types:
                memory = memory_setup(spec)
            if spec.surface is not None:
                surfaces.append(spec.surface)
                purpose = spec.purpose
    if len(surfaces) > 1:
        raise RegistryError("the web UI shows one pack, and several offer screens")
    return registry, surfaces[0] if surfaces else None, memory, purpose


def _run(args: argparse.Namespace, taken: socket.socket) -> int:
    from redoubt.api.app import Services, create_app
    from redoubt.api.static import load_static

    try:
        settings = load_settings()
        with command_connection("web", trace_dir(), saves=False):
            pass  # say so now, rather than on the first click
        packs = discover_packs()
        require_sound_database("web", trace_dir(), packs)
        erase_expired(settings, trace_dir())
        registry, offered, memory, purpose = _parts_of(packs)
        surface = PackSurface() if offered is None else offered
        key = load_or_create_key()
        models = Models(read_choice())
    except (AuditError, SettingsError, RegistryError, psycopg.Error, ValueError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    def asker() -> tuple[AgentSpec, Reader]:
        agent, _ = choose_agent(packs, None)
        if agent.reader is None:
            raise RegistryError(f"agent {agent.name} has no reader")
        return agent, agent.reader

    def shown() -> PackSpec | None:
        """Built again each time: the pack reads the names in the data when it is built."""
        for pack in packs:
            if pack.build is not None:
                spec = pack.build()
                if spec.surface is not None:
                    return spec
        return None

    def screens() -> tuple[str, Sequence[Screen]]:
        spec = shown()
        if spec is None or spec.surface is None:
            return "", ()
        return spec.name, spec.surface.every_screen()

    def asked_for() -> PackSpec:
        spec = shown()
        if spec is None:
            raise RegistryError("no pack offers screens")
        return spec

    static = load_static(STATIC, surface.theme) if STATIC.is_dir() else {}
    if "/" not in static:
        print(_no_page(), file=sys.stderr)
        return 1
    no_app = None
    if offered is None:
        no_app = "The installed app has no screens." if packs else "No app is installed."
    app = create_app(
        Services(
            settings=settings,
            kinds=registry.proposal_kinds,
            surface=surface,
            asker=asker,
            trace_root=trace_dir(),
            master_key=key,
            port=args.port,
            static=static,
            memory=memory,
            screens=screens,
            tests=results_dir(),
            local=models,
            pack=asked_for,
            purpose=purpose,
            no_app=no_app,
            folder=files_dir(),
        )
    )
    _erase_every_hour(settings)
    _say_how(app, models.about(), models.missing(), no_app)
    if args.opens and sys.platform == "darwin":
        _open_when_ready(app.link, args.port)
    return 0 if _serve(app, taken) else 1


def _say_how(app: "Guard", model: str, missing: str | None, no_app: str | None) -> None:
    print(f"Open Redoubt with this link:  {app.link}")
    print("It is new each time, and keeps other accounts on this computer out. Don't share it.")
    if no_app is not None:
        print(f"{no_app} The page opens, with nothing to import or ask about.")
    if missing is None:
        print(f"The model is {model}.")
    else:  # to name it alone would sound as if it answers
        print(f"No model answers now: {missing}. Settings, under Model, says how to get one.")
    print("Ctrl-C stops Redoubt.")
    print(f"Refused and failed requests are in: redoubt trace {app.log_id}  (once there are any)")
    print("The profile switcher says who you are. It is not a login.")
    said = _sweep()
    if said is not None:
        print(f"\n{said}")
