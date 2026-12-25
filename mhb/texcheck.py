"""P003: each formula of the web reader renders with KaTeX as the site renders it.

The build of the site (site/tex.mjs) renders the math of the pages with KaTeX in strict mode, and one formula that
KaTeX refuses stops the deploy. A pandoc or a LaTeX build takes the same formula, so only the site shows the fault:
on 2026-12-19 a `δ` inside `\\text{...}` in N6 stopped each hourly release for 19 hours. The dry run of the reader in
`mhb check` (P001) now also gives each formula of its pages to site/texcheck.mjs, which renders it with the code of
the site (site/texrender.mjs), so a pull request shows the fault.

KaTeX comes from npm, as in site/build.sh: `npm ci` of site/package-lock.json into $MHB_NODE_DIR (else
~/.cache/mhb/node), once for each version of the lock file. A formula that rendered is kept by its hash in
check_store(), with the version of KaTeX and the code of the render, so the next check renders only new formulas.
With no node or npm, the check prints "P003 skipped: no node" once and falls back to a rule of thumb, as a warning:
a letter that KaTeX does not know (not Latin, nor Vietnamese on a page of that language) inside `\\text{...}`. With
MHB_KATEX=need, as `mhb release` and `mhb publish` set it, no KaTeX is a fault: a release always renders each formula.
"""

from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys

from .paths import asset

DISPLAY = re.compile(r'<div class="tex-d">([\s\S]*?)</div>')         # as in site/tex.mjs
INLINE = re.compile(r'<span class="tex">([\s\S]*?)</span>')
SOURCE = re.compile(r'class="page-src"><a href="[^"]*?/(?:blob|tree)/[^/]+/([^"]+)"')
LANG = re.compile(r'^<html lang="([^"]+)"', re.M)
TEXT = re.compile(r"\\text(?:rm|it|bf|sf|tt|normal)?\s*\{([^{}]*)\}")
VI = re.compile(r"[\u01a0\u01a1\u01af\u01b0\u1ea0-\u1ef9]")
HINT = ("write the symbol as TeX: $\\delta$ inside \\text{...}, or \\delta in the math; the site renders the "
        "formula with KaTeX in strict mode (site/texrender.mjs)")


_said = False        # the line "P003 skipped" goes out once in a check
SKIPPED = ("mhb check: P003 skipped: no node (or npm ci failed), so no KaTeX; only a rule of thumb for letters inside "
           "\\text, as warnings. Install node and npm to check each formula as the site renders it.")


@dataclasses.dataclass
class Formula:
    tex: str            # as in the page, with HTML escapes
    display: bool
    plain: bool         # a page whose language is not English
    page: str           # the page, relative to the reader
    source: str         # the source of the page, relative to the handbook ("" when the page has none)
    line: int = 0       # the line of the formula in `source`, when it comes from the source file itself

    def key(self, salt: str) -> str:
        return hashlib.sha256(f"{salt}\0{int(self.display)}{int(self.plain)}\0{self.tex}".encode()).hexdigest()[:24]


def formulas(read: str) -> list[Formula]:
    """The formulas of the pages under the folder `read`, in the order of the pages."""
    out = []
    for d, _, files in sorted(os.walk(read)):
        for name in sorted(files):
            if not name.endswith(".html"):
                continue
            p = os.path.join(d, name)
            text = open(p, encoding="utf-8").read()
            if 'class="tex' not in text:
                continue
            m = LANG.search(text)
            plain = m is not None and m.group(1) != "en"
            s = SOURCE.search(text)
            source = s.group(1).rstrip("/") if s else ""
            rel = os.path.relpath(p, read)
            out += [Formula(t, True, plain, rel, source) for t in DISPLAY.findall(text)]
            out += [Formula(t, False, plain, rel, source) for t in INLINE.findall(text)]
    return out


def node_dir() -> str:
    return os.environ.get("MHB_NODE_DIR") or os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "mhb", "node")


