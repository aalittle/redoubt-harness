"""An app's file: look inside it and unpack it, without running anything in it.

It is a Python wheel, which is a zip. Redoubt unpacks it itself, so it needs no package installer,
and nothing that is outside the app's own folder changes.
See docs/adr/0146-add-and-remove-an-app.md.
"""

import hashlib
import re
import shutil
import stat
import sys
import zipfile
import zlib
from dataclasses import dataclass
from importlib.machinery import PathFinder
from importlib.metadata import PathDistribution, distributions
from pathlib import Path, PurePosixPath

from redoubt.apps import PACK_NAME, AppError, added_apps, apps_dir

PACKS, COMMANDS = "redoubt.packs", "redoubt.commands"
HARNESS = "redoubt-harness"
MOST_FILES = 10_000
MOST_BYTES = 200_000_000  # unpacked
MOST_PACKED = 50_000_000
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


@dataclass(frozen=True)
class AppFile:
    """What an app says about itself. Whoever made the file wrote all of it."""

    name: str  # the pack's
    package: str  # what Python imports
    version: str
    summary: str
    command: str | None
    sha256: str = ""


def installed_with_python() -> dict[str, str]:
    """The apps that are in this Python and not in a folder of `redoubt app add`: name, version."""
    return {
        entry.name: found.version
        for found in distributions(path=_without_added())
        for entry in found.entry_points
        if entry.group == PACKS
    }


def _without_added() -> list[str]:
    added = str(apps_dir())
    return [one for one in sys.path if Path(one).parent != Path(added)]


def unpack(file: Path, into: Path) -> AppFile:
    """Put what is in the file into this empty folder, and return what it says about itself."""
    if file.suffix != ".whl":
        raise AppError(f"{file.name} is not an app. An app is one file that ends in .whl")
    try:
        if file.stat().st_size > MOST_PACKED:
            raise AppError("the app is too big to be one")
        # One open file, so that what is checked, hashed and unpacked is the same.
        with file.open("rb") as opened, zipfile.ZipFile(opened) as wheel:
            entries = _checked(wheel)
            for entry in entries:
                target = into / entry.filename
                target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                # In pieces, and never more than it says. A few bytes can unpack to gigabytes.
                with wheel.open(entry) as packed, target.open("xb") as out:
                    shutil.copyfileobj(packed, out)
            opened.seek(0)
            sha256 = hashlib.file_digest(opened, "sha256").hexdigest()
    except FileNotFoundError:
        raise AppError(f"there is no file {file}") from None
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError) as error:
        raise AppError(f"{file.name} is damaged, or is not an app: {error}") from error
    except OSError as error:
        raise AppError(f"{error.filename or file}: {error.strerror or error}") from error
    return read_app(into, sha256)


def _checked(wheel: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    """Its files, if every one of them would stay inside the folder."""
    entries = [entry for entry in wheel.infolist() if not entry.is_dir()]
    if len(entries) > MOST_FILES or sum(entry.file_size for entry in entries) > MOST_BYTES:
        raise AppError("the app is too big to be one")
    # A Mac's disk takes `a` and `A` for one name.
    if len({entry.filename.casefold() for entry in entries}) != len(entries):
        raise AppError("the app has two files of one name")
    for entry in entries:
        if entry.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            raise AppError("the app is packed in a way that Redoubt doesn't read")
        path = PurePosixPath(entry.filename)
        kind = stat.S_IFMT(entry.external_attr >> 16)
        if (
            path.is_absolute()
            or len(path.parts) < 2  # nothing stands loose beside the package
            or ".." in path.parts
            or "\\" in entry.filename
            or kind not in (0, stat.S_IFREG)
        ):
            raise AppError(f"the app has a file where none may be: {entry.filename}")
    return entries


def read_app(folder: Path, sha256: str = "") -> AppFile:
    """What an unpacked app says about itself. Runs nothing of it."""
    try:
        return _read(folder, sha256)
    except (AttributeError, KeyError, OSError, ValueError) as error:  # from Python's own reader
        raise AppError("this is not an app for Redoubt: what it says can't be read") from error


def _read(folder: Path, sha256: str) -> AppFile:
    # The Mac's Finder leaves files such as .DS_Store.
    names = sorted(one.name for one in folder.iterdir() if not one.name.startswith("."))
    about = [name for name in names if name.endswith(".dist-info")]
    packages = [name for name in names if name not in about and name != "__pycache__"]
    if len(about) != 1 or len(packages) != 1 or not packages[0].isidentifier():
        raise AppError("this is not an app for Redoubt: it needs one package, and one only")
    [package] = packages
    found = PathDistribution(folder / about[0])
    # A file that is missing reads as None, which the library doesn't always say.
    wheel = found.read_text("WHEEL") or ""
    if "Root-Is-Purelib: true" not in wheel:
        raise AppError("the app has parts made for one kind of computer, which can't be added")
    if found.read_text("METADATA") is None:
        raise AppError("this is not an app for Redoubt: it doesn't say what it is")
    entries = {
        group: [one for one in found.entry_points if one.group == group]
        for group in (PACKS, COMMANDS)
    }
    if len(entries[PACKS]) != 1 or len(entries[COMMANDS]) > 1:
        raise AppError("this is not an app for Redoubt: it has to name one app, and one command")
    [pack] = entries[PACKS]
    if PACK_NAME.fullmatch(pack.name) is None:
        raise AppError(f"an app can't be called {pack.name!r}")
    if any(one.module.partition(".")[0] != package for group in entries.values() for one in group):
        raise AppError("the app names parts that are not in its own package")
    if needs := _needs(found):
        raise AppError(
            f"the app needs {', '.join(needs)}, which Redoubt doesn't have. Ask whoever made it for"
            " one that brings what it needs"
        )
    metadata = found.metadata
    command = entries[COMMANDS][0].name if entries[COMMANDS] else None
    summary = metadata["Summary"] or ""
    return AppFile(pack.name, package, metadata["Version"] or "?", summary, command, sha256)


def _needs(app: PathDistribution) -> list[str]:
    """The packages it always asks for that aren't here. Not which version, and not one that it asks
    for under a condition. The harness's version is checked when the app starts (ADR 0100)."""
    here = {_plain(found.name) for found in distributions(path=_without_added())} | {HARNESS}
    asked = [text for text in app.requires or [] if ";" not in text]
    names = [found.group() for text in asked if (found := NAME.match(text.strip()))]
    return sorted({name for name in names if _plain(name) not in here})


def _plain(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def refuse_a_clash(app: AppFile) -> None:
    """Two modules of one name: Python would use whichever it finds first."""
    if app.name in installed_with_python():
        raise AppError(
            f"{app.name} is installed in this Python already. Update it the way it was installed"
        )
    taken = app.package in sys.stdlib_module_names or (
        PathFinder.find_spec(app.package, _without_added()) is not None
    )
    for name, folder in added_apps().items():
        taken = taken or (name != app.name and (folder / app.package).exists())
    if taken:
        raise AppError(f"the app's package is called {app.package}, and that name is in use")
