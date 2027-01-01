#!/usr/bin/env python3
"""Check the assembled site in public/ before a deploy.

It fails on:
  - a local link, image, style sheet or font that does not resolve;
  - a link to a style sheet or a script without the hash of its file
    (?v=..., set by fingerprint.py at the build);
  - an em dash or an en dash in the text of a page (the pages of the old works, classics/read/ and
    <lang>/classics/read/, keep the dashes of their source);
  - a word of the banned list of `mhb check` (W002; with --handbook DIR or
    $MHB_ROOT, style/banned.yaml of the handbook), on the pages of the site
    (the pages of the reader, read/ and <lang>/read/, come from the handbook,
    and `mhb check` checks their words with the list of the handbook);
  - a page without lang, title or a main landmark;
  - an inline SVG with role="img" but without a title;
  - an inline script or style, which the Content-Security-Policy blocks
    (KaTeX sets style attributes inside its .katex spans; the policy allows
    style attributes, and the check allows them there only; the covers and
    the spines take their colours from classes of covers-<hash>.css);
  - math source that KaTeX did not render, or a dollar sign of TeX left in the text;
  - a link to a fragment (#id) that the target page does not have;
  - an <img> without alt text.

With --cache FILE (or $MHB_SITE_CHECK_CACHE), a page whose bytes did not change since the last check is not parsed
again. The pages are read in --jobs N processes (default $MHB_SITE_CHECK_JOBS, else $MHB_JOBS, else the cores less
two); a first check of the whole site, with no cache, then takes minutes and not an hour. With 1, or for a small site,
it reads them one after another in this process.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from html.parser import HTMLParser
from multiprocessing import get_context
from pathlib import Path
from urllib.parse import unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fingerprint  # noqa: E402


def banned_words(handbook: str = "") -> list[tuple[re.Pattern, str]]:
    """The banned list of `mhb check` (W002): style/banned.yaml of the handbook when it has one, else the list of
    mhb. One list, so that a writer sees a banned word in a pull request and not first in a release. The entries
    banned only in one sense (W006) are left to the second reading."""
    here = Path(__file__).resolve()
    for up in (here.parents[1], here.parents[3] if len(here.parents) > 3 else here.parents[1]):
        if (up / "mhb" / "prose.py").exists() and str(up) not in sys.path:
            sys.path.insert(0, str(up))
    try:
        from mhb import prose
    except ImportError as e:
        print(f"check_site: no banned words checked: mhb does not load ({e}); run mhb site check", file=sys.stderr)
        return []
    return [(rx, w) for rx, w, _, _, context in prose.load_words(handbook).banned if not context]


DASHES = {"\u2014": "em dash", "\u2013": "en dash"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.refs: list[str] = []
        self.text: list[str] = []
        self.lang = False
        self.title = False
        self.main = False
        self.problems: list[str] = []
        self.skip = 0  # inside <code> or <pre>: text is not prose
        self.svg_img = 0
        self.svg_title = 0
        self.stack: list[str] = []  # the open elements
        self.katex: int | None = None  # the depth of the open .katex span
        self.ids: set[str] = set()
        self.prose: list[str] = []  # the text outside code and outside KaTeX

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        classes = (a.get("class") or "").split()
        if self.katex is None and "katex" in classes:
            self.katex = len(self.stack)
        if tag not in VOID:
            self.stack.append(tag)
        if "tex" in classes or "tex-d" in classes:
            self.problems.append("math source not rendered by KaTeX")
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "img" and a.get("alt") is None:
            self.problems.append(f"<img src={a.get('src')!r}> has no alt text")
        if tag == "html" and a.get("lang"):
            self.lang = True
        if tag == "title":
            self.title = True
        if tag == "main":
            self.main = True
        if tag in ("code", "pre"):
            self.skip += 1
        if tag == "svg" and a.get("role") == "img" and not (a.get("aria-label") or "").strip():
            self.svg_img += 1           # named by a <title> of its own (aria-labelledby), not by aria-label
        if tag == "title" and self.svg_img > self.svg_title:
            self.svg_title += 1
        if tag == "script" and not a.get("src"):
            self.problems.append("inline <script>")
        if tag == "style":
            self.problems.append("inline <style>")
        if "style" in a and self.katex is None:
            self.problems.append(f"style attribute on <{tag}>")
        for key in ("href", "src"):
            if a.get(key):
                self.refs.append(a[key])

    def handle_endtag(self, tag):
        if tag in ("code", "pre"):
            self.skip -= 1
        if tag in self.stack:
            while self.stack and self.stack.pop() != tag:
                pass
        if self.katex is not None and len(self.stack) <= self.katex:
            self.katex = None

    def handle_data(self, data):
        if not self.skip:
            self.text.append(data)
            if self.katex is None:
                self.prose.append(data)


def local_target(root: Path, page: Path, ref: str, memo: dict | None = None) -> Path | None:
    """The file of the site that a link names (root is resolved), or None for a link to another site."""
    path = ref.split("#", 1)[0].split("?", 1)[0]
    key = path if path.startswith("/") else (page.parent, path)
    if memo is not None and key in memo and "://" not in ref:
        return memo[key]
    u = urlparse(ref)
    if u.scheme or u.netloc or ref.startswith(("#", "mailto:")):
        return None
    path = u.path
    if not path:
        return None
    base = root if path.startswith("/") else page.parent
    target = Path(os.path.normpath(base / path.lstrip("/")))
    if path.endswith("/"):
        target = target / "index.html"
    if memo is not None:
        memo[key] = target
    return target


def reader_page(rel: Path) -> bool:
    """A page of the web reader (read/... or <lang>/read/...): its text is the text of the handbook."""
    parts = rel.parts
    return bool(parts) and (parts[0] == "read" or len(parts) > 1 and parts[1] == "read")


def old_text(rel: Path) -> bool:
    """A page with the text of an old work (classics/read/... or <lang>/classics/read/...): the dashes and the words
    are those of the author."""
    return ("classics", "read") in (rel.parts[:2], rel.parts[1:3])


BUILD_META = re.compile(rb'<meta name="math3-build" content="[^"]*">')
VOLATILE = re.compile(rb'<meta name="math3-build" content="[^"]*">|\?v=[0-9a-f]{6,}')


def page_key(data: bytes) -> str:
    """The hash of a page without the mark of its build (stamp.py) and the hashes in its links (fingerprint.py):
    a new build or a changed style sheet does not make each page new. The links are checked on each run."""
    return hashlib.sha256(VOLATILE.sub(b"", data)).hexdigest()


def read_page(rel: Path, html: str, banned) -> dict:
    """What the check finds in one page by itself: its faults, its ids and its links."""
    p = Page()
    p.feed(html)
    out = list(p.problems)
    if not p.lang:
        out.append("no lang on <html>")
    if not p.title:
        out.append("no <title>")
    if not p.main:
        out.append("no <main>")
    if p.svg_img != p.svg_title:
        out.append("an SVG with role=img has no aria-label and no <title>")
    text = " ".join(p.text)
    if re.search(r"\$[^$\s]", " ".join(p.prose)):
        out.append("a dollar sign of TeX in the text")
    for ch, name in DASHES.items():
        if ch in text and not old_text(rel):
            out.append(f"{name} in the text")
    for rx, word in [] if reader_page(rel) or old_text(rel) else banned:
        if rx.search(text):
            out.append(f"banned word '{word}'")
    return {"faults": out, "ids": sorted(p.ids), "refs": list(p.refs), "links": fingerprint.links(html)}


def load_cache(path: str, key: str) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data.get("pages", {}) if data.get("key") == key else {}


def save_cache(path: str, key: str, pages: dict) -> None:
    try:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        tmp = Path(f"{path}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps({"key": key, "pages": pages}), encoding="utf-8")
        tmp.replace(path)
    except OSError as e:
        print(f"check_site: the cache is not written: {e}", file=sys.stderr)


def scan(root: Path, rel: str, entry: dict | None, banned) -> tuple[dict, bool]:
    """The entry of one page, and whether it was parsed: the entry of the cache when the bytes of the page are the
    same without the mark of the build and the hashes in the links, else what read_page finds."""
    data = (root / rel).read_bytes()
    h, raw = page_key(data), hashlib.sha256(BUILD_META.sub(b"", data)).hexdigest()
    if not entry or entry.get("h") != h:
        return {"h": h, "raw": raw, **read_page(Path(rel), data.decode("utf-8", errors="replace"), banned)}, True
    if entry.get("raw") != raw:                         # only the hashes in its links changed
        entry = {**entry, "raw": raw, "links": fingerprint.links(data.decode("utf-8", errors="replace"))}
    return entry, False


_BANNED: list = []
SMALL = 200          # a site of fewer pages is read in this process: starting the processes would cost more


def _start(banned) -> None:
    global _BANNED
    _BANNED = banned


def _scan(job: tuple[str, str, dict | None]) -> tuple[dict, bool]:
    root, rel, entry = job
    return scan(Path(root), rel, entry, _BANNED)


def jobs(given: str = "") -> int:
    """The processes that read the pages: --jobs, else $MHB_SITE_CHECK_JOBS, else $MHB_JOBS, else the cores less two
    (at least 1)."""
    for v in (given, os.environ.get("MHB_SITE_CHECK_JOBS", ""), os.environ.get("MHB_JOBS", "")):
        if v.strip().isdigit() and int(v) > 0:
            return int(v)
    return max(1, (os.cpu_count() or 1) - 2)


def scan_all(root: Path, rels: list[str], old: dict, banned, n: int):
    """The entry of each page and whether it was parsed, in the order of rels: in n processes for a site of SMALL
    pages or more."""
    if n <= 1 or len(rels) < SMALL:
        for r in rels:
            yield scan(root, r, old.get(r), banned)
        return
    # spawn: the same on Linux and on the Mac, and the workers get no copy of the memory of this process
    with get_context("spawn").Pool(n, _start, (banned,)) as pool:
        yield from pool.imap(_scan, ((str(root), r, old.get(r)) for r in rels), chunksize=20)


def main() -> int:
    args = sys.argv[1:]
    handbook = os.environ.get("MHB_ROOT", "")
    cache = os.environ.get("MHB_SITE_CHECK_CACHE", "")
    given = ""
    for flag in ("--handbook", "--cache", "--jobs"):
        if flag in args:
            i = args.index(flag)
            if flag == "--handbook":
                handbook = args[i + 1]
            elif flag == "--cache":
                cache = args[i + 1]
            else:
                given = args[i + 1]
            del args[i:i + 2]
    banned = banned_words(handbook)
    root = Path(args[0] if args else "public").resolve()
    here = Path(__file__).resolve().parent
    key = hashlib.sha256(b"".join((here / f).read_bytes() for f in ("check_site.py", "fingerprint.py"))
                         + "\0".join(w for _, w in banned).encode()).hexdigest()
    old = load_cache(cache, key) if cache else {}
    new: dict[str, dict] = {}
    faults: list[str] = []
    pages = sorted(root.rglob("*.html"))
    ids: dict[Path, set[str]] = {}
    links: list[tuple[str, Path, str]] = []
    memo: dict = {}
    exists: dict[Path, bool] = {}
    targets: dict = {}
    read = 0
    rels = [str(p.relative_to(root)) for p in pages]
    for page, rel, (entry, parsed) in zip(pages, rels, scan_all(root, rels, old, banned, jobs(given)), strict=True):
        read += parsed
        new[rel] = entry
        for ref in fingerprint.stale(root, page, entry["links"], memo):
            faults.append(f"{rel}: the link {ref} does not carry the hash of its file (fingerprint.py)")
        faults += [f"{rel}: {f}" for f in entry["faults"]]
        ids[page] = set(entry["ids"])
        for ref in entry["refs"]:
            target = local_target(root, page, ref, targets)
            if target and target not in exists:
                exists[target] = target.exists()
            if target and not exists[target]:
                faults.append(f"{rel}: broken link {ref}")
            elif "#" in ref and len(ref.split("#", 1)[1]) > 0 and (target or ref.startswith("#")):
                links.append((str(rel), target or page, ref))     # a page of the site: its ids are known
    for rel, target, ref in links:
        frag = unquote(ref.split("#", 1)[1])
        if target.suffix == ".html" and target in ids and frag not in ids[target]:
            faults.append(f"{rel}: the link {ref} names no id of its page")
    for css in sorted(root.rglob("*.css")):
        for ref in re.findall(r"url\(([^)]+)\)", css.read_text()):
            ref = ref.strip("'\"")
            target = local_target(root, css, ref)
            if target and not target.exists():
                faults.append(f"{css.relative_to(root)}: broken url {ref}")
    if cache:
        save_cache(cache, key, new)
    for f in faults:
        print(f)
    print(f"checked {len(pages)} pages ({read} read, {len(pages) - read} unchanged since the last check): "
          f"{len(faults)} faults")
    return 1 if faults else 0


if __name__ == "__main__":
    raise SystemExit(main())
