"""Rules about the page's source. The page is built by another toolchain, so these read its files.

The server's policy would stop most of what these forbid. This is the first line, not the only one.
"""

import json
import re
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import get_args

import pytest

from redoubt.trace import Blocked, TraceEvent

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
SOURCES = sorted((WEB / "src").rglob("*.ts*"))

# Each of these can turn text into markup, code or a request to another site.
FORBIDDEN = re.compile(
    r"dangerouslySetInnerHTML|innerHTML|outerHTML|insertAdjacentHTML|document\.write|srcDoc"
    r"|\beval\(|new Function|javascript:|<img|<iframe|<script|markdown|localStorage|sessionStorage",
    re.IGNORECASE,
)


def forbidden_in(text: str) -> list[str]:
    return FORBIDDEN.findall(text)


def clashes(files: Sequence[str]) -> list[set[str]]:
    """Names that a Mac takes for one, because its disk ignores case. An import leaves out the
    ending, so `Check.tsx` and `check.ts` clash too."""
    named: dict[str, set[str]] = {}
    for file in files:
        path = Path(file)
        for one in (path, *path.parents, path.with_suffix("")):
            named.setdefault(str(one).casefold(), set()).add(str(one))
    return [names for names in named.values() if len(names) > 1]


def test_no_two_names_differ_only_by_case() -> None:
    """GitHub's checks run on Linux, where they are two, so nothing else there would notice."""
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    files = listed.stdout.splitlines()
    assert "web/src/Past.tsx" in files
    assert clashes(files) == []
    assert clashes(["src/Check.tsx", "src/check.ts"]) == [{"src/Check", "src/check"}]
    assert clashes(["Docs/a.md", "docs/b.md"]) == [{"Docs", "docs"}]


def test_the_page_never_renders_data_as_markup() -> None:
    assert len(SOURCES) >= 8
    for path in SOURCES:
        kept = ["localStorage"] * 2 if path.name == "beside.ts" else []
        assert forbidden_in(path.read_text()) == kept, path
    assert forbidden_in("<p dangerouslySetInnerHTML={x} />") == ["dangerouslySetInnerHTML"]


def test_the_browser_keeps_only_whether_the_chat_is_hidden() -> None:
    """Records stay on the server. This is one of two words, and no more can be kept beside it."""
    source = (WEB / "src" / "beside.ts").read_text()
    assert re.findall(r"localStorage\.[^;]*", source) == [
        'localStorage.getItem(KEPT) !== "hidden"',
        'localStorage.setItem(KEPT, open ? "shown" : "hidden")',
    ]
    assert 'const KEPT = "redoubt.chat";' in source


def test_every_link_goes_to_our_own_docs_or_stays_on_the_page() -> None:
    links = [m for p in SOURCES for m in re.findall(r"href=(\S+)", p.read_text())]
    # The one in <Info> is REPO + a path from docs.json, never from data. One skips the places.
    # Those, their tabs and the way back are in this page: what `address` returns starts with "#/",
    # whatever the name is.
    here = ["{back.to}>Back", "{to(one)}", "{to(run)}", "{to(views[0]"]
    # And the brand and the names in the bar, each to the chat or to an app under /apps/, by the
    # name that the server gave it.
    bar = ["{to}", "{now?.to", '"#main"', '"#main"', "{REPO"]
    assert sorted(links) == sorted([*bar, *here])
    apps = (WEB / "src" / "Apps.tsx").read_text()
    assert re.findall(r"\bto: ([^,]+),", apps) == ["CHAT", "`/apps/${name}/`"]
    assert 'href={now?.to ?? "/"}' in apps
    assert 'export const CHAT = "/chat/";' in (WEB / "src" / "places.ts").read_text()
    page = (WEB / "src" / "app" / "page.tsx").read_text()
    assert (
        "const way = ({ name, parts }: View) => address({" in page and page.count("to={way}") == 2
    )
    assert "const again = ({ id }: Run) => address({" in page  # what {to(run)} gets
    places = (WEB / "src" / "places.ts").read_text()
    assert 'const START = "#/";' in places
    assert 'return START + names.map((name) => encodeURIComponent(name ?? "")).join("/");' in places
    urls = [u for p in SOURCES for u in re.findall(r"https?://[^\"'`\s]+", p.read_text())]
    assert urls == ["https://github.com/aalittle/redoubt-harness/blob/main/"]