def katex_dir() -> str | None:
    """The folder with node_modules/katex of the lock file of the site, installed with npm when it is missing or
    old; None when node or npm is not there or the install fails."""
    if shutil.which("node") is None:
        return None
    d = node_dir()
    lock = asset("site", "package-lock.json")
    have = os.path.join(d, "package-lock.json")
    ok = os.path.isdir(os.path.join(d, "node_modules", "katex"))
    if ok and os.path.isfile(have) and open(have, "rb").read() == open(lock, "rb").read():
        return d
    if shutil.which("npm") is None:
        return None
    os.makedirs(d, exist_ok=True)
    for name in ("package.json", "package-lock.json"):
        shutil.copyfile(asset("site", name), os.path.join(d, name))
    print(f"mhb check: npm ci of KaTeX into {d}", file=sys.stderr)
    r = subprocess.run(["npm", "ci", "--silent", "--no-audit", "--no-fund"], cwd=d, capture_output=True, text=True)
    if r.returncode != 0:
        print(f"mhb check: npm ci failed: {(r.stderr or r.stdout).strip()[:300]}", file=sys.stderr)
        return None
    return d


def _salt(d: str) -> str:
    h = hashlib.sha256()
    with open(os.path.join(d, "node_modules", "katex", "package.json"), encoding="utf-8") as f:
        h.update(json.load(f).get("version", "").encode() + b"\0")
    for name in ("texrender.mjs", "texcheck.mjs"):
        h.update(open(asset("site", name), "rb").read() + b"\0")
    return h.hexdigest()[:16]


def render(items: list[Formula], d: str) -> list[str]:
    """The error of KaTeX for each formula ("" when it renders), from site/texcheck.mjs."""
    data = json.dumps([[f.tex, f.display, f.plain] for f in items])
    r = subprocess.run(["node", asset("site", "texcheck.mjs")], input=data, capture_output=True, text=True,
                       env={**os.environ, "MHB_NODE_DIR": d})
    if r.returncode != 0:
        raise RuntimeError(f"site/texcheck.mjs stops: {(r.stderr or r.stdout).strip()[:500]}")
    return json.loads(r.stdout)["errors"]


def guess(f: Formula) -> str:
    """The rule of thumb with no KaTeX: a letter that KaTeX does not know inside \\text{...}."""
    for body in TEXT.findall(html.unescape(f.tex)):
        if f.plain and not re.search(r"[\\$]", body):
            continue        # texrender.mjs sets these words as plain text of the page, not with KaTeX
        for c in body:
            if c.isalpha() and ord(c) > 0x24F and not (f.plain and VI.match(c)):
                return f'the letter "{c}" (U+{ord(c):04X}) inside \\text{{...}}'
    return ""


def where(root: str, f: Formula) -> tuple[str, int]:
    """The file and the line of a formula: the source of its page, else a Markdown file beside it (the notes and the
    summary are on the chapter page), at the first line that has the start of the formula."""
    if not f.source:
        return "", 0
    if f.line:
        return f.source, f.line
    first = next((ln.strip() for ln in html.unescape(f.tex).strip().splitlines() if ln.strip()), "")[:40]
    folder = f.source if os.path.isdir(os.path.join(root, f.source)) else os.path.dirname(f.source)
    files = [f.source] if os.path.isfile(os.path.join(root, f.source)) else []
    if os.path.isdir(os.path.join(root, folder)):
        files += sorted(os.path.join(folder, n) for n in os.listdir(os.path.join(root, folder))
                        if n.endswith(".md") and os.path.join(folder, n) != f.source)
    for rel in files:
        try:
            lines = open(os.path.join(root, rel), encoding="utf-8").read().splitlines()
        except OSError:
            continue
        for i, ln in enumerate(lines, 1):
            if first and first in ln:
                return rel, i
    return (files[0] if files else f.source), 0


