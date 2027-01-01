#!/usr/bin/env bash
# Run every check, list the failures, and exit 1 if there were any.
#
#   scripts/check.sh          everything CI runs
#   scripts/check.sh --fast   lint, format, types and screens only: a few seconds
#
# CI and Claude's Stop hook both run this file, so there is one definition of "the checks pass".
set -u
cd "$(dirname "$0")/.." || exit 1

fast=false
case "${1:-}" in
  "") ;;
  --fast) fast=true ;;
  *) echo "usage: scripts/check.sh [--fast]" >&2; exit 2 ;;
esac

failed=()
check() {
  local name="$1"
  shift
  echo "==> $name"
  "$@" || failed+=("$name")
}

# --locked fails if uv.lock is out of date with pyproject.toml, where a plain sync would quietly
# re-resolve and check different versions. Nothing below means much if this fails, so stop here.
echo "==> dependencies"
uv sync --locked --quiet || { echo "FAILED: dependencies"; exit 1; }

check "lint" uv run --locked ruff check .
check "format" uv run --locked ruff format --check .
check "types" uv run --locked pyright
# Reads the page's source, so it is fast. It fails only on a count that is worse than the baseline.
check "screens" uv run --locked python scripts/ui_check.py web/src --baseline scripts/ui_baseline.json
if ! "$fast"; then
  # Uses the Node inside pyright[nodejs]. Also type-checks the page.
  check "web page" uv run --locked python web/build.py --maps
  # Counts the lines that the tests run, into .coverage.* files. Old ones would count as well.
  export COVERAGE_FILE="$PWD/.coverage"
  rm -f .coverage .coverage.*
  # And those of the page: from Node, which runs some of its files by themselves, and the browser.
  counts="$PWD/.page-coverage"
  rm -rf "$counts"
  # -ra prints the reason for every skip. It is also in pyproject.toml; repeated so it stays.
  # The harness's own tests run where no app is installed; the sample app's run where it is.
  check "harness tests" env NODE_V8_COVERAGE="$counts/node" uv run --locked python scripts/test_harness.py
  check "app tests" uv run --locked coverage run -m pytest -ra tests/home_maintenance
  # Needs Chromium: uv run playwright install --only-shell chromium
  check "page tests" env REDOUBT_PAGE_COUNTS="$counts" uv run --locked pytest -ra tests/browser
  check "test coverage" uv run --locked python scripts/check_coverage.py
  check "page coverage" uv run --locked python scripts/check_page_coverage.py
fi

if ((${#failed[@]})); then
  printf 'FAILED: %s\n' "${failed[@]}"
  exit 1
fi
if "$fast"; then echo "Fast checks passed. Tests did not run."; else echo "All checks passed."; fi