def test_only_these_packages_and_all_pinned() -> None:
    package = json.loads((WEB / "package.json").read_text())
    assert set(package["dependencies"]) == {
        "@fontsource-variable/hanken-grotesk",  # a font, so the page asks no other site for one
        "@fontsource-variable/newsreader",  # for words from 18 px, for the same reason
        "next",
        "react",
        "react-dom",
    }
    assert set(package["devDependencies"]) == {
        "@jridgewell/trace-mapping",  # with the next one, for web/coverage.mjs (ADR 0181)
        "@types/node",
        "@types/react",
        "monocart-coverage-reports",
        "typescript",
    }
    for version in [*package["dependencies"].values(), *package["devDependencies"].values()]:
        assert re.fullmatch(r"\d+\.\d+\.\d+", version), version
    locked = json.loads((WEB / "package-lock.json").read_text())["packages"]
    for name, entry in locked.items():
        if name:
            assert entry["resolved"].startswith("https://registry.npmjs.org/"), name
            assert entry["integrity"].startswith("sha512-"), name


def test_the_styles_ask_no_other_site_for_anything() -> None:
    styles = sorted((WEB / "src").rglob("*.css"))
    assert styles
    for path in styles:
        assert re.findall(r"url\(|@import|https?:", path.read_text()) == [], path


def test_no_effect_returns_a_value_by_accident() -> None:
    """React calls what an effect returns as its clean-up. `useEffect(() => x.scrollIntoView())`
    returned a promise in newer browsers, and the second question took the whole page down."""
    for path in SOURCES:
        text = re.sub(r"//.*", "", path.read_text())
        effects = re.findall(r"useEffect\(\(\) => \{\n(.*?)\n  \}, \[", text, re.DOTALL)
        assert len(effects) == len(re.findall(r"useEffect\(", text)), path  # no other form
        for effect in effects:
            assert re.findall(r"\breturn (?!\(\) =>)", effect) == [], path


# What the finance pack is about. The page must get such words from the pack (ADR 0028).
DOMAIN = re.compile(
    r"\b(?:spen[dt]|spending|categor(?:y|ies)|transactions?|merchants?|banks?|grocer(?:y|ies)"
    r"|purchases?|financ(?:e|ial)|accounts?|refunds?|transfers?|income|stores?)\b",
    re.IGNORECASE,
)


def test_the_page_has_no_words_for_what_the_data_is_about() -> None:
    """The next pack would get them too. An import rule can't see this, so it reads the source."""
    docs = json.loads((WEB / "src" / "docs.json").read_text())
    texts = {f"docs.json {name}": entry["text"] for name, entry in docs.items()}
    # How much of a model's budget is spent is the harness's own subject.
    texts["docs.json budget"] = texts["docs.json budget"].replace("has been spent", "")
    texts |= {path.name: path.read_text() for path in SOURCES}
    for name, text in texts.items():
        assert DOMAIN.findall(text) == [], name
    assert DOMAIN.findall("Every transaction has a category") == ["transaction", "category"]


