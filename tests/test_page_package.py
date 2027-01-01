"""The built page travels inside the harness package. See ADR 0098."""

import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ASK = """
import json
from redoubt.api import command
from redoubt.api.static import load_static
there = command.STATIC.is_dir()
print(json.dumps([str(command.STATIC), sorted(load_static(command.STATIC)) if there else [],
                  command._no_page()]))
"""


def installed(tmp_path: Path, page: bool) -> tuple[Path, list[str], str]:
    """Package a copy of the harness, unpack it somewhere else, and ask that copy for its page."""
    copy, there = tmp_path / "copy", tmp_path / "there"
    copy.mkdir()
    for name in ("pyproject.toml", "README.md", "LICENSE", ".gitignore"):
        shutil.copy(ROOT / name, copy)
    skip = shutil.ignore_patterns("__pycache__", "page")
    shutil.copytree(ROOT / "src", copy / "src", ignore=skip)
    for app in ("home_maintenance",):  # the workspace names it
        (copy / "examples" / app).mkdir(parents=True)
        shutil.copy(ROOT / "examples" / app / "pyproject.toml", copy / "examples" / app)
    if page:
        built = copy / "src" / "redoubt" / "api" / "page"
        (built / "_next").mkdir(parents=True)
        (built / "index.html").write_text("<p>hi</p>")
        (built / "_next" / "a.js").write_text("1")
    build = ["uv", "build", "--quiet", "--out-dir", str(tmp_path / "dist"), str(copy)]
    subprocess.run(build, check=True)  # the source package, and the wheel made from it
    [wheel] = (tmp_path / "dist").glob("*.whl")
    with zipfile.ZipFile(wheel) as packed:
        packed.extractall(there)
    return ask(there, tmp_path)


def ask(there: Path, cwd: Path) -> tuple[Path, list[str], str]:
    """Ask the harness in this folder, whichever one is installed."""
    done = subprocess.run(
        [sys.executable, "-c", ASK],
        cwd=cwd,
        env={**os.environ, "PYTHONPATH": str(there)},
        capture_output=True,
        text=True,
        check=True,
    )
    static, urls, missing = json.loads(done.stdout)
    assert Path(static).is_relative_to(there)
    return Path(static), urls, missing


def test_a_package_carries_the_page(tmp_path: Path) -> None:
    _, urls, _ = installed(tmp_path, page=True)
    assert urls == ["/", "/_next/a.js", "/chat", "/chat/", "/index.html"]


def test_a_package_without_the_page_says_so(tmp_path: Path) -> None:
    _, urls, missing = installed(tmp_path, page=False)
    assert urls == []
    assert "packaged without its screens" in missing and "web/build.py" not in missing


def test_the_repository_says_how_to_build_the_page(tmp_path: Path) -> None:
    _, _, missing = ask(ROOT / "src", tmp_path)
    assert "uv run python web/build.py" in missing


def test_the_page_is_built_where_the_server_looks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.syspath_prepend(str(ROOT / "web"))
    import build  # pyright: ignore[reportMissingImports, reportUnknownVariableType]

    static, _, _ = ask(ROOT / "src", tmp_path)
    assert static == build.PAGE  # pyright: ignore[reportUnknownMemberType]
