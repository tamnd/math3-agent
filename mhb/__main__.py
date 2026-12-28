"""mhb: check the source of the handbook and build its volumes.

    mhb check  [--volume A1,A2|all] [--lang vi] [--format text|json|github] [--allowed] [--no-web] [--jobs N]
    mhb build  [--volume A1|all] [--lang vi] [--formats tex,pdf,epub] [--out build] [--date YYYY-MM-DD]
               [--no-cache] [--jobs N]
    mhb figs   [--volume A1|all] [--only NAME] [--force] [--index] [--where NAME|fig:LABEL] [--lang vi]
    mhb pack   [--volume A1|all] [--lang vi|all] [--out build] [--edition 2026.12.28] [--after OLD.pack] [--jobs N]
    mhb number [--volume A1|all]
    mhb figlint [--volume A1|all] [--only NAME] [--lang vi] [--format text|tsv|json] [FILE.svg ...]
    mhb i18n status [--lang vi|all] [--volume A1|all] [--files]
    mhb site build|check|gen|deploy|pages|sync [--site DIR]   (the website, see mhb/website.py)
    mhb release vX.Y.Z [--dry-run]                             (a GitHub release, see mhb/release.py)
    mhb publish [--dry-run] [--release vX.Y.Z|patch]          (all steps from clean clones, see mhb/publish.py)

Each command takes --root DIR, the checkout of the handbook. Without it the root is $MHB_ROOT, else the nearest
folder above the current folder with an EDITION file, else the current folder. The exit code is 0 for success, 1
when a check or a build fails, and 2 for a wrong command line. When `agent_version` in EDITION is another version
than this mhb, the first line on stderr says so, and the command still runs.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import functools
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import yaml

from . import __version__, figlint, learnpack, publish, release, rules, website, yamlio
from .paths import ASSETS, HERE


def find_root(arg: str = "") -> str:
    if arg:
        return os.path.abspath(arg)
    if os.environ.get("MHB_ROOT"):
        return os.path.abspath(os.environ["MHB_ROOT"])
    d = os.getcwd()
    while True:
        if os.path.exists(os.path.join(d, "EDITION")):
            return d
        up = os.path.dirname(d)
        if up == d:
            return os.getcwd()
        d = up


def version_of(root: str) -> str:
    """The version of the handbook: its tag at HEAD, or <last tag>-<n>-g<commit> between tags, without the v."""
    try:
        r = subprocess.run(["git", "-C", root, "describe", "--tags"], capture_output=True, text=True, timeout=10)
    except OSError:
        return "0.0.0"
    out = r.stdout.strip() if r.returncode == 0 else ""
    return out[1:] if out.startswith("v") else out or "0.0.0"


def edition_warning(root: str) -> str:
    """A warning when EDITION pins another version of math3-agent than this mhb, else "". mhb still runs: the pin
    decides which release the handbook expects, and a different version may report other faults."""
    p = os.path.join(root, "EDITION")
    try:
        pin = str((yamlio.load(open(p, encoding="utf-8")) or {}).get("agent_version") or "")
    except (OSError, yaml.YAMLError, AttributeError):
        return ""
    want = pin.removeprefix("v")
    if not want or want == "pending" or want == __version__:
        return ""
    return f"mhb: warning: EDITION pins math3-agent {pin}, but this is mhb {__version__}"


def load(args, lang: str = "", cls=None):
    """The book of the handbook, in the language of --lang (English by default). `cls` is a kind of Book, as the one of
    a pack."""
    from .book import Book
    root = find_root(args.root)
    if not os.path.isdir(os.path.join(root, "content")):
        raise SystemExit(f"mhb: {root} has no content/ folder; give the handbook with --root")
    if w := edition_warning(root):
        print(w, file=sys.stderr)
    lang = lang or getattr(args, "lang", "en") or "en"
    try:
        return (cls or Book)(root, lang)
    except ValueError as e:
        raise SystemExit(f"mhb: {e}") from None


def pick(book, which: str):
    if which == "all":
        return list(book.volumes)
    codes = [c.strip() for c in which.split(",") if c.strip()]
    missing = [c for c in codes if book.volume(c) is None]
    if missing:
        raise SystemExit(f"mhb: no volume {', '.join(missing)} in {book.root}")
    return [book.volume(c) for c in codes]


def print_diags(diags, fmt: str):
    if fmt == "json":
        print(json.dumps([d.json() for d in diags], indent=1, ensure_ascii=False))
        return
    for d in diags:
        print(d.github() if fmt == "github" else d)


def cmd_check(args) -> int:
    from .check import check, counts
    if args.jobs:
        os.environ["MHB_CHECK_JOBS"] = str(args.jobs)      # pool.py; also for the checks that the check starts
    book = load(args)
    diags = check(book, None if args.volume == "all" else [v.code for v in pick(book, args.volume)],
                  web_pages=not args.no_web)
    print_diags(diags, args.format)
    allowed = getattr(diags, "allowed", [])
    if args.allowed:
        for a in allowed:
            print(a)
    faults, warns = counts(diags)
    extra = f", {sum(a.used for a in allowed)} allowed" if allowed else ""
    if book.lang is not None:
        extra += behind_note(book, None if args.volume == "all" else [v.code for v in pick(book, args.volume)])
    print(f"{faults} faults, {warns} warnings{extra}", file=sys.stderr)
    return 1 if faults else 0


def behind_note(book, codes: list[str] | None) -> str:
    """The translated files that are behind their English file, by volume: "; 16 files behind English (A1 12, S15
    4)". Their differences from English are I001 warnings, and a release leaves out their volumes."""
    from . import languages

    n = {code: sum(1 for f in fs if f.state == "stale" or f.behind)
         for code, fs in languages.status(book, book.lang, codes).items()}
    n = {k: c for k, c in n.items() if c}
    if not n:
        return ""
    total = sum(n.values())
    return (f"; {total} file{'s' if total != 1 else ''} behind English ("
            + ", ".join(f"{k} {c}" for k, c in n.items()) + ")")


