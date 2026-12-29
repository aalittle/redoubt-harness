"""One number, asked for once, in the places, on the first page and in To do."""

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


def test_a_pack_without_a_count_of_its_own_still_works() -> None:
    assert build_surface().needs is None
