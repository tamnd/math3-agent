"""The store of built books that every clone and every run on a computer shares.

    $MHB_BOOK_DIR, else $XDG_CACHE_HOME/mhb/books, else ~/.cache/mhb/books

    <store>/<output key>/main.pdf, main.epub    a book, under the key of what goes into tectonic and pandoc
    <store>/keys/<input key>                    the output key of a set of inputs (a text file)
    <store>/aux/<volume>/main.aux, .toc, .out   the aux files of the last good build of a volume (latex.run_tex)

A volume has two keys. The input key (__main__.volume_key) is quick: the Markdown of the volume, its figures and the
modules of mhb that turn them into a book. When it is in keys/, the book is taken at once, with no pandoc. When it is
not (a new mhb, say), the build writes the LaTeX source and the EPUB source of the volume, and the output key is the
hash of those (output_key): main.tex and the cover with the version and the date left out, body.tex, the style files,
the figures without their dates and records, the templates and fonts of tex/, the filters, and the versions of
tectonic and pandoc. A change of mhb that gives the same sources builds no book. Only a missing output key runs
tectonic.

An entry is written into a temporary folder and renamed, so it is whole or absent. A run touches each entry it uses;
prune() removes the entries that the recent releases did not use and keeps the store under a size cap.
"""

from __future__ import annotations

import contextlib
import glob
import hashlib
import inspect
import os
import re
import shutil
import subprocess
import tempfile
import time

CAP_MB = 3000          # the default size cap of prune() ($MHB_BOOK_CAP_MB): about ten releases of all the books


def root() -> str:
    return os.environ.get("MHB_BOOK_DIR") or os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "mhb", "books")


def entry(key: str) -> str:
    return os.path.join(root(), key)


def complete(key: str, fmts) -> bool:
    """The entry of `key` has a file for each of the formats pdf and epub in `fmts`."""
    return bool(key) and all(os.path.exists(os.path.join(entry(key), f"main.{e}")) for e in ("pdf", "epub")
                             if e in fmts)


def touch(path: str) -> None:
    """Mark an entry as used now: prune() keeps it."""
    with contextlib.suppress(OSError):
        os.utime(path)