def cmd_figs(args) -> int:
    from . import figs, pool
    root = find_root(args.root)
    if args.where:
        lines = figs.where(root, args.where)
        print("\n".join(lines) if lines else f"no figure {args.where}")
        return 0 if lines else 1
    if args.rehash:
        for path in figs.rehash(root, args.volume):
            print(path)
        return 0
    if args.index:      # only the index: a run of all the volumes drew pictures in other volumes and removed some
        for path in figs.write_index(root, args.volume):
            print(f"index: {os.path.relpath(path, root)}", file=sys.stderr)
        return 0
    drawn, failed = figs.run(root, args.volume, only=args.only, jobs=pool.fig_jobs(), force=args.force)
    print(f"{drawn} figures drawn, {len(failed)} failed", file=sys.stderr)
    for tag in figs.picture_langs(root) if args.lang == "" else [] if args.lang == "en" else [args.lang]:
        try:
            n, bad = figs.run(root, args.volume, only=args.only, jobs=pool.fig_jobs(), force=args.force, lang=tag)
        except ValueError as e:
            raise SystemExit(f"mhb: {e}") from None
        print(f"{n} figures drawn with the labels of {tag} (the sidecars of i18n/), {len(bad)} failed",
              file=sys.stderr)
        failed += bad
    for f in failed:
        print(f"failed: {f}")
    return 1 if failed else 0


def cmd_number(args) -> int:
    """Print each label with its volume, kind and number, in the order of the book."""
    book = load(args)
    book.collect()
    codes = {v.code for v in pick(book, args.volume)}
    for key, lab in book.state.labels.items():
        if lab.volume in codes:
            print(f"{lab.volume}\t{key}\t{lab.kind}\t{lab.number}\t{lab.path}:{lab.line}")
    return 0


def cmd_i18n(args) -> int:
    """Print the state of the translation of each volume in each language, and with --files the state of each file
    that is not current."""
    from . import languages
    book = load(args, "en")
    langs = languages.load(book.root)[1:]
    if args.lang != "all":
        want = {t.strip().lower() for t in args.lang.split(",")}
        unknown = want - {x.tag.lower() for x in langs} - {x.folder for x in langs}
        if unknown:
            raise SystemExit(f"mhb: no language {', '.join(sorted(unknown))} in i18n/languages.yaml")
        langs = [x for x in langs if x.tag.lower() in want or x.folder in want]
    codes = None if args.volume == "all" else [v.code for v in pick(book, args.volume)]
    for lang in langs:
        done, total = languages.strings_done(book.root, lang)
        print(f"{lang.tag} {lang.name} ({lang.state}): {done} of {total} strings")
        for code, files in languages.status(book, lang, codes).items():
            done, total = languages.chapters_done(book.root, lang, book.volume(code))
            ready = f"; {done} of {total} chapters whole, so a release includes it" if done else ""
            print(f"  {code}: {languages.summary(files)}{ready}")
            if not args.files:
                continue
            for f in files:
                if f.state == "stale" or f.behind:
                    print(f"    {'behind' if f.behind else 'stale':8} {f.path}: from {f.recorded or 'no hash'}, "
                          f"the English file is now {f.hash}")
                elif f.state != "current":
                    print(f"    {f.state:8} {f.path}: source_hash {f.hash}")
    return 0


