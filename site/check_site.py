#!/usr/bin/env python3
"""Check the assembled site in public/ before a deploy.

It fails on:
  - a local link, image, style sheet or font that does not resolve;
  - a link to a style sheet or a script without the hash of its file
    (?v=..., set by fingerprint.py at the build);
  - an em dash or an en dash in the text of a page;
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
"""

from __future__ import annotations

import os
import re
import sys
from html.parser import HTMLParser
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
        if tag == "svg" and a.get("role") == "img":
            self.svg_img += 1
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


def local_target(root: Path, page: Path, ref: str) -> Path | None:
    u = urlparse(ref)
    if u.scheme or u.netloc or ref.startswith(("#", "mailto:")):
        return None
    path = u.path
    if not path:
        return None
    base = root if path.startswith("/") else page.parent
    target = (base / path.lstrip("/")).resolve()
    if path.endswith("/"):
        target = target / "index.html"
    return target


def reader_page(rel: Path) -> bool:
    """A page of the web reader (read/... or <lang>/read/...): its text is the text of the handbook."""
    parts = rel.parts
    return bool(parts) and (parts[0] == "read" or len(parts) > 1 and parts[1] == "read")


def main() -> int:
    args = sys.argv[1:]
    handbook = os.environ.get("MHB_ROOT", "")
    if "--handbook" in args:
        i = args.index("--handbook")
        handbook = args[i + 1]
        del args[i:i + 2]
    banned = banned_words(handbook)
    root = Path(args[0] if args else "public").resolve()
    faults: list[str] = []
    pages = sorted(root.rglob("*.html"))
    ids: dict[Path, set[str]] = {}
    links: list[tuple[str, Path, str]] = []
    memo: dict[Path, str] = {}
    for page in pages:
        rel = page.relative_to(root)
        p = Page()
        html = page.read_text()
        p.feed(html)
        for ref in fingerprint.stale(root, page, html, memo):
            faults.append(f"{rel}: the link {ref} does not carry the hash of its file (fingerprint.py)")
        for prob in p.problems:
            faults.append(f"{rel}: {prob}")
        if not p.lang:
            faults.append(f"{rel}: no lang on <html>")
        if not p.title:
            faults.append(f"{rel}: no <title>")
        if not p.main:
            faults.append(f"{rel}: no <main>")
        if p.svg_img != p.svg_title:
            faults.append(f"{rel}: an SVG with role=img has no <title>")
        ids[page.resolve()] = p.ids
        text = " ".join(p.text)
        if re.search(r"\$[^$\s]", " ".join(p.prose)):
            faults.append(f"{rel}: a dollar sign of TeX in the text")
        for ch, name in DASHES.items():
            if ch in text:
                faults.append(f"{rel}: {name} in the text")
        for rx, word in [] if reader_page(rel) else banned:
            if rx.search(text):
                faults.append(f"{rel}: banned word '{word}'")
        for ref in p.refs:
            target = local_target(root, page, ref)
            if target and not target.exists():
                faults.append(f"{rel}: broken link {ref}")
            elif "#" in ref and len(ref.split("#", 1)[1]) > 0 and (target or ref.startswith("#")):
                links.append((str(rel), target or page.resolve(), ref))     # a page of the site: its ids are known
    for rel, target, ref in links:
        frag = unquote(ref.split("#", 1)[1])
        if target.suffix == ".html" and target.resolve() in ids and frag not in ids[target.resolve()]:
            faults.append(f"{rel}: the link {ref} names no id of its page")
    for css in sorted(root.rglob("*.css")):
        for ref in re.findall(r"url\(([^)]+)\)", css.read_text()):
            ref = ref.strip("'\"")
            target = local_target(root, css, ref)
            if target and not target.exists():
                faults.append(f"{css.relative_to(root)}: broken url {ref}")
    for f in faults:
        print(f)
    print(f"checked {len(pages)} pages: {len(faults)} faults")
    return 1 if faults else 0


if __name__ == "__main__":
    raise SystemExit(main())
