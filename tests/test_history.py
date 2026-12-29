"""What an app can ask the harness about earlier changes and imports. See ADR 0103."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from test_approvals import KINDS, World, as_owner_role

from redoubt.app import (
    Change,
    HouseholdError,
    TakenBackBy,
    asked,
    changed_since,
    changes_of,
    finish_import,
    first_owner,
    household_id,
    import_profiles,
    imports_since,
    last_applied,
    last_written,
    log_import,
    start_import,
    still_applied,
    written_at,
    written_since,
)
from redoubt.approvals import reject
from redoubt.db.bootstrap import APP_ROLE
from redoubt.db.settings import DbSettings

# The kind and payload stand in for an app's own "take it back": the name holds the other's id.
BACK = TakenBackBy("set_name", "name")
EARLY = datetime(2020, 1, 1, tzinfo=UTC)
LATE = datetime(2100, 1, 1, tzinfo=UTC)


@pytest.fixture
def world(built_settings: DbSettings, tmp_path: Path) -> Iterator[World]:
    with built_settings.connect(APP_ROLE, autocommit=True) as conn:
        yield World(built_settings, conn, tmp_path)


def applied(world: World, name: str, by: UUID | None = None) -> UUID:
    proposal = world.propose(name)
    assert world.approve(proposal, by or world.owner).status == "done"
    return proposal


def test_asked_gives_what_waits_and_what_was_refused(world: World) -> None:
    refused, waits, late = (world.propose(name) for name in ("no", "maybe", "late"))
    applied(world, "yes")
    reject(world.conn, KINDS, refused, world.owner, world.traces)
    as_owner_role(
        world,
        "update proposal set created_at = now() - interval '9 days',"
        " expires_at = now() - interval '1 day' where id = %s",
        late,
    )
    assert [
        (one.id, one.payload["name"], one.waiting) for one in asked(world.conn, "set_name")
    ] == [
        (refused, "no", False),
        (waits, "maybe", True),
    ]
    assert asked(world.conn, "own_note") == []


def test_last_applied_passes_over_one_that_was_taken_back(world: World) -> None:
    none = TakenBackBy("own_note", "text")
    assert last_applied(world.conn, "set_name", none) is None
    first = applied(world, "One")
    second = applied(world, "Two", world.owner2)
    world.propose("Three")

    last = last_applied(world.conn, "set_name", none)
    assert last is not None
    assert (last.id, last.payload["name"], last.by, last.changes) == (second, "Two", "bo", 1)
    assert still_applied(world.conn, second, ["set_name"], BACK)

    back = applied(world, str(second))
    assert not still_applied(world.conn, second, ["set_name"], BACK)
    assert still_applied(world.conn, first, ["set_name"], BACK)
    # Taking a change back is a change too, so the newest one that stands is the one just made.
    last = last_applied(world.conn, "set_name", BACK)
    assert last is not None
    assert last.id == back
    newest = applied(world, str(back))
    last = last_applied(world.conn, "set_name", BACK)
    assert last is not None
    assert last.id == newest


def test_only_an_applied_proposal_of_the_right_kind_takes_one_back(world: World) -> None:
    done = applied(world, "Done")
    world.propose(str(done))  # it waits
    refused = world.propose(str(done))
    reject(world.conn, KINDS, refused, world.owner, world.traces)
    assert still_applied(world.conn, done, ["set_name"], BACK)
    applied(world, str(done))
    assert still_applied(world.conn, done, ["set_name"], TakenBackBy("own_note", "name"))
    assert not still_applied(world.conn, done, ["set_name"], BACK)


def test_still_applied_needs_the_kind_and_an_approval(world: World) -> None:
    waits, done = world.propose(), applied(world, "Done")
    assert not still_applied(world.conn, waits, ["set_name"], BACK)
    assert not still_applied(world.conn, done, ["own_note"], BACK)
    assert not still_applied(world.conn, uuid4(), ["set_name"], BACK)


def test_a_held_proposal_is_locked_until_the_transaction_ends(world: World) -> None:
    done = applied(world, "Done")
    free = "select 1 from proposal where id = %s for update skip locked"
    with world.settings.connect(APP_ROLE, autocommit=True) as other:
        with world.conn.transaction():
            assert still_applied(world.conn, done, ["set_name"], BACK)
            assert other.execute(free, (done,)).fetchone() is not None
            assert still_applied(world.conn, done, ["set_name"], BACK, hold=True)
            assert other.execute(free, (done,)).fetchone() is None
        assert other.execute(free, (done,)).fetchone() is not None


def test_a_proposals_changes_and_when_they_were_written(world: World) -> None:
    done, waits = applied(world, "Done"), world.propose()
    bed = str(world.bed)
    assert changes_of(world.conn, done) == [Change("bed", bed, {"name": "Old"}, {"name": "Done"})]
    assert changes_of(world.conn, waits) == []
    assert written_at(world.conn, waits) is None
    assert written_at(world.conn, done) is not None
    assert last_written(world.conn, "bed", bed, "name") == written_at(world.conn, done)
    assert last_written(world.conn, "bed", bed, "kind") is None
    assert last_written(world.conn, "bed", str(uuid4()), "name") is None


def test_changed_since_finds_a_change_there_and_back(world: World) -> None:
    done = applied(world, "Done")
    rows = [str(world.bed), str(uuid4())]

    def changed(field: str = "name", but_by: tuple[str, ...] = ()) -> set[str]:
        return changed_since(world.conn, done, "bed", field, rows, but_by=but_by)

    assert changed() == set()
    applied(world, "Other")
    applied(world, "Done")
    assert changed() == {str(world.bed)}
    assert changed("kind") == set()
    assert changed(but_by=("set_name",)) == set()

    batch = start_import(world.conn, world.owner, "f" * 64, "csv", 1)
    log_import(world.conn, batch, Change("bed", rows[1], None, {"name": "From a file"}))
    assert changed(but_by=("set_name",)) == {rows[1]}  # an import has no kind to leave out


def test_an_import_is_recorded_and_its_changes_logged(world: World) -> None:
    batch = start_import(world.conn, world.owner2, "a" * 64, "bank", 7)
    log_import(world.conn, batch, Change("harvest", "1", {"x": None}, {"x": "y"}))
    finish_import(world.conn, batch, added=5, superseded=2, summary={"rows": 5})

    assert import_profiles(world.conn) == {batch: "bank"}
    assert world.conn.execute(
        "select imported_by, file_sha256, rows_seen, rows_added, rows_superseded from import_batch"
    ).fetchall() == [(world.owner2, "a" * 64, 7, 5, 2)]
    assert world.conn.execute(
        "select import_batch, applied_by, proposal_id, target_table, target_id, before, after"
        " from write_log order by id"
    ).fetchall() == [
        (batch, world.owner2, None, "harvest", "1", {"x": None}, {"x": "y"}),
        (batch, world.owner2, None, "import_batch", str(batch), None, {"rows": 5}),
    ]


def test_an_import_without_a_summary_adds_nothing_to_the_log(world: World) -> None:
    finish_import(
        world.conn, start_import(world.conn, world.owner, "a" * 64, "x", 1), added=1, superseded=0
    )
    assert world.value("select count(*) from write_log") == 0


def test_a_change_of_no_import_is_refused(world: World) -> None:
    with pytest.raises(RuntimeError, match="no such import"):
        log_import(world.conn, uuid4(), Change("harvest", "1", None, {"x": 1}))
    assert world.value("select count(*) from write_log") == 0


def test_news_is_what_others_did_and_what_you_did_before_this_visit(world: World) -> None:
    applied(world, "Mine")
    applied(world, "Theirs", world.owner2)
    mine = start_import(world.conn, world.owner, "a" * 64, "x", 1)
    theirs = start_import(world.conn, world.owner2, "b" * 64, "x", 1)

    def news(seen: datetime, started: datetime) -> tuple[list[object], list[UUID]]:
        args = (world.conn, world.owner, seen, started)
        changes = written_since(*args, ("bed",))
        return (
            [((one.change.after or {})["name"], one.by_name) for one in changes],
            [one.id for one in imports_since(*args)],
        )

    assert news(EARLY, LATE) == ([("Mine", "ann"), ("Theirs", "bo")], [mine, theirs])
    assert news(EARLY, EARLY + timedelta(days=1)) == ([("Theirs", "bo")], [theirs])
    assert news(LATE, LATE) == ([], [])
    assert written_since(world.conn, world.owner, EARLY, LATE, ("harvest",)) == []


def test_the_household_and_its_first_owner(world: World) -> None:
    assert household_id(world.conn) == world.value("select id from household")
    world.one(
        "with u as (insert into app_user (display_name) values ('zed') returning id)"
        " insert into membership (id, household_id, user_id, role)"
        " select %s, h.id, u.id, 'viewer' from household h, u returning id",
        UUID(int=0),  # sorts before both owners
    )
    assert first_owner(world.conn) == min(world.owner, world.owner2)


def test_no_household_yet(built_settings: DbSettings) -> None:
    with built_settings.connect(APP_ROLE, autocommit=True) as conn:
        assert first_owner(conn) is None
        with pytest.raises(HouseholdError, match="no household yet"):
            household_id(conn)
