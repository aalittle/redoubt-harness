# ADR 0155: A second Claude reviews each pull request

Status: accepted, Dec 31, 2026 (#52).

## Context

The session that writes a change here also reviews it. It knows what it meant, so it reads past what it did. A fresh reviewer was asked for only at security boundaries and published numbers, and what it found was seldom written on the pull request.

The repository is meant to be public. Then anyone can open a pull request or comment on one, and the review runs on one person's Claude subscription.

## Decision

1. **Each pull request gets one review, by a Claude that starts from the change alone.** A label asks for another. One for each push would cost usage and repeat itself.
2. **A finding needs a trigger, evidence and the smallest fix, or it is left out.** At most 8.
3. **A person decides on every finding.** The review approves nothing and blocks nothing. Fixes are made on the maintainer's computer, by `/address-review`, because the sandbox's tests need a Mac.
4. **The reviewer only reads.** It gets three tools, `Read`, `Grep` and `Glob`, the checkout, and a folder with the change. It has no GitHub token.
5. **Code posts what it found.** A second job, which has no Claude token, takes the answer as untrusted data: it cuts it to 8, numbers it, puts each on a line that GitHub accepts, and makes mentions, images, links and HTML inert.
6. **Forks get no review.** The workflow uses `pull_request`, never `pull_request_target`, and runs only for branches of this repository.

## Rejected

- **`anthropics/claude-code-action`.** It is the usual way, and it would work. It keeps a GitHub token that can write in the same process as Claude, the model posts its own comments, and by default it loads the repository's settings, whose Stop hook runs code from the change. Its app also asks for more rights than a review needs. Calling Claude Code directly needs no app, and what is left to trust is one list of options.
- **Letting the reviewer run the tests.** It could prove a finding. But code from the change would then run beside the token, and CI runs the tests already.
- **Anthropic's Code Review.** It is for Team and Enterprise plans.

## Consequences

- A finding is reasoned, not run. `/address-review` checks that it is real before it changes anything.
- Text in a change can still sway what the reviewer says. It can't do more than that.
- The version of Claude Code and the model are fixed in the workflow, and somebody has to raise them.
- The token lasts a year. When it ends, the check fails and says so.
