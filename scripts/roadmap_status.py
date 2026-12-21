#!/usr/bin/env python3
"""Set the `status` of each volume in the roadmap of a handbook checkout from the chapters that it has.

    uv run python scripts/roadmap_status.py HANDBOOK [--tag TAG] [--write]

HANDBOOK is a checkout of math3-handbook with its tags. The script takes the list `chapters` of each
content/<volume>/volume.yaml and looks for the chapter.yaml of each chapter:

- `released`: every chapter is there, and every chapter is also in the release TAG (the latest tag by default);
- `review`: every chapter is there, but the release TAG does not have them all yet;
- `writing`: the volume has a volume.yaml, and at least one chapter is missing;
- `planned`: the volume has no volume.yaml.

A volume with the status `redirect` or `withdrawn` keeps it. The values are explained in docs/roadmap.md of the
handbook. Without --write the script prints the volumes whose status is out of date and exits with code 1 when there
is one. With --write it changes the YAML blocks of docs/plan/roadmap/ and runs tools/roadmap_export.py, which writes
roadmap.yaml again.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import subprocess
import sys

import yaml

KEEP = ("redirect", "withdrawn")
BLOCK = re.compile(r"^### (?P<code>[A-Z]\d+) [^\n]*\n\s*```yaml\n(?P<body>.*?)^```", re.S | re.M)
STATUS = re.compile(r"^status: *(\w+)", re.M)


def git(root: pathlib.Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


def latest_tag(root: pathlib.Path) -> str:
    """The latest release tag of the checkout, or the empty string when it has no tag."""
    tags = git(root, "tag", "--list", "v*", "--sort=-version:refname").split()
    return tags[0] if tags else ""


def statuses(root: pathlib.Path, tag: str) -> dict[str, str]:
    """The status of each volume that has a volume.yaml, by its code."""
    tagged = set(git(root, "ls-tree", "-r", "--name-only", tag, "content/").splitlines()) if tag else set()
    out = {}
    for path in sorted(root.glob("content/*/volume.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        files = [path.parent / c / "chapter.yaml" for c in data.get("chapters") or []]
        if not files or not all(f.exists() for f in files):
            out[data["code"]] = "writing"
        elif all(f.relative_to(root).as_posix() in tagged for f in files):
            out[data["code"]] = "released"
        else:
            out[data["code"]] = "review"
    return out


def update(text: str, want: dict[str, str]) -> tuple[str, list[tuple[str, str, str]]]:
    """The text of a shelf file with the right status in each block, and the changes (code, old, new)."""
    changes = []

    def block(m: re.Match) -> str:
        code, s = m["code"], STATUS.search(m[0])
        new = want.get(code, "planned")
        if s is None or s[1] in KEEP or s[1] == new:
            return m[0]
        changes.append((code, s[1], new))
        return m[0][:s.start(1)] + new + m[0][s.end(1):]

    return BLOCK.sub(block, text), changes


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("handbook", type=pathlib.Path)
    ap.add_argument("--tag", help="the release to compare with (default: the latest tag)")
    ap.add_argument("--write", action="store_true", help="change the shelf files and write roadmap.yaml again")
    a = ap.parse_args(argv)
    root = a.handbook.resolve()
    tag = latest_tag(root) if a.tag is None else a.tag
    want = statuses(root, tag)
    total = 0
    for path in sorted((root / "docs/plan/roadmap").glob("[A-Z]-*.md")):
        text, changes = update(path.read_text(encoding="utf-8"), want)
        for code, old, new in changes:
            print(f"{code}: {old} -> {new}")
        total += len(changes)
        if a.write and changes:
            path.write_text(text, encoding="utf-8")
    if a.write and total:
        subprocess.run([sys.executable, "tools/roadmap_export.py", "export"], cwd=root, check=True)
    print(f"{total} volumes {'changed' if a.write else 'out of date'} (release {tag or 'none'})")
    return 1 if total and not a.write else 0


if __name__ == "__main__":
    sys.exit(main())
