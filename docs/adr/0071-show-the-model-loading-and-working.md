# ADR 0071: The page shows the model loading, then working

Status: accepted, Dec 31, 2026 (#251). Adds to ADR 0039 and ADR 0051.

## Context

The model takes a while to load, and then minutes to read many stores. The page said both in one line of text. Until the first round came back nothing changed, so a slow start looked like a page that had stopped. The line also said that the model had to load when it was in memory already.

## Decision

1. **One display for every wait for the model**, `ModelProgress` in `web/src/Progress.tsx`: two steps, a bar, a sentence, and what the screen puts below, such as **Stop**.
2. **The server says whether the model is in memory** (`GET /api/model`). It takes no lock, so it answers while the model loads. The page asks each second until it is loaded.
3. **While it loads, the bar moves and the seconds count.** `mlx-lm` doesn't say how far it is, so no percentage is shown.
4. **While it works, the bar fills only by what is done.** The round that is running is a paler part ahead of it. It never creeps forward by itself. Work with no count, such as reading one sentence, only moves.
5. **The time left goes by the latest rounds**, at most six. It is shown from the second round on, because the first can hold the loading.
6. **The steps have shapes and words**, not only colours. With reduced motion set, nothing moves. A screen reader hears each sentence once, and not the seconds.

## Rejected

- **A percentage for loading, from how long it took before.** It would be a guess drawn as a fact, and wrong whenever the Mac is busy.
- **Sending the stage with each round's reply.** The first reply comes after the loading is over.

## Consequences

- One more small request each second, only while the model loads.
- If the model fails to load, the display stays on the first step until the round ends and the reason is shown.
