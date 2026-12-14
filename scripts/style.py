#!/usr/bin/env python3
"""Check the text rules of mhb.style on the Markdown and YAML files of this repository, or of the paths given.

Prints each fault as path:line:col: CODE fault: message and exits with code 1 when it finds one.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from mhb.style import check_text  # noqa: E402

SKIP = {".git", ".venv", "build", "dist", ".cache", ".pytest_cache", ".ruff_cache", "node_modules"}


def files(root: pathlib.Path):
    if root.is_file():
        yield root
        return
    for f in sorted(root.rglob("*")):
        if f.suffix in (".md", ".yaml", ".yml") and not SKIP & set(f.relative_to(root).parts):
            yield f


def main(argv: list[str]) -> int:
    count = 0
    for root in [pathlib.Path(a) for a in argv] or [pathlib.Path(".")]:
        for f in files(root):
            for x in check_text(f.read_text(encoding="utf-8"), f.suffix == ".md"):
                print(f"{f}:{x.line}:{x.col}: {x.code} fault: {x.message}")
                count += 1
    return 1 if count else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
