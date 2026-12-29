"""Adding a person, and changing what one may do: who may, what is written, what is refused."""

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

import pytest
from garden.kinds import KINDS
from garden.pack import build_pack
from test_web_server import owner as owner
from test_web_server import world as world
from web_world import Browser, World

from redoubt.agents import Registry, RegistryError
from redoubt.approvals import ProposalKind, approve
from redoubt.db.bootstrap import APP_ROLE
from redoubt.people import ADD_MEMBER, CHANGE_ROLE


def ask(browser: Browser, name: str, role: str = "viewer") -> Any:
    return browser.post("/api/people", {"name": name, "role": role})


def members(browser: Browser) -> dict[str, str]:
    found = browser.http.get("/api/session").json()["members"]
    return {member["name"]: member["role"] for member in found}


def test_a_person_is_added_only_when_it_is_approved(world: World, owner: Browser) -> None:
    before = members(owner)
    proposal = ask(owner, "  Sam ").json()["proposal"]
    assert members(owner) == before
    (card,) = owner.http.get("/api/proposals").json()["proposals"]
    assert card["payload"] == {"name": "Sam", "role": "viewer"}
    assert owner.post(f"/api/proposals/{proposal}/approve").status_code == 200
    assert members(owner) == {**before, "Sam": "viewer"}
    logged = world.conn.execute(
        "select target_table, after from write_log where proposal_id = %s order by id", (proposal,)
    ).fetchall()
    assert logged == [("app_user", {"display_name": "Sam"}), ("membership", {"role": "viewer"})]
    assert world.value("select count(distinct household_id) from membership") == 1


def test_a_viewer_can_neither_ask_nor_approve(world: World, owner: Browser) -> None:
    waiting = ask(owner, "Eve", "owner").json()["proposal"]
    owner.become(world.add_viewer())
    assert ask(owner, "Mallory", "owner").status_code == 403
    assert owner.post(f"/api/proposals/{waiting}/approve").status_code == 403
    assert not {"Eve", "Mallory"} & set(members(owner))
    assert "only an owner may add a person" in world.blocks()


@pytest.mark.parametrize("name", ["", "   ", "x" * 61, "a\nb", "Sam\u200b", "Sam\x1b[31m"])
def test_a_name_that_can_not_be_read_is_refused(owner: Browser, name: str) -> None:
    reply = ask(owner, name)
    assert reply.status_code == 400 and "visible characters" in reply.json()["error"]


def test_a_name_that_differs_only_in_case_is_refused_also_at_approval(owner: Browser) -> None:
    first, second = (ask(owner, name).json()["proposal"] for name in ("Zoë", "ZOË"))
    assert owner.post(f"/api/proposals/{first}/approve").status_code == 200
    refused = owner.post(f"/api/proposals/{second}/approve")
    assert refused.status_code == 409 and "already a person" in refused.json()["error"]
    assert "already a person" in ask(owner, "zoë").json()["error"]
    assert "ZOË" not in members(owner)


def test_an_unknown_role_or_household_is_refused(owner: Browser) -> None:
    assert ask(owner, "Sam", "admin").status_code == 422
    more = {"name": "Sam", "role": "viewer", "household_id": "x"}
    assert owner.post("/api/people", more).status_code == 422


def test_no_pack_has_it_and_none_can_take_its_name(world: World) -> None:
    """A run gets only its pack's kinds, so a model can't propose a person."""
    assert ADD_MEMBER.name not in KINDS
    pack = build_pack(world.settings)
    assert ADD_MEMBER.name not in {kind.name for kind in pack.proposal_kinds}
    registry = Registry()
    assert registry.proposal_kinds == {"add_member": ADD_MEMBER, "change_role": CHANGE_ROLE}
    assert CHANGE_ROLE.name not in KINDS
    fake: ProposalKind[Any] = replace(ADD_MEMBER, scope="household")
    with pytest.raises(RegistryError, match="redefines proposal kinds"):
        registry.add_pack(replace(pack, proposal_kinds=(fake,)))


# --- changing what a person may do (#429, ADR 0136) ---


def change(browser: Browser, person: str, was: str, role: str) -> Any:
    return browser.post("/api/people/role", {"person": person, "was": was, "role": role})


def decide(browser: Browser, reply: Any) -> Any:
    assert reply.status_code == 200, reply.text
    return browser.post(f"/api/proposals/{reply.json()['proposal']}/approve")


def test_a_role_changes_only_when_it_is_approved_and_can_be_taken_back(
    world: World, owner: Browser
) -> None:
    vic = world.add_viewer()
    asked = change(owner, vic, "viewer", "owner")
    assert members(owner)["vic"] == "viewer"
    (card,) = owner.http.get("/api/proposals").json()["proposals"]
    assert ["Who", "vic"] in card["summary"]
    assert decide(owner, asked).status_code == 200
    assert members(owner)["vic"] == "owner"
    assert decide(owner, change(owner, vic, "owner", "viewer")).status_code == 200
    assert members(owner)["vic"] == "viewer"
    logged = world.conn.execute(
        "select target_table, target_id::text, before, after from write_log"
        " order by id desc limit 2"
    ).fetchall()
    up, down = {"role": "owner"}, {"role": "viewer"}
    assert logged == [("membership", vic, up, down), ("membership", vic, down, up)]


