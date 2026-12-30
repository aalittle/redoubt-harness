"""Find installed apps, and load their parts after checking that they are made for this harness.

See docs/adr/0100-one-public-interface-for-apps.md. An app is a package in the same Python, or a
folder that `redoubt app add` made: docs/adr/0146-add-and-remove-an-app.md.
"""

import os
import re
import stat
import sys
from collections.abc import Iterable
from importlib import import_module, metadata
from importlib.metadata import EntryPoint
from pathlib import Path
from typing import Any

# The version of what `redoubt.app` offers. One more each time a change there could break an app:
# a name taken away, or one that now means or needs something else. Adding a name is no reason.
INTERFACE = 5
STATED = "REDOUBT_INTERFACE"  # the number in an app's own package that says which one it needs


class AppError(Exception):
    """An installed app can't be used with this harness. Its text is safe to show."""


PACK_NAME = re.compile(r"[a-z][a-z0-9_]{0,39}")  # it becomes the name of a role and a schema


def apps_dir() -> Path:
    """Where `redoubt app add` puts apps, one folder each. REDOUBT_APPS_DIR names another place."""
    named = os.environ.get("REDOUBT_APPS_DIR")
    return Path(named) if named else Path.home() / ".redoubt" / "apps"


def added_apps() -> dict[str, Path]:
    """The folder of each app that was added with `redoubt app add`, by its pack's name."""
    where = apps_dir()
    try:
        about = where.stat()
    except FileNotFoundError:
        return {}
    # Whatever is in here runs as this person.
    if about.st_uid != os.getuid() or stat.S_IMODE(about.st_mode) & 0o022:
        raise AppError(
            f"another account can change {where}, and what is in it runs as you. If nobody did,"
            f" run: chmod 700 {where}"
        )
    return {
        one.name: one
        for one in sorted(where.iterdir())
        if PACK_NAME.fullmatch(one.name) and one.is_dir() and not one.is_symlink()
    }


def entry_points(*, group: str) -> Iterable[EntryPoint]:
    """What every installed app says it has of this kind."""
    for folder in added_apps().values():
        if str(folder) not in sys.path:
            # Last, so that an app can't put a module in place of the harness's or Python's own.
            sys.path.append(str(folder))
    return metadata.entry_points(group=group)


def load_part(entry: EntryPoint) -> Any:
    """What the app's entry point names.

    The number is read from the app's top package, which must import nothing from the harness. An
    app for another version could otherwise fail on a name that isn't here before it is asked.
    """
    package = entry.module.partition(".")[0]
    stated: object = getattr(import_module(package), STATED, None)
    if type(stated) is not int:
        raise AppError(
            f"the app {package} doesn't say which version of Redoubt's app interface it is made"
            f" for ({STATED}). This Redoubt has version {INTERFACE}"
        )
    if stated != INTERFACE:
        older = "app" if stated < INTERFACE else "Redoubt"
        raise AppError(
            f"the app {package} is made for version {stated} of Redoubt's app interface, and this"
            f" Redoubt has version {INTERFACE}. Update the {older}"
        )
    return entry.load()
