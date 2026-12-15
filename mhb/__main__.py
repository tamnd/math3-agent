"""mhb: check the source of the handbook and build its volumes.

    mhb check  [--volume A1,A2|all] [--lang vi] [--format text|json|github] [--allowed]
    mhb build  [--volume A1|all] [--lang vi] [--formats tex,pdf,epub] [--out build] [--date YYYY-MM-DD] [--no-cache]
    mhb figs   [--volume A1|all] [--only NAME] [--force] [--index] [--where NAME|fig:LABEL] [--lang vi]
    mhb number [--volume A1|all]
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
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

import yaml

from . import __version__, publish, release, rules, website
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
        pin = str((yaml.safe_load(open(p, encoding="utf-8")) or {}).get("agent_version") or "")
    except (OSError, yaml.YAMLError, AttributeError):
        return ""
    want = pin.removeprefix("v")
    if not want or want == "pending" or want == __version__:
        return ""
    return f"mhb: warning: EDITION pins math3-agent {pin}, but this is mhb {__version__}"


def load(args, lang: str = ""):
    """The book of the handbook, in the language of --lang (English by default)."""
    from .book import Book
    root = find_root(args.root)
    if not os.path.isdir(os.path.join(root, "content")):
        raise SystemExit(f"mhb: {root} has no content/ folder; give the handbook with --root")
    if w := edition_warning(root):
        print(w, file=sys.stderr)
    lang = lang or getattr(args, "lang", "en") or "en"
    try:
        return Book(root, lang)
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
    from . import figs
    root = find_root(args.root)
    if args.where:
        lines = figs.where(root, args.where)
        print("\n".join(lines) if lines else f"no figure {args.where}")
        return 0 if lines else 1
    if args.rehash:
        for path in figs.rehash(root, args.volume):
            print(path)
        return 0
    drawn, failed = figs.run(root, args.volume, only=args.only, force=args.force)
    print(f"{drawn} figures drawn, {len(failed)} failed", file=sys.stderr)
    if args.lang != "en":
        try:
            n, bad = figs.run(root, args.volume, only=args.only, force=args.force, lang=args.lang)
        except ValueError as e:
            raise SystemExit(f"mhb: {e}") from None
        print(f"{n} figures drawn with the labels of {args.lang} (the sidecars of i18n/), {len(bad)} failed",
              file=sys.stderr)
        failed += bad
    for f in failed:
        print(f"failed: {f}")
    if args.index:
        for path in figs.write_index(root, args.volume):
            print(f"index: {os.path.relpath(path, root)}", file=sys.stderr)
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
            ready = "; a release includes it" if languages.whole(files) else ""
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


# The modules of mhb that do not shape the pages of the web reader: the releases, the deploys, the stamp and the
# version. A new mhb that changes only these keeps the dry runs of the reader (check.web_store()).
NOT_WEB = ("__init__.py", "publish.py", "release.py", "gitsync.py", "stamp.py", "csp.py", "lean.py", "budget.py")


@functools.cache
def web_builder_hash() -> str:
    """A hash of what shapes the pages of a volume besides its Markdown and its pictures: the modules of mhb but
    NOT_WEB, the assets of web/ and filters/, the strings of mhb/i18n/, and the version of pandoc. The names are
    relative, so all the clones and the copies on a computer share the key."""
    h = hashlib.sha256()
    files = sorted(f for f in glob.glob(os.path.join(HERE, "*.py")) if os.path.basename(f) not in NOT_WEB)
    files += sorted(glob.glob(os.path.join(HERE, "i18n", "**", "*.yaml"), recursive=True))
    for pat in ("web/**/*", "filters/*"):
        files += sorted(f for f in glob.glob(os.path.join(ASSETS, pat), recursive=True) if os.path.isfile(f))
    for f in files:
        h.update(os.path.relpath(f, ASSETS if f.startswith(ASSETS) else HERE).encode() + b"\0")
        h.update(open(f, "rb").read())
    try:
        h.update(subprocess.run(["pandoc", "--version"], capture_output=True, text=True).stdout.split("\n", 1)[0]
                 .encode())
    except OSError:
        pass
    return h.hexdigest()


# The modules of mhb that turn the Markdown of a volume into its PDF and EPUB. The Markdown itself (book.markdown)
# carries what the other modules make of the source, so a change of the check or of publish builds no book again.
BOOK_MODULES = ("latex.py", "epub.py", "cover.py", "fonts.py", "codestyle.py", "util.py", "paths.py", "strings.py")


@functools.cache
def book_builder_hash() -> str:
    """A hash of what shapes a book besides its Markdown: the modules of BOOK_MODULES, the templates and the fonts of
    tex/, the filters, the strings of mhb/i18n/, and the versions of pandoc and tectonic. The version of mhb is not in
    it: a release of mhb that does not change these builds no book again."""
    h = hashlib.sha256()
    files = [os.path.join(HERE, m) for m in BOOK_MODULES]
    files += sorted(glob.glob(os.path.join(HERE, "i18n", "*", "strings.yaml")))    # not the style rules of the check
    files += [os.path.join(HERE, "i18n", "languages.yaml")]
    for pat in ("tex/**/*", "filters/*"):
        files += sorted(f for f in glob.glob(os.path.join(ASSETS, pat), recursive=True) if os.path.isfile(f))
    for f in files:
        h.update(os.path.relpath(f, ASSETS if f.startswith(ASSETS) else HERE).encode() + b"\0")
        h.update(open(f, "rb").read())
    for tool in ("pandoc", "tectonic"):
        try:
            r = subprocess.run([tool, "--version"], capture_output=True, text=True)
            h.update(r.stdout.split("\n", 1)[0].encode())
        except OSError:
            pass
    return h.hexdigest()


def books_store() -> str:
    """The store of built books that every clone on the computer shares: $MHB_BOOK_DIR, else
    $XDG_CACHE_HOME/mhb/books (~/.cache/mhb/books). An entry is <key>/ with main.pdf and main.epub (see volume_key);
    aux/<volume>/ keeps the aux, toc and bookmark files of the last good build of a volume (latex.run_tex)."""
    return os.environ.get("MHB_BOOK_DIR") or os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "mhb", "books")


_PDF_VOLATILE = re.compile(rb"/(?:CreationDate|ModDate) *\([^)]*\)|/ID *\[[^\]]*\]")
_VARIANT = re.compile(r"\.([a-z]{2,3}(?:-[a-z]+)?)\.(?:pdf|svg|png)$")


def figure_bytes(path: str) -> bytes:
    """The bytes of a drawn figure without the date and the id that tectonic writes in a PDF: a figure drawn again
    from the same program gives the same bytes, so the books that use it are not built again."""
    data = open(path, "rb").read()
    return _PDF_VOLATILE.sub(b"", data) if path.endswith(".pdf") else data


def volume_key(book, v, md: str, fmts: set[str]) -> str:
    """What the PDF and the EPUB of a volume are made from: its Markdown (the text, the numbers, the references, the
    concepts and the notation, in its language), its pictures, its title page and its metadata, and the builder.
    The version and the date are not in the key: a volume that did not change keeps the book of the release that
    built it, with the version and the date printed in it, so a release builds only the volumes that changed. The
    pictures count by their bytes (without a date), not by their records, and only those of the language of the
    book: a new picture of the Vietnamese book does not build the English one again. The folder of the clone is not
    in the key, so all the clones on a computer share the books."""
    from . import epub, latex
    h = hashlib.sha256()
    for part in (book_builder_hash(), ",".join(sorted(fmts)), v.code, v.slug, v.title, v.lang, md,
                 latex.main_tex(book, v, "@VERSION@", "@DATE@"), epub.metadata(book, v, "@VERSION@", "@DATE@"),
                 epub.copyright_md(book, v, "@VERSION@", "@DATE@")):
        h.update(part.replace(os.path.abspath(book.root), "@ROOT@").encode())     # the same in each clone
        h.update(b"\0")
    mine = None if book.lang is None else book.lang.folder
    figures = []
    for f in sorted(glob.glob(os.path.join(book.figdir(v), "*"))):
        m = _VARIANT.search(f)
        if not f.endswith(".hash") and (m is None or m.group(1) == mine):
            figures.append(f)
    for f in figures:
        if os.path.isfile(f):
            h.update(os.path.relpath(f, book.root).encode() + b"\0" + figure_bytes(f))
    # the words of the title page, the cover and the running heads, as the handbook gives them
    files = [os.path.join(book.root, "content", "series.yaml"), os.path.join(book.root, "i18n", "languages.yaml")]
    files += sorted(glob.glob(os.path.join(book.root, "i18n", "*", "strings.yaml")))
    for f in files:
        if os.path.isfile(f):
            h.update(os.path.relpath(f, book.root).encode() + b"\0" + open(f, "rb").read())
    return h.hexdigest()[:20]


BOOK_JOBS = max(1, (os.cpu_count() or 2) - 1)     # books at once: each tectonic uses one core


def cmd_build(args) -> int:
    from . import epub, figs, latex
    from .book import out_name
    book = load(args)
    version = args.version or version_of(book.root)
    date = args.date or datetime.date.today().isoformat()
    fmts = set(args.formats.split(","))
    out = os.path.abspath(args.out if os.path.isabs(args.out) else os.path.join(book.root, args.out))
    os.makedirs(out, exist_ok=True)
    store = books_store()
    report, bad, todo = {}, False, []
    for v in pick(book, args.volume):          # the figures, the Markdown and the key, one volume at a time
        if not v.chapters:
            print(f"{v.code} {v.title}: no chapters yet, not built", file=sys.stderr)
            continue
        drawn, failed = figs.run(book.root, v.code)
        if book.lang is not None:        # the pictures with translated labels, where a sidecar gives them
            failed += figs.run(book.root, v.code, lang=book.lang.tag)[1]
        if failed:
            print(f"{v.code}: figures that failed: {', '.join(failed)}", file=sys.stderr)
        md, info, _ = book.markdown(v)
        if book.lang is not None:
            info["translation"] = dict(v.translation)
        d = os.path.join(out, v.code if book.lang is None else f"{v.code}-{book.lang.folder}")
        os.makedirs(d, exist_ok=True)
        name = out_name(v, version)
        cdir = ""
        if not args.no_cache and "tex" not in fmts:
            cdir = os.path.join(store, volume_key(book, v, md, fmts))
            if all(os.path.exists(os.path.join(cdir, f"main.{e}")) for e in ("pdf", "epub") if e in fmts):
                for ext in ("pdf", "epub"):
                    if ext in fmts:
                        shutil.copy(os.path.join(cdir, f"main.{ext}"), os.path.join(out, f"{name}.{ext}"))
                        info[ext] = os.path.join(out, f"{name}.{ext}")
                info["cached"] = True
                with contextlib.suppress(OSError):
                    os.utime(cdir)      # in use: the prune of mhb publish keeps it
                if "pdf" in fmts and (n := latex.pdf_pages(info["pdf"])):
                    info["pages"] = n      # the count of the cached PDF, as a new build gives it
                report[v.code] = info
                print(f"{v.code} {v.title}: unchanged, from the cache", file=sys.stderr)
                continue
        todo.append((v, md, info, d, name, cdir))

    def one(v, md, info, d, name, cdir) -> bool:
        seed = "" if args.no_cache else os.path.join(store, "aux", os.path.basename(d))
        if fmts & {"tex", "pdf"}:
            info.update(latex.build(book, v, md, d, version, date, pdf="pdf" in fmts, seed=seed))
        if "epub" in fmts:
            info.update(epub.build(book, v, md, d, version, date))
        for ext in ("pdf", "epub"):
            src = os.path.join(d, f"main.{ext}")
            if ext in fmts and os.path.exists(src):
                shutil.copy(src, os.path.join(out, f"{name}.{ext}"))
                info[ext] = os.path.join(out, f"{name}.{ext}")
        err = info.pop("error", None)
        report[v.code] = info
        print(f"{v.code} {v.title}: " + json.dumps(info), file=sys.stderr)
        if err:
            print(err, file=sys.stderr)
        failed_build = info.get("ok") is False or info.get("epub_ok") is False
        if cdir and not failed_build:
            try:           # through a temporary folder, so that a store entry is whole or absent
                os.makedirs(store, exist_ok=True)
                tmp = tempfile.mkdtemp(prefix=".new-", dir=store)
                for ext in ("pdf", "epub"):
                    if ext in fmts:
                        shutil.copy(os.path.join(d, f"main.{ext}"), tmp)
                if os.path.isdir(cdir):
                    shutil.rmtree(cdir, ignore_errors=True)
                os.rename(tmp, cdir)
            except OSError as e:
                print(f"{v.code}: the book is not kept in the store {store}: {e}", file=sys.stderr)
        return failed_build

    jobs = max(1, min(args.jobs or BOOK_JOBS, len(todo) or 1))
    if todo:
        print(f"mhb build: {len(todo)} books to build, {jobs} at a time", file=sys.stderr)
    with ThreadPoolExecutor(jobs) as pool:        # tectonic and pandoc run as processes, one core each
        for failed_build in pool.map(lambda t: one(*t), todo):
            bad = bad or failed_build
    report = {v.code: report[v.code] for v in pick(book, args.volume) if v.code in report}
    json.dump(report, open(os.path.join(out, "report.json"), "w"), indent=1)
    return 1 if bad else 0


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
    b = sub.add_parser("build", parents=[common], help="write the PDF and the EPUB of each volume")
    b.add_argument("--volume", default="all")
    b.add_argument("--formats", default="pdf,epub", help="a list of tex, pdf and epub")
    b.add_argument("--out", default="build", help="the output folder, relative to the root (default build/)")
    b.add_argument("--date", default="", help="the date on the title page (default today)")
    b.add_argument("--version", dest="version", default="", help="the version in the file names (default git tag)")
    b.add_argument("--no-cache", action="store_true", help="build again even when the cache has the volume")
    b.add_argument("--jobs", type=int, default=int(os.environ.get("MHB_JOBS") or 0),
                   help="the books built at once (default $MHB_JOBS, else the cores less one)")
    b.add_argument("--lang", default="en", help="build the volume in this language (as vi): the English volume with "
                   "the translated text, and English where a file is not translated yet")
    f = sub.add_parser("figs", parents=[common],
                       help="draw the figures of figs/<code>/ beside their programs and into .cache/figs/")
    f.add_argument("--volume", default="all")
    f.add_argument("--only", default="", help="draw only the figures whose names contain this text")
    f.add_argument("--force", action="store_true", help="draw again even when the cache is current")
    f.add_argument("--rehash", action="store_true", help="write the hash of mhb 0.2.17 (the program and the helpers "
                   "it imports) into the records of the pictures that have the hash of 0.2.16, and draw nothing")
    f.add_argument("--index", action="store_true", help="also write figs/<code>/README.md, the map of the figures")
    f.add_argument("--lang", default="en", help="also draw the pictures with the labels of this language (as vi), "
                   "for the programs with a sidecar i18n/<folder>/figs/<code>/<program>.yaml")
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
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return int(e.code or 0) and 2
    args.root = getattr(args, "root", "")
    cmds = {"check": cmd_check, "build": cmd_build, "figs": cmd_figs, "number": cmd_number, "i18n": cmd_i18n,
            "site": website.cmd_site, "release": release.cmd_release,
            "publish": publish.cmd_publish, "rules": rules.cmd_rules}
    return cmds[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
