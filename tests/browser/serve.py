"""`redoubt web`, as a person starts it, with the named apps and on a day that never changes.

    python tests/browser/serve.py home_maintenance,garden --port 8400

The made-up house is as it is on that day, so on another day the same page would say something else.
"""

import sys
from dataclasses import replace
from importlib.metadata import EntryPoint
from pathlib import Path
from unittest.mock import patch

TESTS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(TESTS), str(TESTS / "home_maintenance")]

from home_maintenance import pack as home  # noqa: E402
from home_world import today  # noqa: E402

from redoubt import cli  # noqa: E402
from redoubt.db import packs  # noqa: E402

APPS = {
    "home_maintenance": EntryPoint(
        "home_maintenance", "home_maintenance.pack:DB", packs.ENTRY_POINT_GROUP
    ),
    "garden": EntryPoint("garden", "garden.pack:DB", packs.ENTRY_POINT_GROUP),
}

if __name__ == "__main__":
    named, *rest = sys.argv[1:]
    installed = [APPS[name] for name in named.split(",")]
    home.DB = replace(home.DB, build=lambda: home.build_pack(today=today))
    for user in (cli, packs):
        patch.object(
            user,
            "entry_points",
            lambda *, group: installed if group == packs.ENTRY_POINT_GROUP else [],
        ).start()
    sys.exit(cli.main(["web", *rest]))
