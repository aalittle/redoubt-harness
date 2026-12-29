"""Deleting old traces (ADR 0084).

A trace holds questions and proposed changes, so it doesn't stay for ever. Nothing that was there
before the person knew of the limit is deleted until they say so: see `sweep`.
"""

import argparse
import contextlib
import os
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from redoubt.ask import trace_dir
from redoubt.trace import ErrorEvent, Notice, TraceWriter, trace_path

KEEP_DAYS = 30
MAX_DAYS = 36_500
SETTING = "retention.json"  # beside the days' folders, so a second trace folder has its own
_UUID = r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"
_NAME = re.compile(rf"(?:approval-{_UUID}-[0-9a-f]{{12}}|{_UUID})\.jsonl")


class RetentionError(Exception):
    """In words for the person."""


class Setting(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    days: int = Field(default=KEEP_DAYS, ge=1, le=MAX_DAYS)
    agreed: bool = False  # may old traces be deleted without asking?


@dataclass(frozen=True)
class OldTrace:
    day: date
    path: Path
    size: int


def read_setting(root: Path) -> Setting:
    path = root / SETTING
    try:
        return Setting.model_validate_json(path.read_bytes())
    except FileNotFoundError:
        return Setting()
    except (OSError, ValidationError) as error:
        raise RetentionError(
            f"could not read {path}, so no trace was deleted."
            " Set it again with: uv run redoubt traces --keep 30"
        ) from error


def _write_setting(root: Path, setting: Setting) -> None:
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    fresh = root / f".{SETTING}.{uuid4().hex}"
    fresh.write_text(setting.model_dump_json() + "\n")
    fresh.replace(root / SETTING)  # whole or not at all


def old_traces(root: Path, days: int) -> list[OldTrace]:
    """Every trace from more than `days` days ago, oldest first. Only what Redoubt itself would
    have put there: a real folder named as a day, and in it a real file named as a trace."""
    now = datetime.now(UTC)
    first_kept = now.date() - timedelta(days=days)
    found: list[OldTrace] = []
    try:
        folders = sorted(os.scandir(root), key=lambda entry: entry.name)
    except FileNotFoundError:
        return []
    for folder in folders:
        day = _day(folder.name)
        if day is None or day >= first_kept or not folder.is_dir(follow_symlinks=False):
            continue
        for entry in sorted(os.scandir(folder.path), key=lambda entry: entry.name):
            if _NAME.fullmatch(entry.name) is None or not entry.is_file(follow_symlinks=False):
                continue
            facts = entry.stat(follow_symlinks=False)
            # A server that has run for weeks still writes to the file of the day it started.
            if datetime.fromtimestamp(facts.st_mtime, UTC).date() < first_kept:
                found.append(OldTrace(day, Path(entry.path), facts.st_size))
    return found


def _day(name: str) -> date | None:
    try:
        day = date.fromisoformat(name)
    except ValueError:
        return None
    return day if day.isoformat() == name else None  # 20261101 is a date too, but not our folder


def delete_old(root: Path, days: int) -> int:
    """Delete them, and trace that. Returns how many."""
    old = old_traces(root, days)
    if not old:
        return 0
    trace_id = uuid4()
    # Opened first: if it can't be traced, it doesn't happen.
    with TraceWriter(trace_path(root, trace_id, datetime.now(UTC).date()), trace_id) as trace:
        trace.emit(Notice, text=f"deleting {_summary(old)}: older than {days} days")
        failed = 0
        for item in old:
            try:
                item.path.unlink(missing_ok=True)
            except OSError:
                failed += 1
        for folder in {item.path.parent for item in old}:
            # It stays if something else is in it, which is not ours to delete.
            with contextlib.suppress(OSError):
                folder.rmdir()
        if failed:
            message = f"{failed} of {len(old)} old traces could not be deleted"
            trace.emit(ErrorEvent, where="trace retention", message=message, recoverable=True)
            raise RetentionError(f"{message}. Look at who owns the files in {root}.")
    return len(old)


def sweep(root: Path) -> str | None:
    """What `redoubt web` does when it starts and every hour. Returns what to tell the person.

    With old traces there and no yes from the person, it deletes nothing and says how to agree.
    With none there, there is nothing to lose by starting, so it says so once and starts.
    """
    setting = read_setting(root)
    if setting.agreed:
        count = delete_old(root, setting.days)
        return f"Deleted {_files(count)} older than {setting.days} days." if count else None
    old = old_traces(root, setting.days)
    if old:
        return (
            f"{_summary(old).capitalize()}: older than {setting.days} days. Nothing was deleted.\n"
            "See them with: uv run redoubt traces\n"
            "Delete them, and later ones as they get old: uv run redoubt traces --delete-old"
        )
    _write_setting(root, setting.model_copy(update={"agreed": True}))
    return (
        f"From now on, Redoubt deletes a trace {setting.days} days after it was made."
        " To keep them longer: uv run redoubt traces --keep 90"
    )


def _files(count: int) -> str:
    return "1 trace" if count == 1 else f"{count} traces"


def _summary(old: Sequence[OldTrace]) -> str:
    first, last = old[0].day, old[-1].day
    when = f"from {first}" if first == last else f"from {first} to {last}"
    size = sum(item.size for item in old) / 1_000_000
    return f"{_files(len(old))} {when} ({size:.1f} MB)"


def _days(text: str) -> int:
    if not text.isascii() or not text.isdigit() or not 1 <= int(text[:6]) <= MAX_DAYS:
        raise argparse.ArgumentTypeError(f"a whole number of days from 1 to {MAX_DAYS}")
    return int(text)


def configure(parser: argparse.ArgumentParser) -> None:
    parser.description = "See which traces are old, and choose how long they are kept."
    parser.add_argument("--keep", type=_days, metavar="DAYS", help="how many days to keep a trace")
    parser.add_argument(
        "--delete-old",
        action="store_true",
        help="delete the old ones now, and later ones as they get old",
    )
    parser.set_defaults(handler=run)


def run(args: argparse.Namespace) -> int:
    root = trace_dir()
    try:
        return _run(root, args.keep, args.delete_old)
    except (RetentionError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


def _run(root: Path, keep: int | None, delete: bool) -> int:
    setting = Setting(days=keep) if keep is not None else read_setting(root)
    old = old_traces(root, setting.days)
    if delete:
        count = delete_old(root, setting.days)
        setting = setting.model_copy(update={"agreed": True})
        _write_setting(root, setting)
        print(f"Deleted {_files(count)}.")
        old = []
    elif keep is not None:
        # A shorter time can make traces old that were not. Those wait for a yes, as at first.
        setting = setting.model_copy(update={"agreed": not old})
        _write_setting(root, setting)
    print(f"Traces are in {root}. Each is kept for {setting.days} days.")
    for day in sorted({item.day for item in old}):
        print(f"  {_summary([item for item in old if item.day == day])}")
    if old and setting.agreed:
        print(f"{_files(len(old))} will be deleted while `redoubt web` runs.")
    elif old:
        print(f"{_summary(old).capitalize()} in all. Nothing was deleted.")
        print("Delete them, and later ones as they get old: uv run redoubt traces --delete-old")
    elif setting.agreed:
        print("None is older. Later ones are deleted as they get old, while `redoubt web` runs.")
    else:
        print("None is older.")
    return 0
