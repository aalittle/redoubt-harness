# ADR 0182: Prompts are checked against the makers' own templates

Status: accepted, Jan 1, 2027 (#184)

## Context

A model reads a prompt well only in the form that its maker trained it on. Redoubt translates to that form for the two models that it runs itself. A mistake there gives no error, and the model only answers worse. Two such mistakes were found by reading bad answers: Gemma was shown a pointer in place of a tool's fields (#70), and Command R7B rarely calls a tool when it is written to through the template in its MLX copy.

The tests that read a real template need files that come with a model, so GitHub skipped them.

## Decision

1. **The same conversations are written twice, by Redoubt and by the maker's own template, and compared.** For Gemma that is the template Google publishes with it. For Command R7B it is [Melody](https://github.com/cohere-ai/melody), Cohere's library for the prompts of its models.
2. **A known difference is listed in the test, by the part of the prompt it is in.** The test takes it back and compares the rest, so it fails on a new one, also in the same part, and on one that is gone.
3. **A second test compares what a model is told of a tool's arguments with the tool itself:** names, descriptions, types, choices, and which are required. A maker's template can lose something too, as Gemma's did with the pointer.
4. **A job on GitHub gets the files without the weights.** It runs when a change could touch a prompt, and each Monday. There a missing file is a failure, not a skip.
5. **No file of a model goes into the repository.** Command R7B's are for non-commercial use.
6. **Google's template is the newest, and everything else is pinned.** The check should hear of a change that Google makes.

## Consequences

- The job depends on Hugging Face. When that is down, the job fails, and running it again is the answer.
- A change by Google can fail a pull request that has nothing to do with it.
- It says that two prompts differ. It can't say which one a model answers better: that takes a score on a Mac.
- Melody, Jinja and `transformers` are in a dependency group of their own, `templates`, which `uv sync` leaves out.
- A model that another program serves is not checked. That program writes the prompt.