def from_files(files, notation, plain: bool) -> list[Formula]:
    """The formulas of the Markdown files, each with its file and line, and with the macros of the registry written
    out as the build writes them (Notation.expand), as the reader would put them in a page. Fenced code and inline
    code hold no formula. `plain` is a page whose language is not English."""
    out = []
    for f in files:
        body = f.body
        masked = _CODE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), body)
        for m in _MATH.finditer(masked):
            text = notation.expand(body[m.start():m.end()])
            display = text.startswith("$$")
            tex = text[2:-2] if display else text[1:-1]
            if tex.strip():
                out.append(Formula(html.escape(tex, quote=False), display, plain, "", f.rel,
                                   f.line0 + body.count("\n", 0, m.start())))
    return out


_CODE = re.compile(r"^(?:`{3,}|~{3,})[^\n]*\n(?:.*?\n)?(?:`{3,}|~{3,})[ \t]*$|`[^`\n]*`", re.M | re.S)
_MATH = re.compile(r"\$\$.*?\$\$|(?<![\\$])\$(?:\\[^\n]|[^$\\\n])+\$", re.S)      # as notation._MATHS


def check(read: str, root: str, store: str) -> list[tuple[str, int, str, str, bool]]:
    """The formulas of the reader under `read` that the site cannot render: (path, line, message, hint, fault). A
    fault comes from KaTeX itself; with no KaTeX, the rule of thumb gives warnings."""
    return check_items(formulas(read), root, store)


def check_items(items: list[Formula], root: str, store: str) -> list[tuple[str, int, str, str, bool]]:
    """The formulas of `items` that the site cannot render, as `check` gives them."""
    if not items:
        return []
    out = []
    d = katex_dir()
    if d is None and os.environ.get("MHB_KATEX", "") == "need":
        return [("", 0, "no KaTeX to render the formulas as the site does: node or npm is missing, or npm ci failed",
                 "install node and npm; a release renders each formula with the KaTeX of the site", True)]
    if d is None:
        global _said
        if not _said:
            _said = True
            print(SKIPPED, file=sys.stderr)
        for f in items:
            why = guess(f)
            if why:
                path, line = where(root, f)
                out.append((path, line, f"{_page(f)}KaTeX may not render {_short(f.tex)}: {why} (no KaTeX here: "
                                        "node or npm is missing, so this is a rule of thumb)", HINT, False))
        return out
    salt = _salt(d)
    okfile = os.path.join(store, f"katex-{salt}.txt")
    try:
        ok = set(open(okfile, encoding="utf-8").read().split())
    except OSError:
        ok = set()
    todo: dict[str, Formula] = {}
    for f in items:
        k = f.key(salt)
        if k not in ok and k not in todo:
            todo[k] = f
    if todo:
        errors = render(list(todo.values()), d)
        bad = {}
        for k, err in zip(todo, errors, strict=True):
            if err:
                bad[k] = err
            else:
                ok.add(k)
        for f in items:
            err = bad.get(f.key(salt))
            if err:
                path, line = where(root, f)
                why = err.splitlines()[0][:300]
                out.append((path, line, f"{_page(f)}the site cannot render {_short(f.tex)}: {why}", HINT, True))
    os.makedirs(store, exist_ok=True)
    with _locked(okfile):
        with contextlib.suppress(OSError):     # what the other processes of a check (pool.py) wrote since the read
            ok |= set(open(okfile, encoding="utf-8").read().split())
        tmp = f"{okfile}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write("\n".join(sorted(ok)) + "\n")
        os.replace(tmp, okfile)      # also the time of use, for the prune of mhb publish
    return out


@contextlib.contextmanager
def _locked(path: str):
    """Hold the lock file `path`.lock: one process at a time reads the store again and writes it, so two processes
    of a check (pool.py), or two checks, that write at the same time lose no formula of the other. With no fcntl (on
    Windows) there is no lock, as before mhb 0.2.50."""
    try:
        import fcntl
    except ImportError:
        yield
        return
    with open(path + ".lock", "a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def _page(f: Formula) -> str:
    return f"{f.page}: " if f.page else ""


def _short(tex: str) -> str:
    t = " ".join(html.unescape(tex).split())
    return '"' + (t if len(t) <= 120 else t[:117] + "...") + '"'
