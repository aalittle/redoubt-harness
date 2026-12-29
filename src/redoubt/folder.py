"""The folder that a person saves their files in, for the page to offer (ADR 0138).

It is only read. Nothing here changes, moves or deletes a file, and a file is known by what it
holds, never by a name or a path that the page sends.
"""

import hashlib
import os
import stat
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

NAME = "Redoubt files"
MOST_BYTES = 20 * 1024 * 1024
MOST_FILES = 500  # read at one time, the newest first


class FolderError(Exception):
    """In words for the person."""


@dataclass(frozen=True)
class FileThere:
    name: str
    data: bytes = field(default=b"", repr=False)
    problem: str = ""  # why it can't be read

    @property
    def id(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


@dataclass(frozen=True)
class InFolder:
    files: Sequence[FileThere]  # the newest first, each content once
    others: int = 0  # files with another ending
    left: int = 0  # files past the most that are read


def files_dir() -> Path:
    named = os.environ.get("REDOUBT_FILES_DIR")
    return Path(named).expanduser() if named else Path.home() / NAME


def make(folder: Path) -> None:
    """Closed to other accounts on this computer, because what goes in it is private."""
    try:
        folder.mkdir(mode=0o700, exist_ok=True)
    except OSError as error:
        raise FolderError(f"the folder could not be made: {error.strerror}") from None


def read_folder(folder: Path, endings: Sequence[str]) -> InFolder | None:
    """What is in it, or None if there is no such folder. A link, a folder in it, and a hidden file
    are passed over."""
    found: list[tuple[float, str]] = []
    others = 0
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.name.startswith(".") or not entry.is_file(follow_symlinks=False):
                    continue
                if not entry.name.lower().endswith(tuple(endings)):
                    others += 1
                    continue
                found.append((entry.stat(follow_symlinks=False).st_mtime, entry.name))
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as error:
        raise FolderError(f"the folder can't be read: {error.strerror}") from None
    found.sort(key=lambda one: (-one[0], one[1]))
    files: list[FileThere] = []
    seen: set[str] = set()
    for _, name in found[:MOST_FILES]:
        there = _read(folder / name)
        if there is None or (not there.problem and there.id in seen):
            continue
        if not there.problem:
            seen.add(there.id)
        files.append(there)
    return InFolder(files, others, max(0, len(found) - MOST_FILES))


def _read(path: Path) -> FileThere | None:
    """None if it has gone, or is no longer a plain file."""
    try:
        # Not through a link put there since the folder was listed, and never waiting for a pipe.
        handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except OSError as error:
        return FileThere(path.name, problem=f"It can't be opened: {error.strerror}.")
    try:
        with os.fdopen(handle, "rb") as file:
            if not stat.S_ISREG(os.fstat(file.fileno()).st_mode):
                return None
            data = file.read(MOST_BYTES + 1)
    except OSError as error:
        return FileThere(path.name, problem=f"It can't be read: {error.strerror}.")
    if len(data) > MOST_BYTES:
        return FileThere(path.name, problem="It is too large. The limit is 20 MB.")
    return FileThere(path.name, data)