def slug(heading: str) -> str:
    """The anchor GitHub gives a heading."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).strip().replace(" ", "-")


def test_every_element_explained_in_the_page_links_to_a_real_heading() -> None:
    docs = json.loads((WEB / "src" / "docs.json").read_text())
    for name, entry in docs.items():
        file, _, anchor = entry["doc"].partition("#")
        text = (ROOT / file).read_text()
        headings = {slug(line.lstrip("#")) for line in text.splitlines() if line.startswith("#")}
        assert not anchor or anchor in headings, f"{name}: {entry['doc']}"
    used = {m for p in SOURCES for m in re.findall(r'about="(\w+)"', p.read_text())}
    assert used <= set(docs)

    union = get_args(TraceEvent)[0]  # TraceEvent is Annotated[A | B | ..., ...]
    types = {event.model_fields["type"].default for event in get_args(union)}
    assert len(types) >= 15 and types <= set(docs)


def test_the_proof_explains_each_promise_and_each_kind_of_refusal() -> None:
    docs = json.loads((WEB / "src" / "docs.json").read_text())
    assert {f"promise_{name}" for name in ("approval", "cloud", "blocked")} <= set(docs)
    proof = (WEB / "src" / "Proof.tsx").read_text()
    table = proof.split("const REFUSED")[1].split("};")[0]
    kinds = get_args(Blocked.model_fields["what"].annotation)
    assert set(re.findall(r"^  (\w+):", table, re.MULTILINE)) == set(kinds)


# The figures and steps that an "i" stands beside. What explains a page is in its closed line.
BESIDE = {
    *("inquiry", "model_call", "route"),  # figures
    *(
        "general",
        "file_layout",
        "folder",
        "follow_up",
        "import",
        "queue",
        "reading",
    ),  # steps
    *("signature", "starting", "trace", "trouble"),
}


def test_an_i_stands_only_beside_a_figure_or_a_step_and_nothing_lost_its_explanation() -> None:
    """ADR 0137. What had an "i" and has none now is in the `Ending` of its page."""
    text = "".join(path.read_text() for path in SOURCES)
    assert set(re.findall(r'<(?:Info|Heading|Top|Fact)\b[^>]*?about="(\w+)"', text)) == BESIDE
    docs = json.loads((WEB / "src" / "docs.json").read_text())
    types = {event.model_fields["type"].default for event in get_args(get_args(TraceEvent)[0])}
    ended = set[str]()
    for given in re.findall(r"<Ending\b.*?about=\{(.*?)\} />", text, re.DOTALL):
        ended |= set(re.findall(r'"(\w+)"', given))
    figures = (WEB / "src" / "Figures.tsx").read_text()
    kinds = figures.split("const OF:")[1].split("/** A screen's blocks")[0]
    ended |= set(re.findall(r'"(\w+)"', kinds))
    promises = {f"promise_{name}" for name in ("approval", "cloud", "blocked")}
    assert set(docs) - BESIDE - types - ended - promises == set()


def test_a_page_ends_with_one_closed_line_and_the_promises() -> None:
    shared = (WEB / "src" / "shared.tsx").read_text()
    ending = shared.split("export function Ending(")[1].split("\n}\n")[0]
    assert '<details className="page-end">' in ending
    for name in ("Figures", "Letter", "Review", "Taught", "Agent"):
        assert "<Ending" in (WEB / "src" / f"{name}.tsx").read_text(), name
    for path in SOURCES:
        if path.name != "shared.tsx":
            assert "What this leaves out" not in path.read_text(), path.name
    page = (WEB / "src" / "app" / "page.tsx").read_text()
    # A promise that fails stands above every page, unless the banner says what is wrong already.
    assert "member && trouble === null && <Unkept" in page
    assert page.index("<Unkept") < page.index("<main ") < page.index("<Promised")
    assert "member && part !== LIMITS && <Promised" in page


def test_the_page_never_claims_that_nothing_left_the_computer() -> None:
    """Network traffic is not recorded, so nobody could check it."""
    for path in [*SOURCES, WEB / "src" / "docs.json"]:
        text = path.read_text().lower().replace("does not say that nothing left", "")
        assert (
            re.findall(r"(?:nothing|never|no data)\W+(?:\w+\W+)?(?:left|leaves|leave)\b", text)
            == []
        ), path


def test_the_page_does_not_say_no_model_ran_beside_a_models_guess() -> None:
    """Fixed checks can pick the reasons while the model guesses what belongs together (#36)."""
    source = " ".join((WEB / "src" / "Why.tsx").read_text().split())
    assert "with no model" not in source and "nobody has picked" not in source
    assert "found.causes.some((cause) => cause.guess) ? " in source
    assert "The model on this computer only guessed what belongs together" in source


def test_the_page_uses_the_links_between_traces() -> None:
    """Without these the server's links would work and nobody could follow one. This only sees that
    the code is there. Whether it does the right thing was tried by hand, in a browser."""
    ask, review, proof, trace = (
        (WEB / "src" / f"{name}.tsx").read_text() for name in ("Ask", "Review", "Proof", "Trace")
    )
    assert "{ question, corrections, corrects }" in ask
    assert "onFirst(first)" in ask and "run?.corrects" in ask
    assert "onSteps({ id: proposal.id" in review
    assert "onRun({ id: item.id, change:" in proof
    assert "[id, tries, fresh]" in trace  # a decided change is read again


def test_a_chart_has_its_numbers_in_a_table() -> None:
    assert "<Numbers" in (ROOT / "web/src/Past.tsx").read_text()
    assert "<Numbers" in (ROOT / "web/src/Bars.tsx").read_text()
    flow = (ROOT / "web/src/Flow.tsx").read_text()
    assert "<Numbers" in flow and "block.size > 0 &&" in flow  # nothing is no band, and no post


def test_the_letter_gives_an_owner_the_buttons_on_its_rows_and_paragraphs() -> None:
    letter = (WEB / "src" / "Letter.tsx").read_text()
    assert "<Unfolding pick={null} shown={shown} around={around}>" in letter
    figures = (WEB / "src" / "Figures.tsx").read_text()
    (rows,) = re.findall(r"<Rows\n(.*?)/>", figures, re.DOTALL)  # one place draws them
    assert "owner={owner}" in rows and "asked={asked}" in rows
    assert "around.owner && block.ways.length > 0 && <Ways" in letter
    assert "<Taught " in letter


def test_years_in_a_column_chart_stay_apart_on_a_phone() -> None:
    """The first letter is enough for a month. Of a year it is always 2."""
    past = (WEB / "src" / "Past.tsx").read_text()
    assert r"/^\d+$/.test(short) ? [short.slice(0, -2), short.slice(-2)" in past
    assert "block.steps.length <= FEW" in past and "const FEW = 3;" in past
    styles = (WEB / "src" / "app" / "globals.css").read_text()
    assert ".past:not(.few) .over, .past:not(.few) .when > span { display: none; }" in styles


def test_every_page_draws_a_paragraphs_first_words_and_its_buttons() -> None:
    """A page that left them out would say "Choose one" with nothing to choose."""
    figures = " ".join((WEB / "src" / "Figures.tsx").read_text().split())
    sentences = figures.split("function Passage(")[1].split("function ")[0]
    assert "start={block.start}" in sentences
    assert "{owner && block.ways.length > 0 && <Ways ways={block.ways}" in sentences
    drawn = figures.replace(sentences, "")
    assert "block={led}" in drawn and "said={led.said}" not in drawn  # the one above the filters
    assert "said={block.said}" not in drawn  # and those among the blocks
    assert drawn.count("<Passage block={block.about} around={around} />") == 2  # an inquiry's
    # An error beside the buttons outlives the new figures that come right after it.
    assert "run_id" not in "".join(re.findall(r"<Passage key=.*?/>", drawn))
    ways = (WEB / "src" / "Ways.tsx").read_text()
    assert "useMeant(" in ways and "meant() && void act(" in ways
    told = (WEB / "src" / "Told.tsx").read_text()
    assert "<strong>{start}</strong>" in told and "{children}" in told


def test_a_row_with_a_closer_look_opens_it_on_every_page() -> None:
    """It goes as to another screen, so that the page has a way back to the row."""
    figures = " ".join((WEB / "src" / "Figures.tsx").read_text().split())
    assert "onCloser={around.onGo && " in figures
    assert "around.onGo?.({ screen: around.name, pick: to }, place)" in figures
    # A list where only some rows have one is drawn with room for the button.
    assert "row.details.length > 0 || row.pick !== null" in figures
    assert "item.pick !== null && onCloser ? ( <Look " in figures
    # The way back finds the row by its list and pick, because rows can share a question.
    look = figures.split("function Look(")[1].split("function ")[0]
    assert "const place = `${list}: ${pick}`" in look
    assert "data-question={place} onClick={() => onCloser(pick, place)}" in look
    # The rows behind the list stay, and so does the part of a bar that isn't settled.
    described = figures.split("<Described")[1].split("</section>")[0]
    assert "<SeeRows question={block.question} wide />" in described
    assert figures.count('className="maybe"') == 2


def test_the_letter_outlives_a_look_at_another_view() -> None:
    """It is hidden and not removed. What is removed starts again when it is next opened, such as an
    answer: it is worked out again, from its address."""
    letter = (WEB / "src" / "Letter.tsx").read_text()
    assert '<article className="sheet" hidden={!home}>' in letter


def test_an_open_review_looks_again_when_something_is_asked_for() -> None:
    letter = (WEB / "src" / "Letter.tsx").read_text()
    assert "news={changes + askedFor}" in letter and "setAskedFor((n) => n + 1)" in letter
    assert "[load, news]" in (WEB / "src" / "Review.tsx").read_text()


ADDRESS = """
import { addressOf } from "./web/src/api.ts";
const given = JSON.parse(process.argv[1]);
console.log(JSON.stringify(given.map(([path, page]) => addressOf(path, page))));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_the_page_of_an_app_asks_about_that_app() -> None:
    given = [
        ["/api/runs", "/"],
        ["/api/runs", "/apps/garden/"],
        ["/api/look?pick=/api/x", "/apps/garden"],
        ["/api/runs", "/apps/"],
        ["/api/runs", "/apps/a/b/"],
        ["/api/apps/attic/forms/undo", "/apps/garden/"],  # it names an app itself
        ["/api/apps", "/apps/garden/"],
    ]
    command = ["node", "--experimental-strip-types", "--no-warnings", "--input-type=module"]
    ran = subprocess.run(
        [*command, "-e", ADDRESS, json.dumps(given)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ran.returncode == 0, ran.stderr
    assert json.loads(ran.stdout) == [
        "/api/runs",
        "/api/apps/garden/runs",
        "/api/apps/garden/look?pick=/api/x",
        "/api/runs",
        "/api/runs",
        "/api/apps/attic/forms/undo",
        "/api/apps/garden/apps",
    ]


LEAVING = """
const sent = [];
let answers = [];
globalThis.location = { pathname: "/apps/garden/" };
globalThis.fetch = (path) => {
  sent.push(path);
  return new Promise((done) => answers.push(() => done({ ok: true, json: async () => ({}) })));
};
const { enter, get, post, quiet } = await import("./web/src/api.ts");
const pause = () => new Promise((done) => setTimeout(done, 30));
let left = false;
void post("/api/forms/water").then(() => post("/api/proposals/1/approve"));
const gone = quiet().then(() => (left = true));
const seen = [];
for (let i = 0; i < 2; i++) {
  await pause();
  seen.push(left); // something is still on its way
  answers.shift()();
}
await gone;
let heard = false;
void get("/api/late").then(() => get("/api/later")).finally(() => (heard = true));
enter("/apps/house/");
answers.shift()();
await pause();
void get("/api/screens");
await pause();
void get("/api/slow"); // a request that takes minutes
enter("/apps/garden/");
const start = Date.now();
await quiet();
const waited = Date.now() - start > 500; // for what is not this app's any more
answers.at(-1)();
await pause();
left = false;
void post("/api/forms/water");
void quiet().then(() => (left = true));
await pause();
seen.push(left); // the slow one's end is not taken for this one's
console.log(JSON.stringify({ sent, seen, heard, waited }));
process.exit(0);
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_what_an_app_still_saves_goes_to_that_app_and_nothing_of_it_to_the_next() -> None:
    command = ["node", "--experimental-strip-types", "--no-warnings", "--input-type=module"]
    ran = subprocess.run(
        [*command, "-e", LEAVING], cwd=ROOT, capture_output=True, text=True, timeout=60
    )
    assert ran.returncode == 0, ran.stderr
    assert json.loads(ran.stdout) == {
        "sent": [
            "/api/apps/garden/forms/water",
            "/api/apps/garden/proposals/1/approve",
            "/api/apps/garden/late",
            "/api/apps/house/screens",
            "/api/apps/house/slow",
            "/api/apps/garden/forms/water",
        ],
        "seen": [False, False, False],
        "heard": False,
        "waited": False,
    }


def test_a_page_that_is_gone_moves_nothing_and_a_new_one_knows_what_is_wrong() -> None:
    place = (WEB / "src" / "usePlace.ts").read_text()
    for way in ("const go = (next: Place) => {", "const stay = (next: Place) => {"):
        assert place.split(way)[1].lstrip().startswith("if (gone.current) return;")
    page = (WEB / "src" / "app" / "page.tsx").read_text()
    assert "remark(" not in page  # which would write the address with no such check
    assert "useState(troubleNow)" in (WEB / "src" / "Banner.tsx").read_text()
    # "/" is the first app, also for a page that was loaded at another one's address.
    assert 'setFirst(all[0]?.name ?? "")' in (WEB / "src" / "Apps.tsx").read_text()


def test_the_bar_is_links_and_names_are_only_where_there_is_more_than_one() -> None:
    bar = (WEB / "src" / "Apps.tsx").read_text()
    page = (WEB / "src" / "app" / "page.tsx").read_text()
    assert "{(all.length > 1 || member) && (" in bar and "return null" not in bar
    assert "to: `/apps/${name}/`" in bar and "<a href={to}" in bar
    assert "event.metaKey || event.ctrlKey" in bar
    # The last app's page is gone before the page is the next one's.
    assert bar.index("void quiet().then") < bar.index("enter(next &&") < bar.index("setApp(next);")
    assert "{app !== null && app !== CHAT && <InApp key={app}" in page
    assert "text={draft.of === member.id ? draft.text : " in page  # and nobody else's
    adding = (WEB / "src" / "adding.ts").read_text()
    reads = adding.index("data: await read(file)")
    assert reads < adding.index("if (gone.current) return;") < adding.index('("/api/import", body')


TIME_LEFT = """
import { timeLeft } from "./web/src/timeleft.ts";
const given = JSON.parse(process.argv[1]);
console.log(JSON.stringify(given.map(([marks, of]) => timeLeft(marks, of))));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_the_bar_and_the_tab_have_the_same_logo() -> None:
    """Next.js puts `icon.svg` and `apple-icon.png` into the page's head by their names."""
    bar, tab = ((WEB / "src" / name).read_text() for name in ("Mark.tsx", "app/icon.svg"))
    shapes = re.findall(r'\bd="([^"]+)"', bar)
    assert len(shapes) == 4 and shapes == re.findall(r'\bd="([^"]+)"', tab)
    assert "prefers-color-scheme:dark" in tab  # black walls are lost on a dark tab
    assert (WEB / "src/app/apple-icon.png").read_bytes().startswith(b"\x89PNG")


def test_the_time_left_goes_by_the_rounds_and_not_by_the_loading() -> None:
    first = {"asked": 10, "at": 60_000}  # it loaded for most of that minute
    given = json.dumps(
        [
            [[], 160],
            [[first], 160],
            [[first, {"asked": 20, "at": 70_000}], 160],  # 10 seconds for 10, and 140 to go
            [[first, {"asked": 20, "at": 70_000}], 80],
            [[first, {"asked": 20, "at": 70_000}], 40],
            [[first, {"asked": 20, "at": 70_000}], 20],
        ]
    )
    command = ["node", "--experimental-strip-types", "--no-warnings", "--input-type=module"]
    ran = subprocess.run(
        [*command, "-e", TIME_LEFT, given], cwd=ROOT, capture_output=True, text=True, timeout=60
    )
    assert ran.returncode == 0, ran.stderr
    assert json.loads(ran.stdout) == [
        "",
        "",
        "About 2 minutes left",
        "About 1 minute left",
        "Less than a minute left",
        "",
    ]


def test_every_wait_for_the_model_is_drawn_the_same_and_can_hold_still() -> None:
    for name in ("Review", "Starting"):
        assert "<ModelProgress\n" in (WEB / "src" / f"{name}.tsx").read_text(), name
    styles = (WEB / "src" / "app" / "globals.css").read_text()
    still = re.sub(
        r"@media \(prefers-reduced-motion: no-preference\) \{\n.*?\n\}", "", styles, flags=re.DOTALL
    )
    # One fades in where the moment would move. It is short, and nothing travels.
    still = still.replace(".closed > .needs.none { animation: appear 0.2s; }", "")
    assert "@keyframes appear { from { opacity: 0; } }" in styles
    assert "animation:" in styles and "animation:" not in still


def test_the_help_names_labels_that_the_page_shows() -> None:
    """It once spoke of findings marked "Calculated", long after no label said that."""
    text = json.loads((WEB / "src" / "docs.json").read_text())["inquiry"]["text"]
    labels = (WEB / "src" / "messages.tsx").read_text().split("export const By")[1].split("\n);")[0]
    named = re.findall("“(.+?)”", text)
    assert named and all(f'"{name}"' in labels for name in named), named
    guide = (ROOT / "docs" / "page.md").read_text()
    assert all(f'"{name}"' in guide for name in named)
