"""Build the spike's Mac app: Python, Redoubt, Postgres and MLX in one folder, signed.

    uv run python scripts/mac_app/build.py OUT [--postgres-only]
    uv run python scripts/mac_app/build.py --sign APP [ENTITLEMENT...]

OUT is a folder that does not exist yet. It gets Redoubt.app, and what was downloaded. Only for a
Mac with Apple Silicon and Xcode's command line tools. The signature names nobody ("ad hoc"), so
another Mac will not open the app without a warning. See docs/spikes/mac-app.md.
"""

import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
JAR = (
    "https://repo1.maven.org/maven2/io/zonky/test/postgres/embedded-postgres-binaries-darwin-arm64v8"
    "/16.16.0/embedded-postgres-binaries-darwin-arm64v8-16.16.0.jar"
)
JAR_SHA256 = "f8c8cbd962a25a15e918fe094813a9ad48e6c99e0c9e93a1cf98b986cb840dd7"
# What a server with Redoubt's tables loads by itself, not by linking to it.
LOADED = ("dict_snowball.dylib", "plpgsql.dylib", "*_and_*.dylib")  # the last are text encodings
MAGIC = (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")  # one kind of processor, or several


def call(*args: str | Path, env: dict[str, str] | None = None) -> str:
    done = subprocess.run([str(one) for one in args], capture_output=True, text=True, env=env)
    if done.returncode != 0:
        raise SystemExit(f"{' '.join(map(str, args))[:300]}\n{done.stdout}{done.stderr}")
    return done.stdout


def size(folder: Path) -> int:
    files = (one for one in folder.rglob("*") if one.is_file() and not one.is_symlink())
    return round(sum(one.stat().st_size for one in files) / 1_000_000)


def postgres(scratch: Path, into: Path, also: tuple[str, ...] = ()) -> None:
    """zonky's Postgres, cut to the files that Redoubt needs and to Apple Silicon."""
    jar = scratch / "postgres.jar"
    urllib.request.urlretrieve(JAR, jar)
    with jar.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != JAR_SHA256:
            raise SystemExit("the Postgres download is not the one that was looked at")
    whole = scratch / "postgres"
    with zipfile.ZipFile(jar) as packed:
        packed.extract("postgres-darwin-arm_64.txz", scratch)
    with tarfile.open(scratch / "postgres-darwin-arm_64.txz") as archive:
        archive.extractall(whole, filter="data")
    wanted = [whole / "bin" / name for name in ("postgres", "initdb", "pg_ctl")]
    for name in (*LOADED, *also):
        wanted += sorted((whole / "lib" / "postgresql").glob(name))
    for one in wanted:  # it grows while this looks at each
        for line in call("/usr/bin/otool", "-arch", "arm64", "-L", one).splitlines()[1:]:
            named = whole / "lib" / Path(line.split()[0]).name
            if not line.strip().startswith(("/usr/lib", "/System")) and named not in wanted:
                wanted.append(named)
    for one in wanted:
        target = into / one.relative_to(whole)
        target.parent.mkdir(parents=True, exist_ok=True)
        call("/usr/bin/lipo", one.resolve(), "-thin", "arm64", "-output", target)
    shutil.copytree(whole / "share", into / "share", symlinks=True)
    print(f"Postgres: {len(wanted)} files, {size(whole)} MB cut to {size(into)} MB")


def packages(scratch: Path, into: Path) -> None:
    """The harness from its own wheel, and the locked versions of what it needs."""
    env = {name: value for name, value in os.environ.items() if name != "VIRTUAL_ENV"}
    for name in ("redoubt-harness", "redoubt-home-maintenance"):
        call("uv", "build", "--project", ROOT, "--package", name, "--wheel", "--out-dir", scratch)
    locked = scratch / "requirements.txt"
    export = ("uv", "export", "--project", ROOT, "--locked", "--no-dev", "--no-emit-workspace")
    call(*export, "--package", "redoubt-harness", "--output-file", locked, env=env)
    [wheel] = scratch.glob("redoubt_harness-*.whl")
    call("uv", "pip", "install", "--target", into, "-r", locked, wheel, env=env)


def sign(app: Path, allowed: list[str]) -> None:
    """Every program and library, the inner ones first, under the hardened runtime. `allowed` are
    the things that it lets this app do all the same."""
    entitlements = app.parent / "entitlements.plist"
    wanted = {f"com.apple.security.cs.{name}": True for name in allowed}
    entitlements.write_bytes(plistlib.dumps(wanted))
    found: list[Path] = []
    for one in sorted(app.rglob("*"), key=lambda path: -len(path.parts)):
        if one.is_file() and not one.is_symlink():
            with one.open("rb") as file:
                if file.read(4) in MAGIC:
                    found.append(one)
    how = ["/usr/bin/codesign", "--force", "--sign", "-", "--options", "runtime"]
    for start in range(0, len(found), 100):
        call(*how, "--entitlements", entitlements, *found[start : start + 100])
    call(*how, "--entitlements", entitlements, app)
    call("/usr/bin/codesign", "--verify", "--deep", "--strict", app)
    print(f"signed {len(found)} files, allowing {allowed}")


def main() -> None:
    if sys.argv[1] == "--sign":
        sign(Path(sys.argv[2]).resolve(), sys.argv[3:])
        return
    out = Path(sys.argv[1]).resolve()
    scratch = out / "scratch"
    scratch.mkdir(parents=True)
    if "--postgres-only" in sys.argv:
        # A test puts this extension in to see that the audit finds it. The app doesn't have it.
        postgres(scratch, out / "postgres", also=("dblink.dylib",))
        return
    app = out / "Redoubt.app"
    resources = app / "Contents" / "Resources"
    (app / "Contents" / "MacOS").mkdir(parents=True)
    resources.mkdir()
    postgres(scratch, resources / "postgres")
    # uv's own build of Python can be moved: it finds its files from where it is.
    python = Path(sys.base_prefix).resolve()
    shutil.copytree(python, resources / "python", symlinks=True)
    packages(scratch, resources / "packages")
    (resources / "apps").mkdir()
    for wheel in scratch.glob("redoubt_home_maintenance-*.whl"):
        shutil.copy(wheel, resources / "apps")
    shutil.copy(HERE / "main.py", resources)
    program = app / "Contents" / "MacOS" / "Redoubt"
    call("/usr/bin/clang", "-Wall", "-Werror", "-arch", "arm64", "-o", program, HERE / "launcher.c")
    about = {
        "CFBundleIdentifier": "local.redoubt.spike",
        "CFBundleName": "Redoubt",
        "CFBundleExecutable": "Redoubt",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "0.0.1",
        "LSMinimumSystemVersion": "14.0",
        "LSUIElement": True,
    }
    (app / "Contents" / "Info.plist").write_bytes(plistlib.dumps(about))
    parts = {one.name: size(one) for one in resources.iterdir() if one.is_dir()}
    print(f"Sizes in MB: {json.dumps(parts)}. The app: {size(app)}")


if __name__ == "__main__":
    main()
