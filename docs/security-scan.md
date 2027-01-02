# Security scan of redoubt-harness

Seven standard scanning tools, run once on December 31, 2026, on `main` at commit `6bfe42e` and its full history. This is not an audit, and no outside firm has reviewed the security.

Claude wrote most of this code, so the scan was for a view that isn't Claude's. Claude ran the tools and sorted the results. So the tools' own counts come first, and Claude's reading of them is apart, with a reason for each kind that you can check. Line numbers are those of that commit.

## What the scanners reported

155 findings, most of them warnings about a pattern and not a known fault.

| Scanner | What it checked | Result |
|---|---|---|
| Semgrep 1.190.0 (free rules, 15 sets) | `src`, `examples`, `scripts`, `web`, `.github` and `compose.yaml` (234 files); `tests` with 3 of the sets | 1 warning |
| Bandit 1.9.4 | Python in `src`, `examples`, `scripts` and `web/build.py` (22,250 lines) | 0 high, 24 medium, 64 low |
| ESLint 9.39.5, with the plugins security 4.2.1 and no-unsanitized 4.1.5 | The page's code in `web/src` | 50 warnings, 0 for unsafe HTML |
| pip-audit | All 63 pinned Python packages, Mac-only ones included | 1 known problem |
| npm audit | The page's packages | 0 |
| gitleaks | 118 commits: all 184 in the history, less the merges | 4 possible keys |
| zizmor 1.34.0 (strictest setting, offline) | The 5 GitHub workflows | 0 high, 1 medium, 3 low, 7 informational |

## Claude's reading of each

### Real

- **transformers 5.22.1, CVE-2026-145808 (GHSA-p9cj-vqc4-6qf6).** The problem is in `transformers serve`, which Redoubt never starts. Fixed since: Redoubt uses version 5.25.0 ([issue 85](https://github.com/aalittle/redoubt-harness/issues/85)), and the weekly check of packages no longer passes over it.

### Accurate, and accepted or minor

- **zizmor, medium: a secret used outside a GitHub "environment"** (`adversarial-review.yml:67`). True. It is the Claude token for pull request reviews. Someone needs write access to the repository to reach it. [How Claude reviews pull requests](pull-request-reviews.md) says so.
- **zizmor, low: Claude Code is installed directly in the workflow** (`adversarial-review.yml:55`). True. The version is pinned.
- **zizmor, 2 low and 7 informational:** missing comments on permissions, and jobs without a name. Style only.

### False alarms, and why

- **Bandit, 23 medium: possible SQL injection (B608).** Bandit flags SQL built from pieces of text.
  - 21 of the 23 add only fixed text, or names from the code or an app's code. What a person types goes in as a separate value.
  - `screens.py:201` wraps SQL that an app wrote. In the sample app it can hold the name of a thing in the house, which a person typed. It goes in as quoted text, with its quotes doubled, and the query runs as a read-only database role. `asking.py:139` in the sample app quotes in the same way, and no scanner flagged it.
  - `query_isolation.py:334` runs SQL written by a model on purpose. The control there is a read-only database role, not the text. Bandit can't judge that control. This scan did not test it.
- **Bandit, 1 medium (B310), and Semgrep's only warning: a download from a changeable address** (`scripts/mac_app/build.py:50`). The address is fixed in the code, and the file's SHA-256 is checked before it is opened.
- **Bandit, 32 low: `assert` (B101).** Python can be told to skip these. They state that a value exists or has the right type. None was found to be the only thing guarding a permission.
- **Bandit, 31 low: starting other programs (B404, B603, B607).** Every call passes a list of arguments, and none uses `shell=True`. One, `sandbox.py:127`, runs Python written by a model on purpose. The control there is the Mac's own sandbox, which this scan did not test.
- **Bandit, 1 low: a hard-coded password (B105)** (`db/settings.py`). It is `change-me`, the placeholder in `.env.example`.
- **ESLint, 46: a value looked up by a changeable name.** Lookups in lists and tables of labels. None runs code or writes HTML.
- **ESLint, 4: patterns that could be slow.** Each was timed on hostile text up to 8,000 characters. The slowest took 37 ms.
- **gitleaks, 4: possible keys.** All are the public labels `redoubt/csrf/v1` and `redoubt/cap/v1`, which are not secret.

## What this does not cover

- CodeQL did not run. It follows data through the whole program, which Semgrep's free version and Bandit mostly don't.
- Scanners look for known patterns. They don't check whether the approval step, the members' limits or the prompt-injection defences are right. That needs a person.
- zizmor ran offline, so its checks that ask GitHub did not run.
- The scan read code. It did not attack a running copy.
- Only this repository was scanned, and not the code inside the packages it uses.

## Run it again

From the repository's folder, with the tools installed somewhere else:

```bash
bandit -r src examples scripts web/build.py
semgrep scan --metrics off --disable-nosem --config p/python --config p/security-audit src examples scripts web .github compose.yaml
gitleaks git --log-opts="--all" --redact .
zizmor --offline --persona auditor .github/workflows
(cd web && npm audit --package-lock-only)
uv audit --locked --preview-features audit-command
```

Semgrep's other sets were `owasp-top-ten`, `cwe-top-25`, `secrets`, `github-actions`, `typescript`, `react`, `javascript`, `sql-injection`, `command-injection`, `insecure-transport`, `dockerfile`, `docker-compose` and `supply-chain`. It passes over `tests/` unless that folder is copied under another name. `uv audit` stands in for pip-audit here, because it reads the lock file and so includes what is installed only on a Mac.

ESLint ran on `web/src` with `eslint-plugin-security` and `eslint-plugin-no-unsanitized` at their recommended rules, and with `eval`, `dangerouslySetInnerHTML` and script links turned into errors.