# The dry run of the reader (check._web_volume) runs reader.py and texcheck.py: these, the modules of mhb that they
# import (web_modules), the code of check.py that runs them (WEB_CODE), the data files of mhb (as the strings of
# mhb/i18n/ and letters.txt) and the assets that they read (WEB_ASSETS) shape what it finds. A new mhb that changes
# only other modules, as the releases, the deploys, the rules or the other checks, keeps the dry runs of the reader
# (check.web_store()).
WEB_ROOTS = ("reader.py", "texcheck.py")
# check.web only chooses the books and the volumes of the dry runs (website.site_languages), so it is not here.
WEB_CODE = ("_web_volume", "_web_key", "_md_hash", "_md_hashes", "texcheck_needed")
WEB_ASSETS = ("web/**/*", "filters/*", "site/*.mjs", "site/package.json", "site/package-lock.json",
              "site/katex-commands.txt")


def web_modules(here: str = HERE) -> list[str]:
    """The files of the mhb in the folder `here` (relative paths) that WEB_ROOTS import, directly or through other
    files. Each import statement counts, at the top of a file or inside a function, as each import can run in the
    dry run. A file in a package of mhb (as figlib/) brings the whole package. mhb/__init__.py (the version) counts
    only when a file takes a name from it. tests/test_pool.py proves the list complete: it runs the reader and finds
    no other module of mhb loaded, and no file of the list imports by a name in a string (importlib)."""
    import ast

    def unit(rel: str) -> list[str]:        # the file, or all the files of its package below mhb/
        top = rel.split("/")[0]
        if top == rel:
            return [rel]
        return sorted(os.path.relpath(f, here).replace(os.sep, "/")
                      for f in glob.glob(os.path.join(here, top, "**", "*.py"), recursive=True))

    def find(parts: list[str]) -> str | None:       # the file of the module mhb.<parts>, or None
        base = os.path.join(here, *parts)
        for f in (base + ".py", os.path.join(base, "__init__.py")):
            if parts and os.path.isfile(f):
                return os.path.relpath(f, here).replace(os.sep, "/")
        return None

    def imports(rel: str) -> set[str]:
        tree = ast.parse(open(os.path.join(here, rel), encoding="utf-8").read())
        pkg = rel.split("/")[:-1]
        out = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    parts = a.name.split(".")
                    if parts == ["mhb"]:
                        out.add("__init__.py")      # import mhb, for mhb.__version__
                    elif parts[0] == "mhb":
                        out |= {f for i in range(2, len(parts) + 1) if (f := find(parts[1:i]))}
            elif isinstance(n, ast.ImportFrom):
                if n.level:
                    base = pkg[:len(pkg) - (n.level - 1)] if n.level > 1 else pkg
                    parts = base + (n.module.split(".") if n.module else [])
                elif n.module and n.module.split(".")[0] == "mhb":
                    parts = n.module.split(".")[1:]
                else:
                    continue
                out |= {f for i in range(1, len(parts) + 1) if (f := find(parts[:i]))}
                for a in n.names:
                    f = find(parts + [a.name])
                    if f:
                        out.add(f)
                    elif not parts:
                        out.add("__init__.py")      # a name of mhb/__init__.py, as __version__
        return out

    seen: set[str] = set()
    todo = list(WEB_ROOTS)
    while todo:
        for f in unit(todo.pop()):
            if f not in seen:
                seen.add(f)
                todo += sorted(imports(f) - seen)
    return sorted(seen)


def _web_code(here: str) -> bytes:
    """The source of the functions WEB_CODE of check.py in the folder `here`."""
    import ast
    text = open(os.path.join(here, "check.py"), encoding="utf-8").read()
    code = {n.name: ast.get_source_segment(text, n) for n in ast.parse(text).body
            if isinstance(n, ast.FunctionDef) and n.name in WEB_CODE}
    return b"".join(name.encode() + b"\0" + code[name].encode() + b"\0" for name in WEB_CODE)


