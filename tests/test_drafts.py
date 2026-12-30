"""What was typed on a screen and not saved. Runs web/src/drafts.ts as it is."""

import json
import subprocess
from pathlib import Path

import nodejs_wheel

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"


def run(value: str) -> object:
    source = (WEB / "drafts.ts").as_uri()
    script = f"""
      import {{ decided, none, put, send, typedIn, unsaved }} from {json.dumps(source)};
      const typed = put(none, "merge", ["a"]);
      const sent = send(typed, "merge", "change-1");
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
    assert run("[typedIn(typed, 'merge'), unsaved(typed)]") == [["a"], True]
    assert run("typedIn(typed, 'another') ?? null") is None


def test_saving_or_clearing_it_leaves_nothing_to_lose() -> None:
    assert run("[none, put(typed, 'merge', undefined)].map(unsaved)") == [False, False]


def test_what_waits_in_review_is_still_shown_and_not_lost_by_closing_the_page() -> None:
    assert run("[typedIn(sent, 'merge'), unsaved(sent)]") == [["a"], False]
    assert run("send(none, 'merge', 'change-1').size") == 0
    assert run("unsaved(put(sent, 'merge', ['b']))") is True  # typed on since


def test_approved_in_review_it_is_gone_and_rejected_there_it_can_be_lost_again() -> None:
    """A merge that was approved there and then undone must not be filled in again."""
    assert run("decided(sent, 'change-1', true).size") == 0
    after = "decided(sent, 'change-1', false)"
    assert run(f"[typedIn({after}, 'merge'), unsaved({after})]") == [["a"], True]
    assert run("unsaved(decided(sent, 'another', false))") is False


def test_the_page_keeps_them_above_the_views() -> None:
    """A view is taken away when another one opens. What it keeps itself goes with it."""
    letter, figures, merging = (
        (WEB / f"{name}.tsx").read_text() for name in ("Letter", "Figures", "Merging")
    )
    assert "const [drafts, setDrafts] = useState(none);" in letter
    assert "onDrafts={setDrafts}" in letter
    assert "beforeunload" in letter and "const loose = owner && unsaved(drafts);" in letter
    assert "typedIn(drafts, block.form)" in figures
    assert "put(all, block.form," in figures
    assert "send(all, block.form, proposal)" in figures
    assert "const { into, pasted, unread } = kept;" in merging
    assert "decided(all, id, approved)" in letter
