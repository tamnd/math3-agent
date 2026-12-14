# Changelog

All notable changes to math3-agent are in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- The layout of the repository: `pyproject.toml` for Python 3.14 with uv, the license, the contributing guide, the security policy and this file.
- `scripts/ci.sh`, which runs ruff, pytest, the text rules and the build of the test volume.
- The workflow of GitHub Actions, Dependabot for actions and uv, and the pull request template.
- `mhb.style`: the text rules W001, S004 and S005 on Markdown and YAML files, with tests.
- The builder `mhb` with the commands `check`, `build`, `figs` and `number`, and the option `--root`.
- The loader of `series.yaml`, `volume.yaml` and `chapter.yaml`, with volume codes, levels, budgets and prerequisites (faults S001 and S003).
- The blocks of the format with their numbers and heads: statements, proofs, examples, algorithms, figures, exercises with a level from 1 to 4 printed as stars, checks with answers, notes for parents, teachers and history, informal boxes, pitfalls and Lean boxes.
- Cross references with the kind and number of the target, and with the volume code for a target in another volume (faults R001, R002, R005, E002 and S004).
- The PDF through pandoc and Tectonic with `tex/math3.sty`: a cover, a title page and PDF metadata with the series "Math 3.0" and the author, the appendices Solutions, Notation and Index, and output names `<code>-<slug>-<version>.pdf` and `.epub`.
- The figure programs in `figs/<code>/` with a cache by content hash.
