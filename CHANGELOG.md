# Changelog

All notable changes to math3-agent are in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- `mhb site build|check|gen|deploy`: the tools of the website (from tamnd/math3) in `site/`, which build, check and deploy https://math3.tamnd.com from a checkout of tamnd/math3.

## [0.1.0] - 2026-12-14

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
- The concept registry in `concepts/<shelf>.yaml`, the references `[[id]]`, `[[id|text]]` and `[[id>]]`, the check of bold terms, and Link sections with `{link=A1}` (faults C001 to C006 and C009).
- The notation registry `notation/registry.yaml` with macros, meanings and local meanings, and the check of the tables of symbols against it (C007 and C008).
- The prose checks W002 to W005 with the word lists in `mhb/i18n/en/style.yaml`, and an own banned list in `style/banned.yaml`.
- The anatomy of a chapter (S002), released labels (R003), figures referred to before they appear (R004) and works cited nowhere (R005).
- Page budgets for chapters and volumes (B001 and B002), from the pages of the last build or an estimate.
- `<!-- mhb:allow CODE reason -->` on the line before a problem, and `mhb check --allowed`.
- The languages in `mhb/i18n/languages.yaml`: English first, then Vietnamese, Chinese (Simplified) and Japanese as planned, with their folders, plural rules and fonts.
- The states of the translated files (current, stale, draft and missing) from the first 8 hexadecimal digits of the sha256 of the English file, and the command `mhb i18n status`.
- The check I003 of the strings of each language, the plural rule of each language, and the fixed words "Symbols" of the index and the landmarks of the EPUB in `strings.yaml`.
- The test volume Z0 in `testdata/handbook/`, two short chapters on parity and sums of odd numbers that use each form of the format, with tests that it checks clean and builds to a PDF.

[Unreleased]: https://github.com/tamnd/math3-agent/compare/v0.1.0...HEAD

[0.1.0]: https://github.com/tamnd/math3-agent/releases/tag/v0.1.0
