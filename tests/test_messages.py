"""What the app says about itself is said in one way each (docs/design). These run what decides how
long a message stays, and read the page's source for the rest."""

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import nodejs_wheel

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"
MESSAGES = (WEB / "messages.tsx").read_text()
STYLES = (WEB / "app" / "globals.css").read_text()
VIEWS = {path.name: path.read_text() for path in WEB.rglob("*.tsx") if path.name != "messages.tsx"}


Said = tuple[str, int, str]  # its words, when it came, and what it is


def run(what: str, *said: Said) -> Any:
    """What said.ts makes of these messages. "only" has an Undo that is the only way back,
    "undo" one that is not, "bad" says what failed, and "" can't be undone."""
    kinds = {"only": "undo: () => {}, stands: true", "undo": "undo: () => {}", "bad": "bad: true"}
    all_of_them = ", ".join(
        f"{{ id: {json.dumps(text)}, text: {json.dumps(text)}, at: {at}, {kinds.get(kind, '')} }}"
        for text, at, kind in said
    )
    source = f"import {{ held, left, next }} from {json.dumps((WEB / 'said.ts').as_uri())};"
    script = f"const all = [{all_of_them}]; console.log(JSON.stringify({what}));"
    done = subprocess.run(
        [*(NODE, "--experimental-strip-types", "--input-type=module", "-e"), source + script],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def stays(now: int, *said: Said) -> list[str]:
    return run(f"left(all, {now}).map((one) => one.text)", *said)


def test_the_only_way_back_stays_until_the_next_change_or_20_seconds() -> None:
    first, second = ("first", 0, "only"), ("second", 5_000, "only")
    assert stays(60_000, first) == ["first"]  # no other change, however long ago
    assert stays(19_999, first, second) == ["first", "second"]
    assert stays(20_000, first, second) == ["second"]


def test_what_can_be_changed_back_elsewhere_hides_after_10_seconds() -> None:
    assert stays(9_999, ("Saved", 0, "undo")) == ["Saved"]
    assert stays(10_000, ("Saved", 0, "undo")) == []
    assert stays(10_000, ("Removed", 0, "only"), ("Saved", 1_000, "undo")) == ["Removed", "Saved"]
    assert stays(11_000, ("Removed", 0, "only"), ("Saved", 1_000, "undo")) == ["Removed"]


def test_a_message_with_nothing_to_undo_goes_with_the_next_one_or_after_10_seconds() -> None:
    assert stays(1_000, ("Undone", 0, ""), ("Saved", 900, "undo")) == ["Saved"]
    assert stays(9_999, ("Undone", 0, "")) == ["Undone"]
    assert stays(10_000, ("Undone", 0, "")) == []


def test_a_failure_stays() -> None:
    assert stays(600_000, ("Failed", 0, "bad")) == ["Failed"]


def test_it_is_looked_at_again_when_the_first_one_goes() -> None:
    assert run("next(all)", ("Saved", 500, "undo")) == 10_500
    assert run("next(all)", ("Removed", 500, "only")) is None
    assert run("next(all)", ("Removed", 0, "only"), ("Saved", 15_000, "undo")) == 20_000
    assert run("next(all)") is None


def test_what_is_in_use_gets_3_seconds_more_and_the_rest_keeps_its_time() -> None:
    saved, later = ("Saved", 0, "undo"), ("Later", 6_000, "undo")
    assert run("held(all, 10_000).map((one) => one.at)", saved, later) == [3_000, 6_000]
    assert run("left(held(all, 10_000), 12_999).length", saved) == 1
    assert run("left(held(all, 10_000), 13_000).length", saved) == 0


def test_many_quick_changes_never_fill_the_window() -> None:
    assert stays(500, *((str(n), n, "only") for n in range(5))) == ["2", "3", "4"]


def test_every_message_can_be_closed_and_none_hides_while_it_is_used() -> None:
    drawn = MESSAGES.split("export function Said(")[1].split("\n}\n")[0]
    close = drawn.index("onClick={() => onClose(one)}")
    assert (
        drawn.rindex("{one.undo && (") < drawn.index("      )}\n") < close
    )  # also without an Undo
    assert "left(used ? held(before, now) : before, now)" in MESSAGES
    assert 'bar.matches(":focus-visible, :has(:focus-visible)")' in MESSAGES
    assert 'bar.matches(":hover") && window.matchMedia("(hover: hover)")' in MESSAGES


def test_no_view_has_a_failure_or_a_wait_of_its_own() -> None:
    for name, source in VIEWS.items():
        assert 'className="stopped failed"' not in source, name
        assert not re.search(r'className="quiet">Looking…<', source), name
        assert not re.search(r"[\"'`>]Adding it up[.…]", source), name  # `AddingUp` draws this one


def test_the_wait_for_a_sum_moves_and_a_screen_reader_hears_only_its_words() -> None:
    drawn = MESSAGES.split("export function AddingUp(")[1].split("\n}\n")[0]
    assert '<span className="wave" aria-hidden="true">' in drawn and "Adding it up…" in drawn
    moves = STYLES.split("@keyframes rise {")[1].split("\n")[0]
    assert set(re.findall(r"([a-z-]+):", moves)) == {"transform", "opacity"}
    still, moving = STYLES.split(".wave i { animation: rise ")[0], ".wave i { animation: rise "
    assert STYLES.count(moving) == 1
    last = still.rfind("@media (prefers-reduced-motion")
    assert still[last:].startswith("@media (prefers-reduced-motion: no-preference)")


def test_what_was_waited_for_fades_in_where_the_wait_stood() -> None:
    """The wait goes out while the figures come in, so neither ends in one frame."""
    for name in ("Figures", "Ask", "Letter"):
        waits = re.findall(r"<(?:AddingUp|Coming)\b[^/]*/>", VIEWS[f"{name}.tsx"])
        assert waits and all("waiting={" in one for one in waits), name
        assert not re.search(r"&& <(?:AddingUp|Coming)\b", VIEWS[f"{name}.tsx"]), name
    goes = re.search(r":is\(\.adding, \.coming\)\.going \{([^}]*)\}", STYLES)
    assert goes and "position: absolute" in goes[1] and "transition: opacity" in goes[1]
    comes = next(line for line in STYLES.splitlines() if "animation: arrive" in line)
    assert ":is(.figures, .words):has(> .going) > :not(.going)" in comes
    took = re.search(r"animation: arrive ([\d.]+)s ([\d.]+)s", comes)
    kept = re.search(r"const GOES = (\d+);", MESSAGES)
    assert (
        took and kept and int(kept[1]) > 1000 * (float(took[1]) + float(took[2]))
    )  # or it is cut short


def test_the_line_under_the_page_is_not_seen_while_the_page_waits() -> None:
    """It stood under an empty page, and jumped down when the figures came."""
    line = next(one for one in STYLES.splitlines() if one.startswith(".page:has("))
    assert ".figures > .adding.here" in line and ".coming.here" in line and ".unsettled" in line
    assert "> .promised { visibility: hidden;" in line


def test_nothing_in_to_do_is_shown_low_and_then_pushed_down() -> None:
    review = VIEWS["Review.tsx"]
    lower = review[review.index("{!settled && (") :]
    assert "{settled && pack.queue && owner && read && (\n        <Signature" in lower
    assert re.search(r"\{settled && <section[^\n]*\n\s+<Heading>Waiting for approval", lower)


def test_a_guess_is_told_apart_in_words_and_in_shape() -> None:
    asked, signed = ((WEB / f"{name}.tsx").read_text() for name in ("Questions", "Signature"))
    assert '<Mark name={`${one.suggested}?`} what="a guess" guess />' in asked
    assert 'what="as before, to sign" guess={false}' in signed
    assert ".mark-of > .guessed { border-bottom-style: dashed; }" in STYLES


def test_each_answer_says_whether_code_or_the_model_made_it() -> None:
    says = 'wrote ? "Written by the model" : agent ? "Chosen by the model" : "Added up by code"'
    assert says in MESSAGES
    assert not re.search(r'className="by[" ]', "".join(VIEWS.values()))


def test_a_failure_says_that_nothing_was_changed() -> None:
    failure = MESSAGES.split("export function Failure(")[1].split("\n}\n")[0]
    assert "<p>{why.replace(" in failure and "<p>{safe}</p>" in failure
    assert 'safe = "Nothing was changed."' in failure


def test_general_knowledge_has_its_warning_wherever_an_answer_is_drawn() -> None:
    drawn = VIEWS["Inquiry.tsx"].split("export function InGeneral(")[1].split("\n}\n")[0]
    assert "nothing checked it" in drawn
    for name in ("Inquiry.tsx", "Why.tsx"):
        assert "<InGeneral found={found} />" in VIEWS[name], name


def test_an_answer_whose_first_line_is_code_shows_the_records_first() -> None:
    for name in ("Inquiry.tsx", "Why.tsx"):
        drawn = " ".join(VIEWS[name].split())
        order = "{found.records_first && said} <InGeneral found={found} />"
        order += " {!found.records_first && said}"
        assert order in drawn, name
        assert "wroteFirst(found)" in drawn, name  # or it would be marked as the model's
    says = VIEWS["Inquiry.tsx"].split("export const wroteFirst =")[1].split(";")[0]
    assert "!found.records_first" in says


def test_an_answer_that_rests_on_no_records_says_nothing_about_them() -> None:
    for name in ("Inquiry.tsx", "Why.tsx"):
        drawn = " ".join(VIEWS[name].split())
        assert "showsRecords(found) && ( <>" in drawn, name
    who = " ".join(VIEWS["Inquiry.tsx"].split("<h3>Who did what</h3>")[1].split())
    # The whole answer is the model's only if its first line is too.
    assert 'wroteFirst(found) ? "It wrote the whole answer."' in who
