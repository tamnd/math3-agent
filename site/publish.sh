#!/usr/bin/env bash
# Publish Math 3.0 in one run: check, build the books, release (with --release), build and deploy the site, verify.
# This runs `mhb publish` from the checkout of math3-agent that holds this script, with its locked environment, so
# that cron or a coordinator can call it from any folder. All options go to mhb publish (see mhb/publish.py).
#
#   bash site/publish.sh --dry-run
#   bash site/publish.sh                      # deploy the site of handbook main
#   bash site/publish.sh --release patch      # and a release of the handbook with the next patch number
set -euo pipefail

repo="$(cd "$(dirname "$0")/.." && pwd)"
if [[ ! -f "$repo/pyproject.toml" ]]; then
  echo "publish: $repo is not a checkout of math3-agent; run mhb publish instead" >&2
  exit 4
fi
exec uv run --quiet --locked --project "$repo" mhb publish "$@"
