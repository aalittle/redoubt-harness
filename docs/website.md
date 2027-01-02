# The website

`site/` is the public website, https://aalittle.github.io/redoubt-harness/. Its first page is one HTML file with its pictures, its font and three.js beside it. Nothing builds that page, and it loads nothing from another site, so a visitor's browser talks to GitHub Pages only.

## Change it

Edit `site/index.html`, and look at it with `python3 -m http.server --directory site`. Merging to `main` publishes it, through `.github/workflows/website.yml`. `tests/test_website.py` checks that its links into this repository lead to files that exist, and that it loads nothing from elsewhere.

Some numbers on the page are typed in: the decision records, the scores and the version. Check them when `docs/evals.md` or the version changes. Pictures show made-up records only. `hub-chat`, `hub-home` and `paint-answer` are pictures of the app. `hub-finance` is a design, and the page says so: replace it when that app can be used.

Up to 900 px wide, the fort is at the top of the page and scrolls away with it. The script moves it to `#near`, where it stays beside the questions about its walls and shows only the label of the wall that stops something. `tests/browser/test_website_phone.py` checks that.

## The demo

`demo/` on the website is Redoubt Home with a made-up house, and no server behind it ([ADR 0186](adr/0186-the-demo-is-the-apps-own-page.md)). It is made when the site is published, and isn't in the repository. To look at it, with Postgres running:

```bash
uv run python web/build.py
uv run python scripts/website_demo.py --at /demo/
python3 -m http.server --directory site     # then open http://localhost:8000/demo/
```

| File | What it is |
|---|---|
| `scripts/website_demo.py` | Starts a real Redoubt and writes down what each page says, before and after each change |
| `web/demo/answers.json` | What Gemma answered, and the changes that it proposed. Made by the same script |
| `web/demo/demo.js` | Gives the recordings back to the page in the browser |
| `web/demo/demo.css` | Hides the fields for a question of one's own |
| `web/demo/index.html` | The line above the app that says what it is |

Ask the model again when the questions change, or when its answers say what the app no longer does. Choose a model first, as in [the runbook](runbook.md), and read each answer before you commit it:

```bash
uv run python scripts/website_demo.py answers
```

`tests/browser/test_website_demo.py` goes through the demo in a browser on every pull request. If a page asks for something that isn't recorded, it fails.

## The logo

`site/logo/` holds the logo of Redoubt: a star fort at an angle, with the building in its yard.

| File | For |
|---|---|
| `redoubt-logo.svg`, `redoubt-logo-on-dark.svg` | 40 px and larger |
| `redoubt-logo-small.svg`, `redoubt-logo-small-on-dark.svg` | Smaller than 40 px: no chimneys, thicker walls |
| `redoubt-logo-small-one-color.svg` | Where it takes the color of the text beside it |
| `tab.svg`, `touch.png` | The browser tab, in light and dark, and a phone's home screen |

## Turn it on, once

In the repository's settings, under Pages, choose **GitHub Actions** as the source. Then run the Website workflow from the Actions tab, unless a merge has just started it.

## What is not ours

| File | From | License |
|---|---|---|
| `site/three.min.js` | three.js 0.149.0 | MIT, named at the top of the file |
| `site/fonts/mona-sans.woff2` | Mona Sans, the Latin letters, from Google Fonts | SIL Open Font License 1.1, in `site/fonts/LICENSE.txt` |
