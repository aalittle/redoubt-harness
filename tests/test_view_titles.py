"""What the browser calls each view. Runs web/src/views.ts as it is."""

import json
import subprocess
from pathlib import Path

import nodejs_wheel

WEB = Path(__file__).resolve().parents[1] / "web" / "src"
NODE = Path(nodejs_wheel.__file__).parent / "bin" / "node"

PACK = {
    "letter": {"name": "letter"},
    "screens": [{"name": "beds", "title": "Beds"}],
    "tabs": [],
    "setup": [{"name": "plots", "title": "Plots", "within": None}],
    "importer": {"title": "Import a list"},
    "no_app": None,
}


def test_every_view_has_a_title_of_its_own() -> None:
    """The view first, because a narrow tab cuts off the end."""
    script = (
        f"import {{ spots, titleOf }} from {json.dumps((WEB / 'views.ts').as_uri())};"
        f"const all = spots({json.dumps(PACK)}, true).flatMap((one) => one.views);"
        "console.log(JSON.stringify([...all, null].map((one) => titleOf(one, 'Allotment'))));"
    )
    done = subprocess.run(
        [NODE, "--experimental-strip-types", "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    titles = json.loads(done.stdout)
    assert len(set(titles)) == len(titles)
    assert titles[:2] == ["Overview · Allotment", "Beds · Allotment"]
    assert "Review · Allotment" in titles
    assert "Plots · Allotment" in titles and "Import a list · Allotment" in titles
    assert titles[-1] == "Allotment"  # nobody is chosen yet, or there is no household


def test_the_page_sets_it_for_the_view_that_is_open() -> None:
    page = (WEB / "app" / "page.tsx").read_text()
    assert "const title = titleOf(first ? null : view, called);" in page
    assert "document.title = title;\n  }, [title]);" in page
