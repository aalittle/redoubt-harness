"""A field in the filters of a screen: what the page sends is what was typed. Runs web/src/typed.ts
as it is."""

import json
import subprocess
from base64 import urlsafe_b64encode
from pathlib import Path
from unicodedata import category

import nodejs_wheel
import pytest

from redoubt.surface import Filters, Option, ScreenView, Word, screen_json, typed, typed_in

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"


def sent(*texts: str) -> list[str]:
    """What the page makes of each."""
    page = json.dumps((WEB / "typed.ts").as_uri())
    source = f"import {{ asPart }} from {page};"
    done = subprocess.run(
        [
            *(NODE, "--experimental-strip-types", "--input-type=module", "-e"),
            f"{source} console.log(JSON.stringify({json.dumps(texts)}.map(asPart)));",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(done.stdout)


@pytest.mark.parametrize(
    ("text", "arrives"),
    [
        ("", ""),
        ("  ", ""),
        ("roof", "roof"),
        ("St. John's, no. 4", "St. John's, no. 4"),
        ("caf\u00e9 \U0001f33b ???>>>~~~", "caf\u00e9 \U0001f33b ???>>>~~~"),
        (" two \t words\n", "two words"),
        ("a\u00a0b\u200bc\x1b[31m\u2028d", "a b c [31m d"),
        ("'; drop table bed; --", "'; drop table bed; --"),
        ("\U0001f33b" * 150, "\U0001f33b" * 100),
        ("x" * 99 + " y", "x" * 99),
    ],
)
def test_what_is_typed_arrives_as_it_was_typed(text: str, arrives: str) -> None:
    (part,) = sent(text)
    assert "." not in part
    assert typed_in(part) == arrives
    assert typed("Name", arrives).chosen == part  # so the page can tell that it is what it sent


@pytest.mark.parametrize(
    "part",
    [
        "a.b",
        "cm9vZg==",  # with what the page leaves off
        "cm9v\n",
        "_w",  # no text
        "A",
        "cm9vZh",  # the same letters, written in another way
        *(
            urlsafe_b64encode(text.encode()).decode().rstrip("=")
            for text in ("\x1b[31m", "two  words", " a", "a\nb", "\u200b", "x" * 101)
        ),
    ],
)
def test_what_the_page_would_not_send_is_refused(part: str) -> None:
    assert typed_in(part) is None


def test_a_letter_that_is_newer_than_this_python_is_let_through() -> None:
    """A browser gets new letters every year, and this Python keeps the ones it was made with."""
    new = next(chr(at) for at in range(0x1FAE9, 0x1FB00) if category(chr(at)) == "Cn")
    assert typed_in(typed("Name", new).chosen) == new
    for unseen in ("\ue000", "a\u00a0b", "a\u2028b", "\u200b", "\x7f"):
        assert typed_in(urlsafe_b64encode(unseen.encode()).decode().rstrip("=")) is None, unseen


def test_a_field_reaches_the_page_beside_the_lists() -> None:
    beds = Word("Bed", [Option("all", "All")], "all")
    view = ScreenView("Plants", "", [Filters([typed("Name", "bean", "such as rose"), beds])])
    field, listed = screen_json(view, [])["blocks"][0]["words"]
    assert (field["text"], field["example"], field["options"]) == ("bean", "such as rose", ())
    assert field["chosen"] == sent("bean")[0]
    assert listed["text"] is None


@pytest.mark.parametrize(
    "word",
    [
        Word("Name", (), "bean", "bean"),  # sends back something else than it shows
        Word("Name", (), "", "x\ny"),
        Word("Name", [Option("", "Any")], "", ""),
    ],
)
def test_a_field_sends_back_what_is_in_it(word: Word) -> None:
    with pytest.raises(ValueError, match="is a field"):
        Filters([word])
