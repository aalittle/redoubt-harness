"""The same fixtures as the harness's tests have, with the sample app in place of the garden."""

from collections.abc import Iterator
from importlib.metadata import EntryPoint
from pathlib import Path

import pytest
from databases import template_database
from home_maintenance.pack import DB, build_pack
from home_world import Home, today
from web_world import World

from redoubt.db.bootstrap import APP_ROLE
from redoubt.db.packs import ENTRY_POINT_GROUP, PackDb
from redoubt.db.settings import DbSettings


@pytest.fixture(autouse=True)
def installed_app(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only the sample app is installed."""
    parts = {
        ENTRY_POINT_GROUP: [
            EntryPoint("home_maintenance", "home_maintenance.pack:DB", ENTRY_POINT_GROUP)
        ],
        "redoubt.commands": [
            EntryPoint("house", "home_maintenance.command:configure", "redoubt.commands")
        ],
    }
    for user in ("redoubt.cli", "redoubt.db.packs"):
        monkeypatch.setattr(f"{user}.entry_points", lambda *, group: parts.get(group, []))


@pytest.fixture(scope="session")
def packs() -> list[PackDb]:
    return [DB]


@pytest.fixture(scope="session")
def template(base_settings: DbSettings, packs: list[PackDb]) -> Iterator[str]:
    with template_database(base_settings, packs) as name:
        yield name


@pytest.fixture
def home(built_settings: DbSettings, tmp_path: Path) -> Iterator[Home]:
    with built_settings.connect(APP_ROLE, autocommit=True) as conn:
        yield Home(built_settings, conn, tmp_path / "traces")


@pytest.fixture
def web(home: Home, tmp_path: Path) -> World:
    home.load()
    return World(home.settings, home.conn, tmp_path, lambda settings: build_pack(settings, today))
