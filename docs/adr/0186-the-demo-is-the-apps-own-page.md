# ADR 0186: The website's demo is the app's own page, with recorded replies

Status: accepted, Jan 1, 2027 (#199).

## Context

The website shows pictures of Redoubt. To press anything, somebody has to install it. A demo lets them ask a question and approve a change in a minute. A demo that is made by hand looks like the app on the day it is made, and then gets older than the app.

## Decision

- **The page is the one that `web/build.py` makes.** Every request that the page sends goes through one `fetch` in `web/src/api.ts`. In the demo, `web/demo/demo.js` takes the place of `fetch` and answers from recordings. Nothing in `web/src/` knows about the demo.
- **What the pages say is recorded when the website is published.** `scripts/website_demo.py` starts a real Redoubt with the made-up house, makes each change that a visitor can make, in every combination, and writes down every page after each. So the pages can't be older than the app. Only these recordings say what an amount or a page is: `demo.js` counts nothing but what waits for approval.
- **What the model says is in the repository**, in `web/demo/answers.json`, with every step. It is from Gemma 4 E4B, and no word of it is changed. A model takes minutes on the computers that publish the site, and says something else each time.
- **The questions were chosen for it.** Gemma was asked 11, and the demo has the 8 that it answered well. Dropped: what to tell a plumber (it printed its own notes), what all the repairs cost (it missed the estimates), and which repair comes first (the same answer as another question). "What should be fixed first?" was asked twice, and the demo has the second answer: the first chose work that wasn't due. How often Gemma is right is in [evals.md](../evals.md), not in the demo.
- **The day is fixed**: the one on which the model answered. The answers name days, and the pages have to agree with them.
- **It offers only what it can answer.** The field for a question of one's own is hidden. A change that is not recorded is refused, and the page says so.
- **The browser refuses every request but those for the demo's own files**, by a policy in the page (`connect-src 'none'`).
- **The demo says that it is one**, above the app: the house is made up and the answers are recorded.

## What it costs

The Website workflow needs Postgres and builds the page, so it takes minutes and not seconds. It runs after every merge that changes the app. A job that can't publish does all of it, and another publishes the files.

## Rejected

- **A copy of the screens, made for the demo.** It would say what we remember of the app.
- **Redoubt itself in the browser**, with Python and Postgres as WebAssembly. Every change would work, but it is tens of megabytes to download, and a second way to run Redoubt that somebody has to keep working.
- **Recordings in the repository.** Each change of a page would then need them made again in its pull request.
- **A server that visitors share.** It costs money, and it can be attacked.
