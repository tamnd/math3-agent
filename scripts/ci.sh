#!/usr/bin/env bash
# The checks of math3-agent. CI runs this script, and each pull request runs it on a developer host first.
# Steps: lint with ruff, the tests, the text rules on the Markdown and YAML files, and the build of the test volume.
set -euo pipefail
cd "$(dirname "$0")/.."

uv sync --locked
uv run ruff check .
uv run pytest -q
uv run python scripts/style.py
if [ -d testdata/handbook/content ]; then
  uv run mhb check --root testdata/handbook
  uv run mhb build --root testdata/handbook --out build/testdata Z0
fi
echo "ci: all checks passed"
