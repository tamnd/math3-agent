# math3-agent

The tools of Math 3.0, a handbook of all of mathematics for self-learners. The text of the handbook is in tamnd/math3-handbook; this repository holds the program that checks that text and writes its volumes as PDF and EPUB files.

The program is `mhb`, a Python package. It reads the source format of the handbook (the folders, the YAML files and the Markdown forms), numbers the statements, resolves the cross references, checks the text, and writes a PDF through pandoc and Tectonic.

## Install

You need Python 3.14, [uv](https://docs.astral.sh/uv/), [pandoc](https://pandoc.org/) 3.x and [Tectonic](https://tectonic-typesetting.github.io/). The figures also use `pdfseparate` and `pdftocairo` from poppler.

```sh
git clone https://github.com/tamnd/math3-agent
cd math3-agent
uv sync
```

To use `mhb` in another folder, install it as a tool:

```sh
uv tool install --from git+https://github.com/tamnd/math3-agent mhb
```

## Usage

Each command works on one handbook. Give its folder with `--root`; without it, `mhb` takes `$MHB_ROOT`, else the nearest folder above the current one with an `EDITION` file, else the current folder.

```sh
mhb check --root ../math3-handbook                 # all volumes
mhb check --volume A1 --format json                # one volume, as JSON
mhb build --volume A1                              # build/A1-linear-algebra-<version>.pdf and .epub
mhb build --volume A1 --formats tex                # only the LaTeX, in build/A1/
mhb figs --volume A1                               # draw the figures into .cache/figs/A1/
mhb number --volume A1                             # list the labels with their numbers
```

`mhb check` prints one line for each problem, in the form that editors read:

```text
content/A1-linear-algebra/02-systems/03-row-reduction.md:41:17: R002 fault: @thm:rank-nulity names no label
```

The exit code is 0 when there is no fault, 1 when a check or a build fails, and 2 for a wrong command line. `--format github` writes annotations for GitHub Actions.

The version in the file names comes from `git describe --tags` in the handbook, or 0.0.0 when it has no tag. The title page, the cover and the PDF metadata carry the series title "Math 3.0" and the author Duc-Tam Nguyen from `content/series.yaml`.

## What `mhb build` does

The build reads the whole series twice. The first pass collects every label of every volume, so that a reference from A2 to a theorem of A1 prints as "A1, Theorem 4.2". The second pass writes the Markdown of the volume: the chapters with their numbered blocks, the answers to the checks at the end of each chapter, the works cited, and then the appendices Solutions, Notation and Index. Pandoc and `filters/mhb.lua` turn it into LaTeX for `tex/math3.sty`, and Tectonic runs until the cross references are stable. The EPUB uses the same Markdown with `web/book.css`.

The figures are Python programs in `figs/<code>/`. Each one gives a TikZ picture or draws its own files, and the cache in `.cache/figs/` keeps a figure until its program or the style changes.

## Layout

| Path | What it holds |
| --- | --- |
| `mhb/` | The Python package `mhb` |
| `mhb/i18n/` | The fixed words of the outputs, one file for each language |
| `tex/math3.sty` | The LaTeX style of the PDF |
| `filters/mhb.lua` | The pandoc filter from the Markdown of a volume to LaTeX and EPUB |
| `web/book.css` | The style of the EPUB |
| `tests/` | The tests, run with pytest |
| `scripts/ci.sh` | The checks that CI runs: ruff, pytest, the text rules and the build of the test volume |
| `scripts/style.py` | The text rules on the Markdown and YAML files of this repository |
| `.github/` | The workflow, Dependabot and the pull request template |

## License

The code is under the MIT license (see `LICENSE`).
