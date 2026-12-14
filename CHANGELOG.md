# Changelog

All notable changes to math3-agent are in this file. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Fixed

- `mhb site sync` stopped with "Your local changes would be overwritten by checkout" when the pictures redrawn in its clone of the handbook differed from those of the next ref. The clone belongs to mhb, so the checkout is now forced and the clone cleaned.

## [0.1.6] - 2026-12-15

### Fixed

- A citation in the front matter or in an appendix linked to an anchor that did not exist, because only chapters had a list "Works cited". Now each file of the front matter and each appendix that cites a work ends with its own list, and the anchors of the front matter carry the name of the file (`ref-front-<slug>-<key>`), so two files can cite the same work.
- The web reader named only the number of links without a target. It now gives each one as `page#anchor`.

## [0.1.5] - 2026-12-15

### Fixed

- `mhb check` read the handbook's `style/banned.yaml` only in the older form (`banned:` with `word`). The handbook writes `entries:` with `phrase`, so the banned list was empty and W002 found nothing. Now both forms are read; an entry with `context` (banned in one sense only, as "deep" as praise) gives the new warning W006, and the entries of the group `marks` are left to W001.

## [0.1.4] - 2026-12-15

### Added

- `mhb site pages` and `mhb site sync`: the web reader of the handbook, a page for each chapter or section with math, figures, solutions in place and links to the PDF and EPUB; `sync` takes the handbook at a ref and builds the site with it.
- `mhb.figlib`, the figure library of the handbook (called `math3fig` in the plan): the style of the book (colours, line widths, sizes for the 5.35 in text block), a TikZ canvas with labels kept in the frame, panels (a), (b), (c), a camera for figures in space with depth order, a matplotlib backend, a kit for school figures and a kit for linear algebra. A program may hold several figures with `@figure(name, size=...)`; `tikz()` and `draw(base)` still work. See `docs/figures.md` and the gallery in `docs/figures/gallery.md`.
- `mhb figs` writes the picture `figs/<code>/<name>.svg` beside its program, small and the same at each run, with a record of its program, function and labels (SVG `<metadata id="m3-figure">`, PDF key `M3Figure`, PNG text `m3-figure`).
- `mhb figs --where NAME|fig:LABEL` and `mhb figs --index`, which writes `figs/<code>/README.md`.
- Check F003: a picture beside a program is missing or older than its program. Pictures with no record give one warning for each volume.

### Fixed

- A figure is drawn again when a helper of its folder changes (the files `_*.py` and each module of the folder that the program imports), or, for a program that uses `mhb.figlib`, when the library changes. Before, only the program and the preamble were in the stamp, and the cache had to be cleared by hand. A module of the folder that a program imports and that has no figure is no longer taken for a figure.

## [0.1.3] - 2026-12-14

### Added

- `mhb release vX.Y.Z [--volume] [--repo] [--dry-run]`: check, build each volume with written chapters, and publish the PDF and the EPUB as a GitHub release of the handbook, with the stable names `<code>-<slug>.pdf` and `<code>-<slug>.epub` and notes that mark each volume complete or draft.

## [0.1.2] - 2026-12-14

### Fixed

- A table of symbols may list a sign on its own, as `$=$`, `$<$` or `$\le$`; before, `mhb check` dropped such a row and reported the symbol as missing from the table (C007).

## [0.1.1] - 2026-12-14

### Added

- `mhb site build|check|gen|deploy`: the tools of the website (from tamnd/math3) in `site/`, which build, check and deploy https://math3.tamnd.com from a checkout of tamnd/math3.

### Changed

- Concepts take `prerequisites` and the optional `first_met`, and the graph check C005 uses `prerequisites`; `requires` is still read.
- `notation/registry.yaml` may be a map with `symbols:`, and `i18n/languages.yaml` a map with `languages:`, as the handbook writes them.
- The LaTeX of a symbol may have a dot for each argument, as `\operatorname{rank} .`; a macro may be a command of LaTeX itself, as `\le`, or the symbol as the text writes it, as `\{ \}`.
- The languages take the fields of the handbook (`full_tag`, `terminology`, `reviewer`, `url`, `order`, a folder as `i18n/vi`) and the state `released`.
- A volume of `series.yaml` with no folder is not started, and a chapter of `volume.yaml` with no folder is not written yet: neither is a fault (S001).
- A concept whose home is not written yet gives a warning (C002); a written home without the bold term is still a fault.
- A page budget gives a fault (B001, B002) only for pages counted in a build; an estimate from the words gives a warning.
- When `agent_version` in `EDITION` differs from the version of `mhb`, the first line of the output is a warning.

### Fixed

- The table of contents no longer lists the page "Contents" itself; the page keeps its PDF bookmark.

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

[Unreleased]: https://github.com/tamnd/math3-agent/compare/v0.1.5...HEAD

[0.1.5]: https://github.com/tamnd/math3-agent/compare/v0.1.4...v0.1.5

[0.1.4]: https://github.com/tamnd/math3-agent/compare/v0.1.3...v0.1.4

[0.1.3]: https://github.com/tamnd/math3-agent/compare/v0.1.2...v0.1.3

[0.1.2]: https://github.com/tamnd/math3-agent/compare/v0.1.1...v0.1.2

[0.1.1]: https://github.com/tamnd/math3-agent/compare/v0.1.0...v0.1.1

[0.1.0]: https://github.com/tamnd/math3-agent/releases/tag/v0.1.0
