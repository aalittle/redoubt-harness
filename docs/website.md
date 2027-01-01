# The website

`site/` is the public website, https://aalittle.github.io/redoubt-harness/. It is one HTML file with its pictures, its font and three.js beside it. Nothing builds it, and it loads nothing from another site, so a visitor's browser talks to GitHub Pages only.

## Change it

Edit `site/index.html`, and look at it with `python3 -m http.server --directory site`. Merging to `main` publishes it, through `.github/workflows/website.yml`. `tests/test_website.py` checks that its links into this repository lead to files that exist, and that it loads nothing from elsewhere.

Some numbers on the page are typed in: the decision records, the scores and the version. Check them when `docs/evals.md` or the version changes. Pictures show made-up records only. `hub-home` and `paint-answer` are pictures of the app. `hub-finance` and `hub-chat` are designs, and the page says so: replace them when those parts can be used.

## Turn it on, once

In the repository's settings, under Pages, choose **GitHub Actions** as the source. Then run the Website workflow from the Actions tab, unless a merge has just started it.

## What is not ours

| File | From | License |
|---|---|---|
| `site/three.min.js` | three.js 0.149.0 | MIT, named at the top of the file |
| `site/fonts/mona-sans.woff2` | Mona Sans, the Latin letters, from Google Fonts | SIL Open Font License 1.1, in `site/fonts/LICENSE.txt` |
