# Contributing

Thank you for your help with math3-agent. This file says how a change gets in.

## Before you start

- Open an issue, or find one, for each change that is larger than a small fix.
- Read the plan of the work in the tracking issue of the milestone in tamnd/math3-handbook.

## Set up

```sh
uv sync
```

Python 3.14, uv, pandoc and Tectonic must be on the path. See `README.md`.

## Make a change

1. Make a branch from `main`, one branch for each change.
2. Write tests for each new rule or form. Keep each function short and give it a docstring that says what it does.
3. Run `scripts/ci.sh`. It must pass.
4. Add a line to the section "Unreleased" of `CHANGELOG.md`.
5. Open a pull request with the template. Name the tracking issue in the first line, list the changes, and list the checks that you ran with their results and the host.

## Rules for text

These rules hold for docs, comments in the source of the handbook, commit messages and pull requests:

- Plain technical English: short sentences, one meaning for each word, active voice.
- No em dash and no en dash. Use a colon, a comma, "to" or two sentences.
- One paragraph is one line. No line break inside a sentence.
- No emoji.

`scripts/style.py` checks the marks and the line breaks.

## Merge

The author merges with a squash merge when all checks pass.