@functools.cache
def web_builder_hash() -> str:
    """A hash of what shapes the pages of a volume besides its Markdown and its pictures (see WEB_ROOTS)."""
    return _web_hash(HERE)


def _web_hash(here: str) -> str:
    """web_builder_hash of the mhb in the folder `here`: the files of web_modules, the code of WEB_CODE, each file of
    mhb that is no Python (the strings of mhb/i18n/, letters.txt), the assets of WEB_ASSETS, and the version of
    pandoc. The names are relative, so all the clones and the copies on a computer share the key."""
    h = hashlib.sha256()
    files = [os.path.join(here, f) for f in web_modules(here)]
    files += sorted(f for f in glob.glob(os.path.join(here, "**", "*"), recursive=True)
                    if os.path.isfile(f) and not f.endswith((".py", ".pyc")) and "__pycache__" not in f)
    for pat in WEB_ASSETS:
        files += sorted(f for f in glob.glob(os.path.join(ASSETS, pat), recursive=True) if os.path.isfile(f))
    for f in files:
        h.update(os.path.relpath(f, ASSETS if f.startswith(ASSETS) else here).replace(os.sep, "/").encode() + b"\0")
        h.update(open(f, "rb").read())
    h.update(_web_code(here))
    try:
        h.update(subprocess.run(["pandoc", "--version"], capture_output=True, text=True).stdout.split("\n", 1)[0]
                 .encode())
    except OSError:
        pass
    return h.hexdigest()


# The modules of mhb that turn the Markdown of a volume into its PDF and EPUB. The Markdown itself (book.markdown)
# carries what the other modules make of the source, so a change of the check or of publish builds no book again.
BOOK_MODULES = ("latex.py", "epub.py", "cover.py", "fonts.py", "codestyle.py", "util.py", "paths.py", "strings.py")

# latex.nice() sets the priority of pandoc and tectonic, not what they write: book_builder_hash reads this text in its
# place, the text of mhb 0.2.46, so that MHB_NICE (mhb 0.2.47) and a later change of nice() build no book again
_NICE = re.compile(r"^def nice\(\).*?(?=^\S)", re.M | re.S)
_NICE_AS_HASHED = ('def nice() -> list[str]:\n'
                   '    """The prefix that runs a tool of the build at a low priority: the books build in parallel '
                   'beside other work."""\n'
                   '    return ["nice", "-n", "10"] if shutil.which("nice") else []\n\n\n')


# The messages of mhb/i18n/*/strings.yaml that no book reads: those of the web reader that came after mhb 0.2.48, and
# the names of the front and the back matter in a pack of learn3 (mhb pack).
# book_builder_hash leaves out their lines (each one line, "key: text"), so that a new message of the site builds no
# book again. A message that the PDF or the EPUB shows may not be here.
WEB_ONLY = ("site.on_page", "site.files_partial", "site.page_stale", "pack.front", "pack.back")

# The messages that md.py writes into the Markdown of a volume, and that came after mhb 0.2.48: the input key of a
# volume holds its Markdown, so a new message of this kind builds again only the books that print it.
IN_MARKDOWN = ("kind.lean_partial", "lean.partial", "lean.partial_link")


def _builder_bytes(path: str) -> bytes:
    """The bytes of a file of book_builder_hash: latex.py with _NICE_AS_HASHED for its nice(), and strings.yaml
    without the lines of WEB_ONLY and IN_MARKDOWN."""
    data = open(path, "rb").read()
    if os.path.basename(path) == "latex.py":
        text = data.decode("utf-8")
        data = _NICE.sub(lambda _: _NICE_AS_HASHED, text, count=1).encode("utf-8")
    elif os.path.basename(path) == "strings.yaml":
        lines = data.decode("utf-8").splitlines(keepends=True)
        data = "".join(x for x in lines if x.split(":", 1)[0] not in WEB_ONLY + IN_MARKDOWN).encode("utf-8")
    return data


