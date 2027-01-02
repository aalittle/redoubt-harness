"""One number, asked for once, in the places, on the first page and in Review."""

from pathlib import Path

from garden.surface import build_surface

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NEEDS = (WEB / "Needs.tsx").read_text()


def test_every_place_shows_the_one_that_the_page_asked_for() -> None:
    page = (WEB / "app" / "page.tsx").read_text()
    asking = [p.name for p in WEB.rglob("*.tsx") if '"/api/needs"' in p.read_text()]
    assert asking == ["Needs.tsx"] and page.count("useNeeds(") == 1
    assert "waiting={counted(needs)}" in page and "needs={needs}" in page
    assert "<Needed needs={needs} onOpen={onReview} />" in (WEB / "Letter.tsx").read_text()
    assert "<Needed needs={needs} plain />" in (WEB / "Review.tsx").read_text()


def test_what_is_not_known_is_no_number() -> None:
    assert 'setNeeds(now.count === null ? "lost" : now)' in NEEDS
    assert 'needs === null || needs === "lost" ? null : needs.count' in NEEDS
    assert "could not be counted, so there may be something" in NEEDS


def test_the_bar_shows_every_apps_own_number() -> None:
    bar = (WEB / "Apps.tsx").read_text()
    assert "getQuietly(`/api/apps/${name}/needs`" in NEEDS  # the same one that its Review shows
    assert '(reply as Needs).count === null ? "lost" : (reply as Needs)' in NEEDS
    assert 'put(name, "lost")' in NEEDS  # a request that failed says nothing about what waits
    assert NEEDS.index('if (waits === "lost") {') < NEEDS.index("if (!count) return null;")
    assert 'member?.role === "owner" ? member.id : null' in bar  # who can settle it
    assert "changing ? null : bar.waits" in bar  # the last app's number is not this one's
    assert "<Count waits={needs[id]} />" in bar


def test_the_numbers_are_asked_for_again_when_the_chat_changes_something() -> None:
    chat, alone, page = (
        (WEB / name).read_text() for name in ("Chat.tsx", "Alone.tsx", "app/page.tsx")
    )
    assert "if (last.change) onWaiting();" in chat and "        onChanged();" in chat
    for told in ("onChanged", "onWaiting"):
        assert told + "={() => setChanges((n) => n + 1)}" in alone
    assert "again: `${looks} ${changes}`" in alone
    assert page.count("onWaiting={() => setSent((n) => n + 1)}") == 2  # the page and the chat


def test_the_bar_keeps_what_the_last_page_said_until_the_next_one_knows() -> None:
    told = (WEB / "bar.ts").read_text()
    assert told.index("if (!known.current) return;") < told.index("onBar({")
    for page in ("app/page.tsx", "Alone.tsx"):
        assert "useTell({ of: " in (WEB / page).read_text()


def test_a_pack_without_a_count_of_its_own_still_works() -> None:
    assert build_surface().needs is None
