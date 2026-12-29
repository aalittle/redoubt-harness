"""Old traces are deleted, nothing else is, and never the first ones unasked."""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from redoubt import retention
from redoubt.api import command as web
from redoubt.cli import main
from redoubt.retention import SETTING, RetentionError, delete_old, read_setting, sweep
from redoubt.trace import ErrorEvent, Notice, TraceError, TraceWriter, read_trace, trace_path


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "traces"
    monkeypatch.setenv("REDOUBT_TRACE_DIR", str(folder))
    return folder


def make(root: Path, age: int, written: int | None = None, name: str | None = None) -> Path:
    """A trace from `age` days ago, last written to `written` days ago."""
    now = datetime.now(UTC)
    run = uuid4()
    path = trace_path(root, run, (now - timedelta(days=age)).date())
    path = path if name is None else path.with_name(name)
    with TraceWriter(path, run) as trace:
        trace.emit(Notice, text="PRIVATE")
    then = (now - timedelta(days=age if written is None else written)).timestamp()
    os.utime(path, (then, then))
    return path


def traces(root: Path) -> list[Path]:
    return sorted(root.glob("*/*.jsonl"))


def test_the_first_ones_wait_for_a_yes(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    old, new = make(root, 31), make(root, 30)
    for _ in range(2):  # not on the second start either
        said = sweep(root)
        assert said is not None and "1 trace" in said and "Nothing was deleted" in said
        assert "redoubt traces --delete-old" in said
    assert main(["traces"]) == 0
    assert "Nothing was deleted" in capsys.readouterr().out
    assert old.exists() and new.exists()

    assert main(["traces", "--delete-old"]) == 0
    assert "Deleted 1 trace." in capsys.readouterr().out
    assert not old.parent.exists() and new.exists()
    # That yes holds for later ones.
    later = make(root, 40)
    assert sweep(root) == "Deleted 1 trace older than 30 days."
    assert not later.exists() and new.exists()


def test_with_nothing_old_it_starts_and_says_so_once(root: Path) -> None:
    make(root, 3)
    said = sweep(root)
    assert said is not None and "30 days" in said and "--keep" in said
    assert sweep(root) is None
    old = make(root, 31)
    sweep(root)
    assert not old.exists()


def test_each_deletion_is_traced_without_what_the_traces_said(root: Path) -> None:
    make(root, 31)
    make(root, 50)
    assert delete_old(root, 30) == 2
    (left,) = traces(root)
    (event,) = read_trace(left)
    assert isinstance(event, Notice)
    assert "2 traces" in event.text and "PRIVATE" not in event.text


def test_no_trace_means_no_deletion(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    old = make(root, 31)

    def full(*_: object) -> None:
        raise TraceError(28, "No space left on device")

    monkeypatch.setattr(retention, "TraceWriter", full)
    with pytest.raises(TraceError):
        delete_old(root, 30)
    assert old.exists()


def test_only_redoubts_own_files_go(root: Path, tmp_path: Path) -> None:
    old = make(root, 60)
    approval = make(root, 60, name=f"approval-{uuid4()}-0123456789ab.jsonl")
    day = old.parent
    outside = tmp_path / "outside"
    outside.mkdir()
    keep = [
        day / "notes.txt",
        day / "budget.jsonl",
        day / f"{uuid4()}.jsonl.bak",
        outside / f"{uuid4()}.jsonl",
        root / f"{uuid4()}.jsonl",
        root / "20200101" / f"{uuid4()}.jsonl",
        root / "2020-01-01-copy" / f"{uuid4()}.jsonl",
        day / "2020-01-01" / f"{uuid4()}.jsonl",
    ]
    for path in keep:
        path.parent.mkdir(exist_ok=True)
        path.write_text("mine")
        os.utime(path, (0, 0))
    (root / "2020-01-02").symlink_to(outside)
    link = day / f"{uuid4()}.jsonl"
    link.symlink_to(keep[3])
    assert delete_old(root, 30) == 2
    assert not old.exists() and not approval.exists()
    assert all(path.read_text() == "mine" for path in keep) and link.is_symlink()


def test_a_file_still_written_to_stays(root: Path) -> None:
    """A server that started 40 days ago writes to that day's file."""
    busy = make(root, 40, written=1)
    assert delete_old(root, 30) == 0 and busy.exists()


def test_a_shorter_time_waits_for_a_yes_again(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sweep(root)
    assert read_setting(root).agreed
    recent = make(root, 10)
    assert main(["traces", "--keep", "7"]) == 0
    assert "Nothing was deleted" in capsys.readouterr().out
    sweep(root)
    assert recent.exists()
    assert main(["traces", "--keep", "90"]) == 0
    older = make(root, 80)
    sweep(root)
    assert older.exists() and (read_setting(root).days, read_setting(root).agreed) == (90, True)


@pytest.mark.parametrize("text", ["", "{", '{"days": 0, "agreed": true}', '{"days": "1"}', "[]"])
def test_a_damaged_setting_deletes_nothing(root: Path, text: str) -> None:
    old = make(root, 400)
    (root / SETTING).write_text(text)
    with pytest.raises(RetentionError, match="no trace was deleted"):
        sweep(root)
    # The server starts all the same, says so, and leaves it in a trace.
    said = web._sweep()  # pyright: ignore[reportPrivateUsage]
    assert said is not None and "not deleted" in said
    assert old.exists()
    events = [event for path in traces(root) for event in read_trace(path)]
    assert any(isinstance(event, ErrorEvent) for event in events)


@pytest.mark.parametrize("days", ["0", "-1", "x", "99999999", "1.5", ""])
def test_a_time_that_makes_no_sense_is_refused(root: Path, days: str) -> None:
    with pytest.raises(SystemExit):
        main(["traces", f"--keep={days}"])
    assert not (root / SETTING).exists()
