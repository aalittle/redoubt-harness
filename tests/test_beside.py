"""The chat beside every page: what holds it there, and what it says. These read the page's source,
and make the requests in the Node that comes with pyright."""

import json
import re
import subprocess
from pathlib import Path

import nodejs_wheel

SRC = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"
CHAT = (SRC / "Chat.tsx").read_text()
PAGE = (SRC / "app" / "page.tsx").read_text()
STYLES = (SRC / "app" / "globals.css").read_text()


def test_it_outlives_a_change_of_page_and_not_a_change_of_member() -> None:
    after_main = PAGE.split("</main>")[1]
    assert "<Chat" in after_main and "<Chat" not in PAGE.split("</main>")[0]
    assert "key={`${switches} ${member.id} ${member.role}`}" in after_main
    # Hidden and not taken away, so that what was typed is there when it opens again.
    assert "hidden={!open}" in CHAT and "chats && member && (" in after_main


def test_what_lies_under_it_is_out_of_reach() -> None:
    assert PAGE.count("inert={lies}") == 3  # the skip link, the places and the page
    assert "const lies = chats && chat.open && chat.over;" in PAGE
    assert 'event.key === "Escape" && over' in CHAT


def test_the_styles_and_the_script_agree_on_where_it_has_room() -> None:
    [width] = re.findall(r"max-width: (\d+)px", (SRC / "beside.ts").read_text())
    over = f"@media (max-width: {width}px) {{\n  .talk {{ position: fixed;"
    beside = f"@media (min-width: {int(width) + 1}px) {{\n  :root:has(.talk:not([hidden]))"
    assert over in STYLES and beside in STYLES


def test_an_answer_is_said_to_be_the_models_and_is_heard() -> None:
    assert CHAT.count("The model\u2019s own words.") == 2
    assert '<p role="status" className="heard">\n        {told}' in CHAT


def test_an_example_leaves_what_was_typed() -> None:
    assert 'setText((now) => (now === typed ? "" : now));' in CHAT and 'setText("")' not in CHAT


def test_stop_can_be_pressed_again_when_it_failed() -> None:
    [failed] = re.findall(r"/stop`.*?catch \(error\) \{(.*?)\}", CHAT, re.DOTALL)
    assert "setStopping(false);" in failed and "throw error;" in failed


def test_a_reply_that_was_given_up_on_halfway_is_no_reply() -> None:
    """It passed for one, as the start of it had said that all was well."""
    script = f"""
      const gone = new AbortController();
      globalThis.fetch = async () => ({{
        ok: true,
        json: async () => {{ gone.abort(); throw new Error("cut off"); }},
      }});
      const api = await import({json.dumps((SRC / "api.ts").as_uri())});
      const said = await api.getQuietly("/api/chat", gone.signal)
        .then(() => "a reply", () => "none");
      console.log(said);
    """
    run = [NODE, "--experimental-strip-types", "--input-type=module", "-e", script]
    done = subprocess.run(run, capture_output=True, text=True, check=True)
    assert done.stdout.strip() == "none"
