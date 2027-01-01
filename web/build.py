"""Build the web UI into the harness package, where `redoubt web` serves it from.

Uses the Node that `pyright[nodejs]` already installs into the Python environment, so there is
nothing else to install. Needs the network the first time, to download the pinned packages.

    uv run python web/build.py [--maps]

--maps also writes web/maps/, which says what line of web/src each part of the page is from.
The count of the lines that the tests run needs it (ADR 0181). It is not in the page or the package.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import nodejs_wheel

WEB = Path(__file__).resolve().parent
PAGE = WEB.parent / "src" / "redoubt" / "api" / "page"  # gitignored; pyproject.toml packages it
MAPS = WEB / "maps"
NODE_HOME = Path(nodejs_wheel.__file__).parent
NODE = NODE_HOME / "bin" / "node"
# The wheel's `bin/npm` is a copy of a link and can't find its own files, so call the real script.
NPM = NODE_HOME / "lib" / "node_modules" / "npm" / "bin" / "npm-cli.js"


def main() -> int:
    env = {
        **os.environ,
        "PATH": f"{NODE.parent}{os.pathsep}{os.environ['PATH']}",
        "NEXT_TELEMETRY_DISABLED": "1",
        "REDOUBT_MAPS": "1" if "--maps" in sys.argv[1:] else "",
    }
    # `ci` installs exactly what package-lock.json says. No package may run its own install script.
    install = [str(NPM), "ci", "--ignore-scripts", "--no-audit", "--no-fund"]
    build = [str(WEB / "node_modules" / "next" / "dist" / "bin" / "next"), "build"]
    for name, command in (("npm ci", install), ("next build", build)):
        done = subprocess.run([str(NODE), *command], cwd=WEB, env=env, check=False)
        if done.returncode != 0:
            print(f"error: {name} failed", file=sys.stderr)
            return done.returncode
    shutil.rmtree(PAGE, ignore_errors=True)
    shutil.move(WEB / "out", PAGE)
    shutil.rmtree(MAPS, ignore_errors=True)
    for file in [*PAGE.rglob("*.map")]:
        MAPS.mkdir(exist_ok=True)
        file.replace(MAPS / file.name)
    print("Built. Start it with: uv run redoubt web")
    return 0


if __name__ == "__main__":
    sys.exit(main())
