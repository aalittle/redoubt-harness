# Reviews of pull requests

Claude reads each pull request once, as a reviewer that did not write it, and tries to break it. It posts at most 8 findings on the lines they are about. A person decides on each one, and merges. The reasons for how this is built are in [ADR 0155](adr/0155-a-second-claude-reviews-each-pull-request.md).

## Use it

1. Open a pull request, or mark a draft as ready. Findings arrive as comments, numbered R1, R2 and so on. Each has a trigger, the evidence and the smallest fix. With nothing to report, it says so.
2. Decide. Reply on a finding with `fix` or `ignore: reason`, or say it all at once in the next step.
3. In Claude Code, in this repository, run `/address-review 42`, with the pull request's number. Decisions can go behind it: `/address-review 42 fix R1 R3, ignore R2: intentional, discuss R4`.
4. Claude makes one commit for each fix, runs `scripts/check.sh`, pushes, answers each thread and resolves it. A finding without a decision waits for one.
5. Merge.

Later pushes start no new review. For another one, add the label `re-review`. Its numbers go on from the last, and it sees the earlier findings with the maintainers' answers. The label also works on a draft.

[`REVIEW.md`](../REVIEW.md) says what the reviewer looks for and what is settled. A review reads it from the branch that the pull request goes into, so changing it in a pull request doesn't loosen that pull request's review. The same holds for `CLAUDE.md`. The workflow and `scripts/review/` come from the pull request itself, so read a change to those yourself.

## Set it up

1. On your computer, run `claude setup-token`. It opens the browser and then prints a token that is good for one year. It works with a Claude subscription, and reviews count against that plan's usage.
2. Save it as a secret named `CLAUDE_CODE_OAUTH_TOKEN`: on GitHub, **Settings**, **Secrets and variables**, **Actions**, **New repository secret**. Paste it nowhere else.
3. Create a label named `re-review`.

After a year, or if the token could have leaked, make a new one and replace the secret.

## Who can start one, and what it can reach

| Someone tries to | What stops it |
|---|---|
| Start a review from a fork | The job runs only for branches of this repository. GitHub also gives a fork's pull request no secrets |
| Change this workflow in a fork, to print the token | The same: the changed workflow runs without the secret |
| Start one with a comment | No comment starts anything. The label needs triage rights |
| Steer the reviewer with text in a change | It can still be swayed in what it reports. It has no shell, no network tool, no way to write and no GitHub token, and it can't read outside the checkout and the change. A review approves nothing |
| Steer it with a comment on a public pull request | Only findings and maintainers' answers are passed on |
| Have it post spam | Code posts, not the model: 8 findings at most, with mentions, images, links and HTML made inert |
| Hide code from it with `.gitattributes` | The diff is made without the repository's attributes |
| Have the repository's own hooks run on the token | Settings, hooks, skills and `CLAUDE.md` of the change are not loaded |

Someone who can push a branch here can change the workflow and read the secret. That is so for every secret of a repository. Give write access only to people you would give the token.

## Is it any good?

After the first 10 pull requests, count the findings marked `fix`. If they are under half, tighten `scripts/review/prompt.md` before this goes to other repositories.
