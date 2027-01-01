"""The folder that files wait in (#454, ADR 0138): what is read of it, and who may see it."""

import base64
import hashlib
import os
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from garden.pack import build_pack
from web_world import Browser, World

from redoubt.api.app import create_app
from redoubt.db.bootstrap import APP_ROLE
from redoubt.db.settings import DbSettings
from redoubt.folder import MOST_BYTES, files_dir, make, read_folder

ENDINGS = (".csv", ".txt")


def names(folder: Path) -> list[str]:
    there = read_folder(folder, ENDINGS)
    assert there is not None
    return [one.name for one in there.files]


def test_a_folder_that_is_not_there_is_not_an_empty_one(tmp_path: Path) -> None:
    folder = tmp_path / "files"
    assert read_folder(folder, ENDINGS) is None
    make(folder)
    assert folder.stat().st_mode & 0o777 == 0o700
    there = read_folder(folder, ENDINGS)
    assert there is not None and not there.files
    make(folder)  # again is no error


def test_a_link_a_folder_a_pipe_and_a_hidden_file_are_passed_over(tmp_path: Path) -> None:
    secret = tmp_path / "secret.csv"
    secret.write_text("not for you")
    folder = tmp_path / "files"
    make(folder)
    (folder / "link.csv").symlink_to(secret)
    (folder / "inner.csv").mkdir()
    (folder / ".hidden.csv").write_text("a")
    os.mkfifo(folder / "pipe.csv")
    (folder / "photo.jpg").write_text("b")
    (folder / "REAL.CSV").write_text("c")
    assert names(folder) == ["REAL.CSV"]
    there = read_folder(folder, ENDINGS)
    assert there is not None and there.others == 1


def test_the_newest_is_first_and_a_copy_is_shown_once(tmp_path: Path) -> None:
    for name, text, at in (("old.csv", "a", 1), ("new.csv", "b", 3), ("new (1).csv", "b", 2)):
        (tmp_path / name).write_text(text)
        os.utime(tmp_path / name, (at, at))
    assert names(tmp_path) == ["new.csv", "old.csv"]


def test_a_file_that_is_too_large_says_so(tmp_path: Path) -> None:
    with (tmp_path / "big.csv").open("wb") as file:
        file.truncate(MOST_BYTES + 1)
    there = read_folder(tmp_path, ENDINGS)
    assert there is not None
    (big,) = there.files
    assert "too large" in big.problem and not big.data


def test_the_folder_can_be_named(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("REDOUBT_FILES_DIR", str(tmp_path / "mine"))
    assert files_dir() == tmp_path / "mine"
    monkeypatch.delenv("REDOUBT_FILES_DIR")
    assert files_dir() == Path.home() / "Redoubt files"


# --- the server, on the garden app ---

HARVEST = b"north,1200,beans\nsouth,300,peas\n"


@pytest.fixture
def world(built_settings: DbSettings, tmp_path: Path) -> Iterator[World]:
    with built_settings.connect(APP_ROLE, autocommit=True) as conn:
        yield World(built_settings, conn, tmp_path, build_pack)


@pytest.fixture
def folder(world: World, tmp_path: Path) -> Path:
    where = tmp_path / "files"
    world.app = create_app(replace(world.services, folder=where))
    return where


def id_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def test_a_file_is_asked_about_and_then_added_once(world: World, folder: Path) -> None:
    owner = Browser(world.app)
    there = owner.http.get("/api/folder").json()
    assert (there["exists"], there["files"]) == (False, [])
    assert owner.post("/api/folder").status_code == 200
    (folder / "harvest.csv").write_bytes(HARVEST)
    ((file),) = owner.http.get("/api/folder").json()["files"]
    assert file == {"id": id_of(HARVEST), "name": "harvest.csv", "problem": ""}

    body = {"values": {}, "folder": file["id"], "name": file["name"]}
    asked = owner.post("/api/import", body).json()["question"]
    assert asked["title"] == "What beds are in harvest.csv?" and asked["preview"] is None
    body["values"] = {"kind": asked["fields"][0]["options"][0]}
    seen = owner.post("/api/import", body).json()["question"]["preview"]
    assert seen["title"] == "2 new harvests"
    assert world.value("select count(*) from import_batch") == 0

    again = owner.post("/api/import", {**body, "sure": True, "seal": "0" * 64}).json()
    assert again["added"] is None and "has changed since" in again["question"]["changed"]
    assert again["question"]["preview"]["seal"] == seen["seal"]
    assert world.value("select count(*) from import_batch") == 0
    done = owner.post("/api/import", {**body, "sure": True, "seal": seen["seal"]}).json()
    assert len(done["added"]["rows"]) == 2
    owner.reload()
    assert world.value("select count(*) from import_batch") == 1
    (folder / "harvest.csv").rename(folder / "another name.csv")
    there = owner.http.get("/api/folder").json()
    assert (there["files"], there["added"]) == ([], 1)
    assert (folder / "another name.csv").read_bytes() == HARVEST


def test_a_file_that_still_has_a_question_is_not_added(world: World, folder: Path) -> None:
    make(folder)
    (folder / "harvest.csv").write_bytes(HARVEST)
    body = {"values": {}, "folder": id_of(HARVEST), "sure": True}
    reply = Browser(world.app).post("/api/import", body).json()
    assert reply["added"] is None and reply["question"]["preview"] is None
    assert world.value("select count(*) from import_batch") == 0


def test_only_what_is_in_the_folder_now_can_be_asked_for(world: World, folder: Path) -> None:
    make(folder)
    outside = folder.parent / "outside.csv"
    outside.write_bytes(HARVEST)
    (folder / "link.csv").symlink_to(outside)
    browser = Browser(world.app)
    for file in (id_of(HARVEST), "../outside.csv", "outside.csv"):
        assert browser.post("/api/import", {"values": {}, "folder": file}).status_code == 404


def test_a_viewer_sees_nothing_of_it(world: World, folder: Path) -> None:
    make(folder)
    (folder / "harvest.csv").write_bytes(HARVEST)
    owner = Browser(world.app)
    owner.add({"values": {"kind": "raised"}, "data": "bm9ydGgsMSxi", "sure": True})
    owner.reload()
    viewer = Browser(world.app)
    viewer.become(world.add_viewer())
    assert viewer.http.get("/api/folder").status_code == 403
    assert viewer.post("/api/folder").status_code == 403
    body = {"values": {}, "folder": id_of(HARVEST)}
    assert viewer.post("/api/import", body).status_code == 403


def test_without_a_folder_there_is_none(world: World) -> None:
    assert Browser(world.app).http.get("/api/folder").status_code == 404


def test_a_file_that_is_chosen_by_hand_is_shown_first_too(world: World) -> None:
    """It needs no folder."""
    owner = Browser(world.app)
    body = {"values": {"kind": "raised"}, "data": base64.b64encode(HARVEST).decode()}
    seen = owner.post("/api/import", body).json()["question"]["preview"]
    assert seen["title"] == "2 new harvests" and len(seen["rows"]) == 2
    for seal in ({}, {"seal": "0" * 64}):
        reply = owner.post("/api/import", {**body, "sure": True, **seal}).json()
        assert reply["added"] is None and "has changed since" in reply["question"]["changed"]
        assert reply["question"]["preview"]["seal"] == seen["seal"]
    assert world.value("select count(*) from import_batch") == 0
    done = owner.post("/api/import", {**body, "sure": True, "seal": seen["seal"]}).json()
    assert len(done["added"]["rows"]) == 2