def test_it_counts_at_once_for_a_page_that_is_open(world: World, owner: Browser) -> None:
    """The browser of the person keeps its cookie, which holds no role."""
    boss, vic = world.owner(), world.add_viewer()
    assert decide(owner, change(owner, vic, "viewer", "owner")).status_code == 200
    waiting = ask(owner, "Eve").json()["proposal"]
    owner.become(vic)
    assert owner.http.get("/api/promises").json()["role"] == "owner"
    assert ask(owner, "Sam").status_code == 200
    # Someone else makes them a viewer again, while their page is open.
    proposal = UUID(change(owner, vic, "owner", "viewer").json()["proposal"])
    done = approve(world.conn, world.services.kinds, proposal, boss, world.traces)
    assert done.status == "done"
    assert owner.http.get("/api/promises").json()["role"] == "viewer"
    assert ask(owner, "Mallory").status_code == 403
    assert change(owner, vic, "viewer", "owner").status_code == 403
    assert owner.post(f"/api/proposals/{waiting}/approve").status_code == 403
    assert members(owner)["vic"] == "viewer" and "Eve" not in members(owner)


def test_a_viewer_can_not_make_themselves_an_owner(world: World, owner: Browser) -> None:
    vic = world.add_viewer()
    waiting = change(owner, vic, "viewer", "owner").json()["proposal"]
    owner.become(vic)
    assert change(owner, vic, "viewer", "owner").status_code == 403
    assert owner.post(f"/api/proposals/{waiting}/approve").status_code == 403
    assert members(owner)["vic"] == "viewer"
    assert "only an owner may change what a person may do" in world.blocks()


def test_the_only_owner_stays_one(world: World, owner: Browser) -> None:
    boss = str(world.owner())
    refused = change(owner, boss, "owner", "viewer")
    assert refused.status_code == 400 and "is the only owner" in refused.json()["error"]


def test_two_owners_can_not_each_take_the_other_out(world: World, owner: Browser) -> None:
    """Both were asked for while there were two. The second is looked at again at its approval."""
    boss, vic = str(world.owner()), world.add_viewer()
    assert decide(owner, change(owner, vic, "viewer", "owner")).status_code == 200
    first = change(owner, vic, "owner", "viewer")
    second = change(owner, boss, "owner", "viewer")
    assert decide(owner, first).status_code == 200
    refused = decide(owner, second)
    assert refused.status_code == 409 and "is the only owner" in refused.json()["error"]
    assert world.value("select count(*) from membership where role = 'owner'") == 1


@pytest.mark.parametrize("adds", [True, False])
def test_an_owner_who_stops_being_one_while_waiting_changes_nothing(
    world: World, owner: Browser, adds: bool
) -> None:
    """`approve()` reads the role, then waits for the lock. Meanwhile they are made a viewer."""
    boss, vic = world.owner(), world.add_viewer()
    assert decide(owner, ask(owner, "Ann", "owner")).status_code == 200
    wanted = ask(owner, "Sam", "owner") if adds else change(owner, vic, "viewer", "owner")
    with world.settings.connect(APP_ROLE) as other, ThreadPoolExecutor(1) as pool:
        other.execute("lock table membership in share row exclusive mode")
        other.execute("update membership set role = 'viewer' where id = %s", (boss,))
        pressed = pool.submit(decide, owner, wanted)
        waits = "select count(*) from pg_locks where not granted"
        deadline = time.monotonic() + 10
        while world.value(waits) == 0 and not pressed.done() and time.monotonic() < deadline:
            time.sleep(0.02)
        other.commit()
        refused = pressed.result(timeout=20)
    assert refused.status_code == 409 and "only an owner may" in refused.json()["error"]
    assert "Sam" not in members(owner) and members(owner)["vic"] == "viewer"
    assert world.value("select count(*) from membership where role = 'owner'") == 1


def test_two_owners_at_the_same_moment_leave_one(world: World, owner: Browser) -> None:
    """The other one is halfway through making this one a viewer."""
    boss, vic = world.owner(), world.add_viewer()
    assert decide(owner, change(owner, vic, "viewer", "owner")).status_code == 200
    wanted = change(owner, vic, "owner", "viewer")
    with world.settings.connect(APP_ROLE) as other, ThreadPoolExecutor(1) as pool:
        other.execute("lock table membership in share row exclusive mode")
        other.execute("update membership set role = 'viewer' where id = %s", (boss,))
        pressed = pool.submit(decide, owner, wanted)
        waits = "select count(*) from pg_locks where not granted"
        deadline = time.monotonic() + 10
        while world.value(waits) == 0 and not pressed.done() and time.monotonic() < deadline:
            time.sleep(0.02)
        other.commit()
        refused = pressed.result(timeout=20)
    assert refused.status_code == 409 and "is the only owner" in refused.json()["error"]
    assert members(owner)["vic"] == "owner"


def test_a_change_made_since_the_page_was_read_stays(world: World, owner: Browser) -> None:
    vic = world.add_viewer()
    stale = change(owner, vic, "viewer", "owner")
    assert decide(owner, change(owner, vic, "viewer", "owner")).status_code == 200
    refused = decide(owner, stale)
    assert refused.status_code == 409 and "changed since" in refused.json()["error"]
    again = change(owner, vic, "viewer", "owner")
    assert again.status_code == 400 and "changed since" in again.json()["error"]
    assert "already" in change(owner, vic, "owner", "owner").json()["error"]


@pytest.mark.parametrize("more", [{"role": "admin"}, {"person": "x"}, {"household_id": "x"}])
def test_what_is_not_a_role_or_a_person_is_refused(
    world: World, owner: Browser, more: dict[str, str]
) -> None:
    body = {"person": world.add_viewer(), "was": "viewer", "role": "owner", **more}
    assert owner.post("/api/people/role", body).status_code == 422
    nobody = {"person": str(uuid4()), "was": "viewer", "role": "owner"}
    assert owner.post("/api/people/role", nobody).status_code == 400