def _write_text(path: str, text: str) -> None:
    """Write a small file whole or not at all (a reader in another process sees the old file or the new one)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".new-", dir=os.path.dirname(path))
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def lookup(input_key: str) -> str:
    """The output key that `input_key` gave before, or ""."""
    try:
        p = os.path.join(root(), "keys", input_key)
        key = open(p).read().strip()
    except OSError:
        return ""
    touch(p)
    return key if re.fullmatch(r"[0-9a-f]{20,64}", key) else ""


def link(input_key: str, output_key: str) -> None:
    with contextlib.suppress(OSError):
        _write_text(os.path.join(root(), "keys", input_key), output_key + "\n")


def put(key: str, files: list[str]) -> None:
    """Keep the files of a built book under `key`, through a temporary folder. A failure to write is no fault."""
    from . import figs
    store, tmp = root(), ""
    try:
        os.makedirs(store, exist_ok=True)
        tmp = tempfile.mkdtemp(prefix=".new-", dir=store)
        for f in files:
            figs.copy(f, os.path.join(tmp, os.path.basename(f)))     # a clone on APFS: no new space
        if os.path.isdir(entry(key)):
            shutil.rmtree(entry(key), ignore_errors=True)
        os.rename(tmp, entry(key))
    except OSError:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        raise


def seed_dir(volume_dir: str) -> str:
    """The folder of the aux files of a volume (its output folder is out/<code> or out/<code>-<lang>)."""
    return os.path.join(root(), "aux", os.path.basename(volume_dir))


# ---------------------------------------------------------------------------------------------- the output key
# the dates of a PDF, and its /ID: two strings, written by xdvipdfmx as binary literals that can hold "]" and escaped
# parentheses, or as hex
_PDF_VOLATILE = re.compile(rb"/(?:CreationDate|ModDate) *\((?:[^\\()]|\\.)*\)"
                           rb"|/ID *\[ *(?:(?:\((?:[^\\()]|\\.)*\)|<[0-9A-Fa-f\s]*>) *){2}\]", re.S)
_VARIANT = re.compile(r"\.([a-z]{2,3}(?:-[a-z]+)?)\.(?:pdf|svg|png)$")


def figure_bytes(path: str) -> bytes:
    """The bytes of a drawn figure as a book uses them: a PDF without the date and the id that tectonic writes, and
    without the record of mhb figs (the last incremental update, with /M3Figure: the labels and the hash of the
    program, which no book prints). A figure drawn again from the same program, or with a new record, gives the
    same bytes."""
    data = open(path, "rb").read()
    if not path.endswith(".pdf"):
        return data
    i = data.find(b"/M3Figure ")             # the first record: a figure may have had more than one
    if i >= 0 and (j := data.rfind(b"%%EOF", 0, i)) >= 0:
        data = data[:j]
    return _PDF_VOLATILE.sub(b"", data)


def figures(figdir: str, lang_folder: str | None) -> list[str]:
    """The drawn figures of a volume that its book in a language can use: the English ones, and for a translated
    book also its own variants (<name>.vi.pdf), never those of another language. The .hash records are left out."""
    out = []
    for f in sorted(glob.glob(os.path.join(figdir, "*"))):
        m = _VARIANT.search(f)
        if os.path.isfile(f) and not f.endswith(".hash") and (m is None or m.group(1) == lang_folder):
            out.append(f)
    return out


_TOOLS: dict[str, str] = {}


def tool_version(tool: str) -> str:
    if tool not in _TOOLS:
        try:
            r = subprocess.run([tool, "--version"], capture_output=True, text=True)
            _TOOLS[tool] = r.stdout.split("\n", 1)[0]
        except OSError:
            _TOOLS[tool] = "no " + tool
    return _TOOLS[tool]


_ASSETS: list[str] = []


def assets_hash() -> str:
    """The templates, the style and the fonts of tex/ and the filters of filters/: what tectonic and pandoc read
    besides the files of the volume. A change of tex/ builds every book again."""
    if not _ASSETS:
        from .paths import ASSETS
        h = hashlib.sha256()
        files = []
        for pat in ("tex/**/*", "filters/*"):
            files += sorted(f for f in glob.glob(os.path.join(ASSETS, pat), recursive=True) if os.path.isfile(f))
        for f in files:
            h.update(os.path.relpath(f, ASSETS).encode() + b"\0" + open(f, "rb").read())
        _ASSETS.append(h.hexdigest())
    return _ASSETS[0]


def recipe() -> str:
    """The code that runs the tools on the sources: the passes of tectonic, the command of pandoc for the EPUB and
    the fixes of the EPUB after it. A change there changes the books without a change of the sources."""
    from . import epub, latex
    parts = [inspect.getsource(f) for f in (latex.run_tex, epub.compile_epub, epub.fix_epub)]
    parts += [repr(x.pattern if hasattr(x, "pattern") else x) for x in (epub._FN, epub._SP, epub._LANDMARK)]
    return "\0".join(parts)


def output_key(parts: dict[str, bytes | str], figs: list[str], book_root: str, fmts) -> str:
    """The key of what goes into tectonic and pandoc. `parts` are the sources that prepare() of latex.py and of
    epub.py give, with the version and the date left out; `figs` the drawn figures. The folder of the clone is
    written @ROOT@, so every clone shares the key."""
    h = hashlib.sha256()
    here = os.path.abspath(book_root).encode()
    for k in ("fmts", "assets", "tectonic", "pandoc", "recipe"):
        h.update(k.encode() + b"\0")
    h.update(",".join(sorted(f for f in fmts if f in ("pdf", "epub"))).encode() + b"\0")
    h.update(assets_hash().encode() + b"\0")
    h.update(tool_version("tectonic").encode() + b"\0" + tool_version("pandoc").encode() + b"\0")
    h.update(recipe().encode() + b"\0")
    for name in sorted(parts):
        v = parts[name]
        b = v.encode() if isinstance(v, str) else v
        h.update(name.encode() + b"\0" + b.replace(here, b"@ROOT@") + b"\0")
    for f in figs:
        h.update(os.path.relpath(f, book_root).encode() + b"\0" + figure_bytes(f) + b"\0")
    return h.hexdigest()[:32]


# ---------------------------------------------------------------------------------------------- the prune
def _size(path: str) -> int:
    return sum(os.path.getsize(f) for f in glob.glob(os.path.join(path, "**"), recursive=True) if os.path.isfile(f))


def prune(before: float, keep_after: float | None = None, cap_mb: float | None = None) -> int:
    """Remove the books that no run used since the time `before` (the start of the release before this one), then
    the least recently used ones while the store is over the cap ($MHB_BOOK_CAP_MB, default CAP_MB). An entry used
    at or after `keep_after` (the start of this run) always stays. The keys that point at a removed book go too.
    Give back the bytes freed. Call it only after a release that succeeded: the books of a failed run stay for the
    next run."""
    store = root()
    if cap_mb is None:
        cap_mb = float(os.environ.get("MHB_BOOK_CAP_MB") or CAP_MB)
    keep_after = time.time() if keep_after is None else keep_after
    entries = []
    for d in glob.glob(os.path.join(store, "*")) + glob.glob(os.path.join(store, ".new-*")):
        name = os.path.basename(d)
        if name in ("keys", "aux") or not os.path.isdir(d):
            continue
        if name.startswith(".new-"):            # a write that never finished
            if os.path.getmtime(d) < before:
                shutil.rmtree(d, ignore_errors=True)
            continue
        entries.append((os.path.getmtime(d), _size(d), d))
    freed, total = 0, sum(s for _, s, _ in entries)
    for t, s, d in sorted(entries):              # the least recently used first
        if t >= keep_after:
            break
        if t < before or total > cap_mb * 1e6:
            shutil.rmtree(d, ignore_errors=True)
            freed += s
            total -= s
    for k in glob.glob(os.path.join(store, "keys", "*")):
        with contextlib.suppress(OSError):
            if os.path.getmtime(k) < before or not os.path.isdir(entry(open(k).read().strip())):
                os.remove(k)
    return freed
