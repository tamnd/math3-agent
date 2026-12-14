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

The commands of `mhb` come with the next pull requests of the milestone v0.1.0. Until then, the checks of this repository run with:

```sh
scripts/ci.sh
```

## Layout

| Path | What it holds |
| --- | --- |
| `mhb/` | The Python package `mhb` |
| `tests/` | The tests, run with pytest |
| `scripts/ci.sh` | The checks that CI runs: ruff, pytest, the text rules and the build of the test volume |
| `scripts/style.py` | The text rules on the Markdown and YAML files of this repository |
| `.github/` | The workflow, Dependabot and the pull request template |

## License

The code is under the MIT license (see `LICENSE`).
