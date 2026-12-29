"""`redoubt model`: see or choose which model on this computer answers."""

import argparse
import sys

from redoubt.ask import one_line, trace_dir
from redoubt.db.settings import SettingsError
from redoubt.providers.base import ProviderError
from redoubt.providers.built_in import BUILT_IN, DEFAULT, BuiltIn
from redoubt.providers.choice import Choice, Ours, local_model, make_choice
from redoubt.providers.local_server import (
    DEFAULT_PORT,
    LocalServerProvider,
    model_name,
    named_as_cloud,
    port_number,
)
from redoubt.review import Commands
from redoubt.trace import TraceError

LISTED = 30
WHAT_IT_GETS = (
    "That program now gets what Redoubt asks a model: your questions, and names, notes and rows"
    " from your data.\nRedoubt sends it only to this computer. It can't see whether the program"
    " keeps a log or passes it on,\nso turn off any cloud or remote feature it has, such as LM"
    " Studio's LM Link."
)


def add_model_commands(commands: Commands) -> None:
    model = commands.add_parser("model", help="see or choose which model on this computer answers")
    model.set_defaults(handler=run_model, action="status")
    actions = model.add_subparsers(dest="action")
    actions.add_parser("status", help="which model answers now")
    offered = actions.add_parser("list", help="the models to choose from")
    use = actions.add_parser("use", help="ask this model")
    use.add_argument("name", type=model_name)
    for parser in (offered, use):
        parser.add_argument(
            "--port",
            type=port_number,
            help="for a model that another program runs: where that program listens on this"
            f" computer (default {DEFAULT_PORT}, LM Studio's)",
        )
    actions.add_parser("reset", help="go back to a model that Redoubt runs itself")


def run_model(args: argparse.Namespace) -> int:
    try:
        if args.action == "list":
            return _list(args.port)
        if args.action == "use":
            return _use(args.name, args.port)
        if args.action == "reset":
            return _reset()
        model = local_model()
        print(f"The model is {model.about}.")
        why = model.missing()
        if why is not None:
            print(f"It can't be asked now: {why}. {model.fix}")
        return 0
    except (ProviderError, SettingsError, TraceError, OSError) as error:
        print(f"error: {one_line(str(error))}", file=sys.stderr)
        return 1


def _reset() -> int:
    """The default if it is here, or else one that is: a model that is missing can't answer."""
    here = [one for one in (DEFAULT, *BUILT_IN.values()) if one.downloaded]
    if not here:
        print(
            "error: no model of Redoubt's own is on this computer. To get one: scripts/prepare.sh"
            f" {next(iter(BUILT_IN))}",
            file=sys.stderr,
        )
        return 1
    if here[0] is not DEFAULT:
        return _use_ours(here[0])
    make_choice(None, trace_dir(), f"the model is {DEFAULT.label}")
    print(f"{DEFAULT.label} answers again. Restart `redoubt web` if it is running.")
    return 0


def _offered(port: int) -> list[str]:
    names = LocalServerProvider("any", port).models()
    return [name for name in names if not named_as_cloud(name)]


def _list(port: int | None) -> int:
    if port is None:
        print("Redoubt runs these itself:")
        for one in BUILT_IN.values():
            there = "" if one.downloaded else f" Not here yet: scripts/prepare.sh {one.id}"
            print(f"  {one.id}  {one.label}. {one.licence}{there}")
        print("For the models of another program, add its port: --port 1234 is LM Studio's.")
        return 0
    names = _offered(port)
    if not names:
        print(f"The program on port {port} offers no model that runs on this computer.")
    for name in names:
        print(name)
    return 0


def _use(name: str, port: int | None) -> int:
    ours = next((one for one in BUILT_IN.values() if one.id == name), None)
    if ours is not None and port is None:  # with a port, it is another program's model
        return _use_ours(ours)
    port = DEFAULT_PORT if port is None else port
    names = _offered(port)
    if name not in names:
        # Ollama lists `x` as `x:latest`.
        full = f"{name}:latest"
        if full not in names:
            shown = ", ".join(names[:LISTED]) or "none"
            print(
                f"error: the program on port {port} has no model named {name}. It has: {shown}",
                file=sys.stderr,
            )
            return 1
        name = full
    LocalServerProvider(name, port).refuse_a_cloud_model()
    make_choice(
        Choice(model=name, port=port),
        trace_dir(),
        f"the model is {name}, from the program on port {port}",
    )
    print(f"{name} answers from now on. Restart `redoubt web` if it is running.")
    print(WHAT_IT_GETS)
    print("Its answers have not been measured. To do that: uv run redoubt evals")
    return 0


def _use_ours(model: BuiltIn) -> int:
    if not model.downloaded:
        print(
            f"error: {model.label} is not on this computer. To get it: scripts/prepare.sh"
            f" {model.id}",
            file=sys.stderr,
        )
        return 1
    make_choice(Ours(built_in=model.id), trace_dir(), f"the model is {model.label}")
    print(f"{model.label} answers from now on. Restart `redoubt web` if it is running.")
    print(model.licence)
    return 0
