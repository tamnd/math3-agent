#!/usr/bin/env python3
"""Give each link to a style sheet or a script of the site the hash of its content, so that a browser that keeps
an old copy fetches the new one as soon as the file changes.

    python3 fingerprint.py <site>/public

build.sh runs it after the math. For each page, each href or src that names a local .css or .js file gets the query
?v=<the first 10 hex digits of the SHA-256 of the file>, in place of the query it had (as the ?v=7 that was set by
hand). A file whose name already holds a hash (covers-5eff3f95.css) keeps its name with no query. A link to a file
that does not exist stays as it is: the check of the site reports it. check_site.py uses stale() to check that
each link has the hash of its file.

Only the Python standard library.
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

LINK = re.compile(r'(?P<attr>\b(?:href|src)=")(?P<path>[^"?#]+\.(?:css|js))(?P<query>\?[^"#]*)?(?P<frag>#[^"]*)?"')
HASHED = re.compile(r"-[0-9a-f]{8,}\.(?:css|js)$")


def digest(path: Path, memo: dict) -> str:
    if path not in memo:
        memo[path] = hashlib.sha256(path.read_bytes()).hexdigest()[:10]
    return memo[path]


def target(root: Path, page: Path, path: str) -> Path | None:
    """The file of a local link, or None for a link to another site."""
    u = urlparse(path)
    if u.scheme or u.netloc or path.startswith("//"):
        return None
    base = root if path.startswith("/") else page.parent
    return (base / path.lstrip("/")).resolve()


def want(root: Path, page: Path, path: str, memo: dict) -> str | None:
    """The query that the link must carry ("" for a hashed name), or None when the link is not ours to change."""
    key = path if path.startswith("/") else (page.parent, path)    # a link from the root is the same on each page
    if key not in memo:
        t = target(root, page, path)
        memo[key] = None if t is None or not t.is_file() else "" if HASHED.search(path) else f"?v={digest(t, memo)}"
    return memo[key]


def stamp(root: Path) -> tuple[int, int]:
    """Set the hashes in each page of root. (pages changed, links set)."""
    root = root.resolve()
    memo: dict = {}
    pages = links = 0
    for page in sorted(root.rglob("*.html")):
        text = page.read_text(encoding="utf-8")
        parts, at = [], 0
        for m in LINK.finditer(text):
            q = want(root, page, m.group("path"), memo)
            if q is not None:
                parts += [text[at:m.start()], f'{m.group("attr")}{m.group("path")}{q}{m.group("frag") or ""}"']
                at = m.end()
                links += 1
        new = "".join(parts) + text[at:]
        if new != text:
            page.write_text(new, encoding="utf-8")
            pages += 1
    return pages, links


def links(text: str) -> list[tuple[str, str]]:
    """The links of a page to a style sheet or a script: (path, query)."""
    return [(m.group("path"), m.group("query") or "") for m in LINK.finditer(text)]


def stale(root: Path, page: Path, text: str | list, memo: dict) -> list[str]:
    """The links of a page (its text, or its links()) to a style sheet or a script that do not carry the hash of
    the file."""
    root = root.resolve()
    out = []
    for path, query in links(text) if isinstance(text, str) else text:
        q = want(root, page, path, memo)
        if q is not None and query != q:
            out.append(f"{path}{query}")
    return out


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: fingerprint.py <site>/public", file=sys.stderr)
        return 2
    pages, links = stamp(Path(sys.argv[1]))
    print(f"fingerprint: {links} links to style sheets and scripts carry the hash of their file ({pages} pages "
          "changed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