@functools.cache
def book_builder_hash() -> str:
    """A hash of what shapes a book besides its Markdown: the modules of BOOK_MODULES, the templates and the fonts of
    tex/, the filters, the strings of mhb/i18n/, and the versions of pandoc and tectonic. The version of mhb is not in
    it: a release of mhb that does not change these builds no book again. Nor is the priority of the tools
    (latex.nice, _NICE_AS_HASHED), nor a message of the site or of a pack alone (WEB_ONLY), nor a message that the
    Markdown of a volume holds (IN_MARKDOWN)."""
    h = hashlib.sha256()
    files = [os.path.join(HERE, m) for m in BOOK_MODULES]
    files += sorted(glob.glob(os.path.join(HERE, "i18n", "*", "strings.yaml")))    # not the style rules of the check
    files += [os.path.join(HERE, "i18n", "languages.yaml")]
    for pat in ("tex/**/*", "filters/*"):
        files += sorted(f for f in glob.glob(os.path.join(ASSETS, pat), recursive=True) if os.path.isfile(f))
    for f in files:
        h.update(os.path.relpath(f, ASSETS if f.startswith(ASSETS) else HERE).encode() + b"\0")
        h.update(_builder_bytes(f))
    for tool in ("pandoc", "tectonic"):
        try:
            r = subprocess.run([tool, "--version"], capture_output=True, text=True)
            h.update(r.stdout.split("\n", 1)[0].encode())
        except OSError:
            pass
    return h.hexdigest()


def books_store() -> str:
    """The store of built books that every clone on the computer shares (see bookstore.py)."""
    from . import bookstore
    return bookstore.root()


def volume_key(book, v, md: str, fmts: set[str]) -> str:
    """The input key of a volume: its Markdown (the text, the numbers, the references, the concepts and the notation,
    in its language), its pictures, its title page and its metadata, and the modules of mhb that make a book of
    them. It is quick (no pandoc), and bookstore.lookup() gives the output key that it had before. The version and
    the date are not in it: a volume that did not change keeps the book of the release that built it, with the
    version and the date printed in it. The pictures count by their bytes (without a date and without the record of
    mhb figs), and only those of the language of the book. The folder of the clone is not in the key, so all the
    clones on a computer share the books."""
    from . import bookstore, epub, latex
    h = hashlib.sha256()
    for part in (book_builder_hash(), ",".join(sorted(fmts)), v.code, v.slug, v.title, v.lang, md,
                 latex.main_tex(book, v, "@VERSION@", "@DATE@"), epub.metadata(book, v, "@VERSION@", "@DATE@"),
                 epub.copyright_md(book, v, "@VERSION@", "@DATE@")):
        h.update(part.replace(os.path.abspath(book.root), "@ROOT@").encode())     # the same in each clone
        h.update(b"\0")
    for f in bookstore.figures(book.figdir(v), None if book.lang is None else book.lang.folder):
        h.update(os.path.relpath(f, book.root).encode() + b"\0" + bookstore.figure_bytes(f))
    # the words of the title page, the cover and the running heads, as the handbook gives them. Of series.yaml only
    # the title, the author and the license: a new volume in the list of the edition changes no other book
    se = book.series
    h.update(f"series\0{se.title}\0{se.author}\0{se.license}\0".encode())
    files = [os.path.join(book.root, "i18n", "languages.yaml")]
    files += sorted(glob.glob(os.path.join(book.root, "i18n", "*", "strings.yaml")))
    for f in files:
        if os.path.isfile(f):
            h.update(os.path.relpath(f, book.root).encode() + b"\0" + open(f, "rb").read())
    return h.hexdigest()[:20]


def glyph_places(v, chars, most: int = 5) -> list[str]:
    """The source lines of the volume (its translated files in a translated book) where each letter stands, `most`
    of each, as "  ᗮ (U+15EE) content/.../exercises.md:70": a failed build names the line to fix."""
    files = v.files
    out = []
    for c in chars:
        where = [f"{f.rel}:{n}" for f in files for n, ln in enumerate(f.text.splitlines(), 1) if c in ln]
        more = f" and {len(where) - most} more" if len(where) > most else ""
        out.append(f"  {c} (U+{ord(c):04X}) " + (", ".join(where[:most]) + more if where else
                                                 "in no page of the volume: look in refs/, concepts/ and notation/"))
    return out


def book_jobs() -> int:
    """The books built at once: $MHB_JOBS, else the cores less two (one tectonic or pandoc uses one core; two stay
    for the rest of the computer). The builds run under nice."""
    return int(os.environ.get("MHB_JOBS") or 0) or max(1, (os.cpu_count() or 1) - 2)


