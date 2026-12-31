# What a review looks for here

The automated reviewer reads this file before it looks at a pull request ([how that works](docs/pull-request-reviews.md)). It reads the copy on `main`, so a change to this file counts only after it is merged.

## Look hardest at

- The rules in `CLAUDE.md` that must never break. A way around one is always `high`.
- A write that skips approval, and an approval that covers more than the person saw.
- Text from a tool, a file, a note or a model that reaches a prompt as an instruction, or the page as anything but plain text.
- One member who can see another's notes or runs.
- A decision that leaves no trace event.
- A security test that would still pass without the control it names.
- A number in the docs that the change makes wrong.

## Leave out

- Generated Python on Linux. It runs only in macOS's sandbox (ADR 0024), and the tests that need it skip elsewhere. `.github/workflows/sandbox.yml` runs them.

## Settled

Decisions that hold for later pull requests too. One line each: what not to report, the reason, and the pull request where it was decided.

None yet.
