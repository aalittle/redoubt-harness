"""What was typed on a screen and not saved. Runs web/src/drafts.ts as it is."""

import json
import subprocess
from pathlib import Path

import nodejs_wheel

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"


def run(value: str) -> object:
    names = "balanceAt, decided, mergesAt, none, overtaken, planAt, put"
    names = f"{names}, readAgain, send, typedIn, unsaved"
    source = f"import {{ {names} }} from {json.dumps((WEB / 'drafts.ts').as_uri())};"
    script = f"""
      {source}
      const at = (was, year = "2026") => balanceAt({{ values: {{ year, was }} }});
      const typed = put(none, at("one"), ["a"]);
      const sent = send(typed, at("one"), "change-1");
      console.log(JSON.stringify({value}));
    """
    done = subprocess.run(
        [NODE, "--experimental-strip-types", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


def test_what_was_typed_is_there_again_and_only_in_its_own_place() -> None:
    assert run("[typedIn(typed, at('one')), unsaved(typed)]") == [["a"], True]
    other = "[at('one', '2027'), planAt({ periods: ['', '', '2026'], was: 'one' })]"
    assert run(f"{other}.map((one) => typedIn(typed, one) ?? null)") == [None, None]


def test_saving_or_clearing_it_leaves_nothing_to_lose() -> None:
    assert run("[none, put(typed, at('one'), undefined)].map(unsaved)") == [False, False]


def test_what_waits_in_review_is_still_shown_and_not_lost_by_closing_the_page() -> None:
    assert run("[typedIn(sent, at('one')), unsaved(sent)]") == [["a"], False]
    assert run("send(none, at('one'), 'change-1').size") == 0
    assert run("unsaved(put(sent, at('one'), ['b']))") is True  # typed on since


def test_approved_in_review_it_is_gone_and_rejected_there_it_can_be_lost_again() -> None:
    """A merge that was approved there and then undone must not be filled in again."""
    assert run("decided(sent, 'change-1', true).size") == 0
    after = "decided(sent, 'change-1', false)"
    assert run(f"[typedIn({after}, at('one')), unsaved({after})]") == [["a"], True]
    assert run("unsaved(decided(sent, 'another', false))") is False


def test_what_was_typed_stays_when_someone_else_saves_first() -> None:
    """It used to be dropped, with no word. ADR 0130."""
    seen = "readAgain(typed, at('two'))"
    assert run("typedIn(typed, at('two')) ?? null") is None  # until the page has read it
    found = run(
        f"[typedIn({seen}, at('two')), overtaken({seen}, at('two')), unsaved({seen}), {seen}.size]"
    )
    assert found == [["a"], True, True, 1]
    assert run("overtaken(typed, at('one'))") is False
    on = f"put({seen}, at('two'), ['b'])"  # typed on, and still not chosen between the two
    assert run(f"[typedIn({on}, at('two')), overtaken({on}, at('two'))]") == [["b"], True]
    assert run(f"put({seen}, at('two'), undefined).size") == 0  # saved, or dropped by the person
    assert run("readAgain(typed, at('two', '2027')).size") == 1  # of another year


def test_the_one_that_was_typed_here_and_saved_elsewhere_is_not_newer() -> None:
    """Approved in To do, in another window. The page then reads it as the saved one."""
    assert run("readAgain(sent, at('change-1')).size") == 0
    late = "readAgain(sent, at('another'))"  # this one can't be approved any more
    assert run(f"[typedIn({late}, at('another')), unsaved({late})]") == [["a"], True]


def test_what_is_kept_can_be_made_to_stand_alone() -> None:
    carried = "readAgain(typed, at('two'), (one) => [...one, 'x'])"
    assert run(f"typedIn({carried}, at('two'))") == ["a", "x"]


def test_the_page_keeps_them_above_the_views() -> None:
    """A view is taken away when another one opens. What it keeps itself goes with it."""
    letter, figures, merging = (
        (WEB / f"{name}.tsx").read_text() for name in ("Letter", "Figures", "Merging")
    )
    assert "const [drafts, setDrafts] = useState(none);" in letter
    assert "onDrafts={setDrafts}" in letter
    assert "beforeunload" in letter and "const loose = owner && unsaved(drafts);" in letter
    for kind in ("plan", "balance", "merges"):
        assert f"typedIn(drafts, {kind}At(block))" in figures
        assert f"put(all, {kind}At(block)," in figures
        assert f"send(all, {kind}At(block), proposal)" in figures
    assert "const { into, pasted, unread } = kept;" in merging
    assert "decided(all, id, approved)" in letter