def cmd_build(args) -> int:
    """Build the books of the volumes. First the figures of all the volumes, a process for each volume and as many
    processes as the cores. Then, one volume at a time, the Markdown and the input key: a volume whose key is in the
    store (bookstore.py) takes its books from there. Then the other volumes, `--jobs` at a time: the LaTeX and EPUB
    sources, their output key, and tectonic and pandoc only when the store has no book under that key. A volume
    that fails does not stop the others; each volume writes its own build.log, and the summary at the end names the
    volumes that failed."""
    import threading
    import traceback

    from . import bookstore, epub, figs, latex, overfull, pool
    from .book import out_name
    from .fonts import ensure_fonts
    book = load(args)
    version = args.version or version_of(book.root)
    date = args.date or datetime.date.today().isoformat()
    fmts = set(args.formats.split(","))
    out = os.path.abspath(args.out if os.path.isabs(args.out) else os.path.join(book.root, args.out))
    os.makedirs(out, exist_ok=True)
    use_store = not args.no_cache and "tex" not in fmts
    exts = [e for e in ("pdf", "epub") if e in fmts]
    lang = None if book.lang is None else book.lang.folder
    report, todo, stored = {}, [], 0
    lock = threading.Lock()
    replaced = [0, 0]         # the older books that new ones replaced in the store (bookstore.replace_old), and bytes

    def deliver(info: dict, src_dir: str, name: str):
        for ext in exts:
            src = os.path.join(src_dir, f"main.{ext}")
            if os.path.exists(src):
                figs.copy(src, os.path.join(out, f"{name}.{ext}"))     # a clone of the store on APFS: no new space
                info[ext] = os.path.join(out, f"{name}.{ext}")
        if "pdf" in info and (n := latex.pdf_pages(info["pdf"])):
            info["pages"] = n
        if "pdf" in info and (wide := overfull.stored(src_dir)) is not None:
            info["overfull"] = wide

    vols = [v for v in pick(book, args.volume) if v.chapters]
    for v in pick(book, args.volume):
        if not v.chapters:
            print(f"{v.code} {v.title}: no chapters yet, not built", file=sys.stderr)
    # the figures of all the volumes at once, a process for each volume, as many as the cores (figs.run_volumes)
    codes = ",".join(v.code for v in vols)
    failed = figs.run(book.root, codes, jobs=pool.fig_jobs())[1] if vols else []
    if book.lang is not None and vols:        # the pictures with translated labels, where a sidecar gives them
        failed += figs.run(book.root, codes, jobs=pool.fig_jobs(), lang=book.lang.tag)[1]
    for v in vols:
        bad = [f for f in failed if f.startswith(f"{v.code}/")]
        if bad:
            print(f"{v.code}: figures that failed: {', '.join(bad)}", file=sys.stderr)
    for v in vols:                             # the Markdown and the input key, one volume at a time
        md, info, _ = book.markdown(v)
        if book.lang is not None:
            info["translation"] = dict(v.translation)
        d = os.path.join(out, v.code if book.lang is None else f"{v.code}-{lang}")
        os.makedirs(d, exist_ok=True)
        name = out_name(v, version)
        ikey = volume_key(book, v, md, fmts) if use_store else ""
        okey = bookstore.lookup(ikey) if ikey else ""
        if okey and bookstore.complete(okey, fmts):
            deliver(info, bookstore.entry(okey), name)
            bookstore.touch(bookstore.entry(okey))     # in use: the prune keeps it
            info["cached"] = True
            report[v.code] = info
            stored += 1
            print(f"{v.code} {v.title}: unchanged, from the store", file=sys.stderr)
            for line in overfull.warning(info.get("overfull", [])):   # the release log names them for each volume
                print(line, file=sys.stderr)
            continue
        todo.append((v, md, info, d, name, ikey))

    def one(v, md, info, d, name, ikey) -> bool:
        """Build one volume; give back True when it failed. No exception leaves: the other volumes go on."""
        log: list[str] = []
        t0 = time.time()
        try:
            parts: dict = {}
            if fmts & {"tex", "pdf"}:
                i, p = latex.prepare(book, v, md, d, version, date, log=log)
                info.update(i)
                parts.update(p)
            if "epub" in fmts:
                parts.update(epub.prepare(book, v, md, d, version, date, cover=parts.get("cover")))
            okey = bookstore.output_key(parts, bookstore.figures(book.figdir(v), lang), book.root, fmts) \
                if ikey else ""
            if okey and bookstore.complete(okey, fmts):     # the same sources as a book in the store: no tectonic
                deliver(info, bookstore.entry(okey), name)
                bookstore.touch(bookstore.entry(okey))
                bookstore.link(ikey, okey)
                info["cached"] = "sources"
                gone = bookstore.replace_old(okey)
            else:
                gone = 0
                if "pdf" in fmts:
                    info.update(latex.compile_pdf(book, v, d, seed=bookstore.seed_dir(d) if use_store else ""))
                    wide = overfull.of_build(d, [(f.rel, f.text) for f in v.files])
                    if wide is not None:
                        info["overfull"] = wide
                if "epub" in fmts:
                    info.update(epub.compile_epub(book, v, d))
                deliver(info, d, name)
                ok = info.get("ok") is not False and info.get("epub_ok") is not False \
                    and not info.get("missing_glyphs") \
                    and all(os.path.exists(os.path.join(d, f"main.{e}")) for e in exts)
                if okey and ok:
                    try:
                        kept = [os.path.join(d, f"main.{e}") for e in exts]
                        if "overfull" in info:          # its wide boxes go with the book: a later build reports them
                            kept.append(os.path.join(d, overfull.FILE))
                        bookstore.put(okey, kept)
                        bookstore.link(ikey, okey)
                        gone = bookstore.replace_old(okey)     # only a book that passed replaces the old ones
                    except OSError as e:
                        log.append(f"the book is not kept in the store {bookstore.root()}: {e}")
            if gone:
                with lock:
                    replaced[0] += 1
                    replaced[1] += gone
        except Exception:        # noqa: BLE001  a bug or a missing tool in one volume: report it, go on
            info["ok"] = False
            info["error"] = traceback.format_exc()
        info["build_s"] = round(time.time() - t0, 1)
        err = info.pop("error", None)
        if info.get("missing_glyphs"):       # no font of the chain has the letter: the PDF shows a gap in its place
            log.append("fault: missing glyphs, no font of mhb/fonts.py CHAIN has "
                       + ", ".join(f"{c} (U+{ord(c):04X}, {n} times)" for c, n in info["missing_glyphs"].items())
                       + "; add a font to CHAIN or a drawing to LOOKALIKE")
            log += glyph_places(v, info["missing_glyphs"])
        log += overfull.warning(info.get("overfull", []))      # a warning: the build of the volume goes on
        failed_build = info.get("ok") is False or info.get("epub_ok") is False or bool(info.get("missing_glyphs"))
        text = f"{v.code} {v.title}: " + json.dumps(info) + "\n" + "".join(x.rstrip() + "\n" for x in log)
        if err:
            text += err.rstrip() + "\n"
        with contextlib.suppress(OSError):
            open(os.path.join(d, "build.log"), "w", encoding="utf-8").write(text)
        with lock:            # one block per volume, whole, in the order they finish
            report[v.code] = info
            sys.stderr.write(text)
            sys.stderr.flush()
        return failed_build

    jobs = max(1, min(args.jobs or book_jobs(), len(todo) or 1))
    failures = []
    if todo:
        print(f"mhb build: {len(todo)} book{"s" * (len(todo) != 1)} to build, {jobs} at a time", file=sys.stderr)
        if fmts & {"tex", "pdf"}:
            ensure_fonts()             # once, before the builds that read the fonts at the same time
        with ThreadPoolExecutor(jobs) as pool:        # tectonic and pandoc run as processes, one core each
            for t, failed_build in zip(todo, pool.map(lambda t: one(*t), todo), strict=True):
                if failed_build:
                    failures.append(t[0].code)
    report = {v.code: report[v.code] for v in pick(book, args.volume) if v.code in report}
    json.dump(report, open(os.path.join(out, "report.json"), "w"), indent=1)
    reused = sum(1 for i in report.values() if i.get("cached") == "sources")
    if wide := {c: i["overfull"] for c, i in report.items() if i.get("overfull")}:
        print(f"mhb build: boxes past the right margin by {overfull.MIN_PT:g} pt or more in {len(wide)} volume"
              f"{"s" * (len(wide) != 1)}: " + ", ".join(f"{c} ({len(b)}, up to {b[0]['pt']:.1f} pt)"
                                                       for c, b in wide.items()), file=sys.stderr)
    print(f"mhb build: {len(todo) - reused - len(failures)} built, {stored + reused} from the store"
          + (f" ({reused} by their sources)" if reused else "")
          + (f", {len(failures)} failed: {', '.join(failures)}" if failures else ""), file=sys.stderr)
    if replaced[0]:
        print(f"mhb build: the older books of {replaced[0]} volume{"s" * (replaced[0] != 1)} removed from the store "
              f"({replaced[1] / 1e6:.1f} MB): new ones replace them", file=sys.stderr)
    return 1 if failures else 0


def main(argv=None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=argparse.SUPPRESS,
                        help="the checkout of the handbook (default: $MHB_ROOT, else the nearest folder above with an "
                        "EDITION file, else the current folder)")
    ap = argparse.ArgumentParser(prog="mhb", parents=[common], description="Check and build the handbook.")
    ap.add_argument("--version", action="version", version=f"mhb {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", parents=[common], help="check the source and print the diagnostics")
    c.add_argument("--volume", default="all")
    c.add_argument("--format", choices=("text", "json", "github"), default="text")
    c.add_argument("--allowed", action="store_true", help="list the mhb:allow comments and what each allows")
    c.add_argument("--lang", default="en", help="check the translation into this language (as vi) instead of English")
    c.add_argument("--no-web", action="store_true", help="skip the dry run of the web reader (P001), which takes "
                   "pandoc and about 5 seconds a volume")
    c.add_argument("--jobs", type=int, default=0, help="the volumes checked at once, a process each (default "
                   "$MHB_CHECK_JOBS, else $MHB_JOBS, else the cores less two); 1 checks them one after "
                   "another")
    b = sub.add_parser("build", parents=[common], help="write the PDF and the EPUB of each volume")
    b.add_argument("--volume", default="all")
    b.add_argument("--formats", default="pdf,epub", help="a list of tex, pdf and epub")
    b.add_argument("--out", default="build", help="the output folder, relative to the root (default build/)")
    b.add_argument("--date", default="", help="the date on the title page (default today)")
    b.add_argument("--version", dest="version", default="", help="the version in the file names (default git tag)")
    b.add_argument("--no-cache", action="store_true", help="build again even when the cache has the volume")
    b.add_argument("--jobs", type=int, default=0,
                   help="the books built at once (default $MHB_JOBS, else the cores less two)")
    b.add_argument("--lang", default="en", help="build the volume in this language (as vi): the English volume with "
                   "the translated text, and English where a file is not translated yet")
    f = sub.add_parser("figs", parents=[common],
                       help="draw the figures of figs/<code>/ beside their programs and into .cache/figs/")
    f.add_argument("--volume", default="all")
    f.add_argument("--only", default="", help="draw only the figures whose names contain this text")
    f.add_argument("--force", action="store_true", help="draw again even when the cache is current")
    f.add_argument("--rehash", action="store_true", help="write the hash of mhb 0.2.17 (the program and the helpers "
                   "it imports) into the records of the pictures that have the hash of 0.2.16, and draw nothing")
    f.add_argument("--index", action="store_true", help="write figs/<code>/README.md, the map of the figures, and "
                   "draw nothing")
    f.add_argument("--lang", default="", help="also draw the pictures with the labels of this language (as vi), "
                   "for the programs with a sidecar i18n/<folder>/figs/<code>/<program>.yaml; with no --lang, of each "
                   "active language that has sidecars; --lang en draws only the English pictures")
    f.add_argument("--where", default="", metavar="NAME", help="print the program of a figure (name or fig: label) "
                   "and the places that use it, and draw nothing")
    n = sub.add_parser("number", parents=[common], help="print the labels with their numbers")
    n.add_argument("--volume", default="all")
    t = sub.add_parser("i18n", parents=[common], help="the state of the translations")
    t.add_argument("action", choices=("status",))
    t.add_argument("--lang", default="all", help="a list of language tags (default all but English)")
    t.add_argument("--volume", default="all")
    t.add_argument("--files", action="store_true", help="list each file that is not current, with its hash")
    website.add_parser(sub, common)
    release.add_parser(sub, common)
    publish.add_parser(sub, common)
    rules.add_parser(sub, common)
    figlint.add_parser(sub, common)
    learnpack.add_parser(sub, common)
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return int(e.code or 0) and 2
    args.root = getattr(args, "root", "")
    cmds = {"check": cmd_check, "build": cmd_build, "figs": cmd_figs, "number": cmd_number, "i18n": cmd_i18n,
            "site": website.cmd_site, "release": release.cmd_release,
            "publish": publish.cmd_publish, "rules": rules.cmd_rules,
            "figlint": figlint.cmd_figlint, "pack": learnpack.cmd_pack}
    return cmds[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
