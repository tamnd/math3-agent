"""The checks of `mhb check`.

Each diagnostic has a code of the list of codes, a file, a line and a column. The checks run in these steps:

1. The loader reads series.yaml, volume.yaml, chapter.yaml and the tree (S001, S003), the concept registry
   concepts/*.yaml (S003, C002 for a home that is no section, C005 for the graph) and the notation registry
   notation/registry.yaml (S003, C007, C008).
2. The text rules of style.py run on each Markdown and YAML file under content/ (W001, S004, S005), with
   letters.py (S015, a letter that no font of the books has) and lists.py (S016, S017 and S018, the lists
   and items that pandoc prints wrong), and the prose checks of prose.py on each Markdown file (W002 to W006).
3. The converter reads every volume twice, as the build does, and reports the forms it cannot read (S004), labels with a
   wrong prefix or defined twice (R001), references to no label (R002 in a complete volume; R010, a warning, an open
   reference, in a draft volume, whose label may come with a chapter not written yet), a kind word right before a
   reference that prints it again (R011, a warning) or another noun of a numbered thing there (R012, a warning), a
   reference with a capital in its kind, as `@Thm:x`, which prints as it is (R013),
   figures that come before the text refers to them (R004), citations of works that are not in refs/ (R005), an
   exercise with two solutions or two hints (E002), figures with no program (F001), bold terms that are not at the home
   of their concept (C001), concepts used before their home (C003) or from a volume that is not a prerequisite (C006),
   references to a Link section (C006), and the promises, forward references to concepts with no home (C009, listed).
4. For each volume that the converter read: each concept homed in the volume has its bold term at its home and is
   in the `concepts` of its chapter (C002); each chapter has the parts of its anatomy (S002); the pages keep to the
   budgets (B001, B002); and each figure program has its picture figs/<code>/<name>.svg beside it, drawn from the
   program as it is now (F003); and the Lean checks of lean.py: each formal statement has a tie or a reason (L001),
   each tie has a proof at the levels that need one (L003, L004), and the Lean boxes agree with the ties (L006).
5. A dry run of the web reader of reader.py on the same volumes, in English and in each language of the site, as
   the deploy runs it (P001: a figure that the reader cannot use, or an error of the reader), and each formula of
   its pages through KaTeX as the site renders it (P003, texcheck.py). It needs pandoc, and it runs again only for
   a volume that changed after its last dry run that passed.
6. For the whole series: the tables of symbols of every volume agree with the notation registry (C007, C008), also
   with `--volume`, because a new form of the registry can take the symbols of another volume; each entry of
   lean/book.json names a label of a matching kind (L002), book.json is clean and comes from the pin of EDITION
   (L005), each released label still exists (R003), each record of refs/ is cited (R005, a warning) and keeps to
   the schema of refs.py (R006), the list of languages is well formed (S003), and the
   strings of each language agree with English (I003, in languages.py).

With `--lang` (a book of another language), `check_lang` runs instead: the checks of translation.py on the files of
i18n/<folder>/ (I001 for the structure and the front matter, I004 for a banned word, I005 for text that is not in NFC,
and the text rules W001, S005 and S015), the faults that the converter finds in them (R002), the terms of the concept
registry (I002, a warning), the labels of the figures that no sidecar translates (I006, a warning), a name in the
map `alt:` of a sidecar that is no figure (I007), and the strings (I003), and the dry run of the reader of the language
(P001).

A comment `<!-- mhb:allow CODE reason -->` (in YAML `# mhb:allow CODE reason`) on the line before allows the
diagnostics of that code on its line. The reason is required. `mhb check --allowed` lists the allowances.

The diagnostics come out sorted by file and line. A fault fails the check; a warning does not.
"""

from __future__ import annotations

import contextlib
import dataclasses
import functools
import glob
import json
import os
import re
import sys
from dataclasses import dataclass

from . import budget, fonts, languages, lean, letters, lists, notation, pool, prose, style
from .book import Book
from .content import _line_of
from .diag import FAULT, WARNING, Diag, Diags

ALLOW = re.compile(r"^\s*(?:<!--|#)\s*mhb:allow\s+([A-Z][0-9]{3}(?:\s*,\s*[A-Z][0-9]{3})*)\s*(.*?)\s*(?:-->)?\s*$")
WARNINGS = ("W003", "W004", "W005", "W006", "W008")


@dataclass(frozen=True)
class Allowance:
    path: str
    line: int          # the line of the comment
    codes: tuple[str, ...]
    reason: str
    used: int = 0      # the diagnostics it allowed

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {', '.join(self.codes)} allowed ({self.used}): {self.reason}"


def _files(book: Book):
    """(path, relative path) of each Markdown and YAML file under content/."""
    base = os.path.join(book.root, "content")
    for d, dirs, files in os.walk(base):
        dirs.sort()
        for name in sorted(files):
            if name.endswith((".md", ".yaml")):
                path = os.path.join(d, name)
                yield path, os.path.relpath(path, book.root).replace(os.sep, "/")


def _style_salt(book: Book) -> bytes:
    """What the style faults of a file depend on beside its text: the code of style.py, prose.py, lists.py and
    letters.py with its table and fonts.py, and the word lists (mhb/i18n/<lang>/style.yaml and style/banned.yaml of the
    handbook)."""
    import hashlib
    h = hashlib.sha256()
    for p in (style.__file__, prose.__file__, lists.__file__, letters.__file__, letters.TABLE, fonts.__file__,
              os.path.join(prose.HERE, "i18n", book.s.lang, "style.yaml"),
              os.path.join(book.root, "style", "banned.yaml")):
        with contextlib.suppress(OSError):
            h.update(p.rsplit(os.sep, 1)[-1].encode() + b"\0" + open(p, "rb").read() + b"\0")
    return h.digest()


def _style(book: Book, diags: Diags):
    """W001, S015, S016, S017, S018 and the faults of prose.py, file by file. The faults of a file are kept in
    check_store()/style/ by the sha256 of its text and of _style_salt(), so a check after a change of one chapter
    reads the style of that chapter only (MHB_NO_CHECK_CACHE=1 reads all again)."""
    import hashlib
    words = None
    salt = _style_salt(book)
    keep = os.environ.get("MHB_NO_CHECK_CACHE", "") in ("", "0")
    top = os.path.join(check_store(), "style")
    for path, rel in _files(book):
        raw = open(path, "rb").read()
        md = rel.endswith(".md")
        k = hashlib.sha256(salt + (b"md" if md else b"yaml") + b"\0" + raw).hexdigest()
        f_ = os.path.join(top, k[:2], k + ".json")
        found = None
        if keep:
            with contextlib.suppress(OSError, ValueError, TypeError):
                found = [style.Fault(**x) for x in json.load(open(f_, encoding="utf-8"))]
                _touch_file(f_)
        if found is None:
            text = raw.decode("utf-8")
            found = style.check_text(text, md) + style.dash_faults(text, md) + letters.check(text)
            if md:
                words = words or prose.load_words(book.root, book.s.lang)
                found += lists.check(text) + prose.check(text, words)
            with contextlib.suppress(OSError):
                os.makedirs(os.path.dirname(f_), exist_ok=True)
                tmp = f"{f_}.{os.getpid()}"
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump([dataclasses.asdict(x) for x in found], fh)
                os.replace(tmp, f_)
        for f in found:
            add = diags.warn if f.code in WARNINGS else diags.fault
            add(rel, f.line, f.col, f.code, f.message, f.hint)


def _registry_dashes(book: Book, diags: Diags):
    """W009 in the text fields of refs/*.yaml and concepts/*.yaml, which the site, the EPUB and the PDF print: `--` and
    `---`, which pandoc prints as dashes, and the em and en dashes, which W001 reads only under content/. S015 in
    refs/*.yaml; the terms of concepts/ in Chinese and Japanese are for the site, which prints with the fonts of the
    reader."""
    for folder in ("refs", "concepts"):
        for path in sorted(glob.glob(os.path.join(book.root, folder, "*.yaml"))):
            text = open(path, encoding="utf-8").read()
            rel = os.path.relpath(path, book.root).replace(os.sep, "/")
            for f in style.dash_faults(text, False, dashes=True) + (letters.check(text) if folder == "refs" else []):
                diags.fault(rel, f.line, f.col, f.code, f.message, f.hint)


def _concepts(book: Book, v, conv, diags: Diags):
    """C002: each concept homed in the volume has its bold term at its home, and chapter.yaml lists the concepts
    homed in the chapter."""
    reg = book.concepts
    for c in reg.concepts.values():
        if c.home and c.home.volume == v.code and c.id not in conv.bolded:
            diags.fault(c.path, c.line, 1, "C002", f"the concept {c.id} has no bold term **{c.term_of()}** at its "
                        f"home {c.home_key}", f"write **{c.term_of()}** where {c.home.file} defines it")
    for ch in v.chapters:
        homed = {c.id for c in reg.concepts.values() if c.home and c.home.volume == v.code
                 and c.home.chapter == ch.num}
        for cid in ch.concepts:
            c = reg.get(cid)
            line = _line_of(book.root, ch.yaml_rel, cid)
            if c is None:
                diags.fault(ch.yaml_rel, line, 1, "C002", f"`concepts` names {cid}, which is not in concepts/")
            elif cid not in homed:
                diags.fault(ch.yaml_rel, line, 1, "C002", f"`concepts` names {cid}, whose home is "
                            f"{c.home_key or 'not set'}, not this chapter")
        for cid in sorted(homed - set(ch.concepts)):
            diags.fault(ch.yaml_rel, _line_of(book.root, ch.yaml_rel, "concepts"), 1, "C002",
                        f"the chapter is the home of the concept {cid}, but `concepts` does not list it")


def _anatomy(v, diags: Diags):
    """S002: a chapter has its opening (index.md) with a figure and then a list of goals, at least one section,
    notes, a summary and exercises."""
    for ch in v.chapters:
        missing = [name for name, f in (("index.md", ch.index), ("notes.md", ch.notes), ("summary.md", ch.summary),
                                        ("exercises.md", ch.exercises)) if f is None]
        if not ch.sections:
            missing.insert(0, "section file")
        if missing:
            diags.fault(ch.yaml_rel, 1, 1, "S002", f"chapter {ch.num} has no {', no '.join(missing)}",
                        "a chapter has an opening, sections, notes, a summary and exercises")
        if ch.index is None:
            continue
        body = ch.index.body
        fig = re.search(r"^:::+\s*figure\b", body, re.M)
        goals = re.search(r"^(?:[-*+]|\d+\.)\s+\S", body, re.M)
        if not fig:
            diags.fault(ch.index.rel, 1, 1, "S002", "the opening of the chapter has no figure")
        if not goals:
            diags.fault(ch.index.rel, 1, 1, "S002", "the opening of the chapter has no list of goals")
        if fig and goals and goals.start() < fig.start():
            line = ch.index.line0 + body[:goals.start()].count("\n")
            diags.fault(ch.index.rel, line, 1, "S002", "the goals come before the opening figure")


def _pictures(book: Book, code: str, diags: Diags):
    """F003: the picture beside each figure program exists and has the sha256 of the program and its helpers. A
    picture with no record (drawn before mhb wrote records) gives one warning for the volume, not a fault. So does a
    picture whose record has the legacy hash of mhb 0.2.16 (all the helpers of the folder): it is current, but each
    run of `mhb figs` writes it again, so a writer of one volume finds pictures of another volume in the diff."""
    from . import figs

    bare, legacy, no_alt = [], [], []
    for p in figs.programs(book.root, code):
        why = figs.stale(book.root, p)
        rel = os.path.relpath(p.path, book.root).replace(os.sep, "/")
        if "no record" in why:
            bare.append(rel)
        elif why:
            diags.fault(rel, p.line, 1, "F003", why, f"run mhb figs --volume {code}, and commit the picture")
        legacy += [os.path.relpath(x[0], book.root).replace(os.sep, "/") for x in figs.legacy_pictures(p)]
        if p.function:      # a program with no decorator (tikz() or draw()) has no place for an alt
            no_alt += [(p, x) for x in figs.pictures_with_no_alt(p)]
    _alts(book, code, no_alt, diags)
    if legacy:
        n = len(legacy)
        what = "1 picture of figs/{c}/ has" if n == 1 else f"{n} pictures of figs/{{c}}/ have"
        diags.warn(legacy[0], 1, 1, "F003", what.format(c=code) + " the hash of mhb 0.2.16 in the record, and each run "
                   "of mhb figs writes it again", f"run mhb figs --rehash --volume {code}, and commit the pictures")
    if bare:
        n = len(bare)
        what = "1 picture of figs/{c}/ has" if n == 1 else f"{n} pictures of figs/{{c}}/ have"
        diags.warn(bare[0], 1, 1, "F003", what.format(c=code) + " no record of the program",
                   f"run mhb figs --volume {code}, and commit the pictures")


def _alts(book: Book, code: str, no_alt: list, diags: Diags):
    """F008 (a warning): a picture of a figure with a decorator whose record has no alt, the text for readers who
    cannot see it. When the decorator has an alt, a new run of mhb figs writes it; else the decorator needs one
    (math3-agent#86). One warning for each volume and kind, at its first picture."""
    from . import figs

    write = [x for p, x in no_alt if figs.decorator_alt(p) == ""]
    redraw = [x for p, x in no_alt if figs.decorator_alt(p) != ""]
    for found, what, hint in (
            (redraw, "though the decorator of the figure has one", f"run mhb figs --volume {code}, and commit the "
             "pictures"),
            (write, "and the decorator of the figure has none", "give the decorator @figure an alt=\"...\" for "
             "readers who cannot see the picture")):
        if found:
            n = len(found)
            head = "1 picture of figs/{c}/ has" if n == 1 else f"{n} pictures of figs/{{c}}/ have"
            diags.warn(os.path.relpath(found[0], book.root).replace(os.sep, "/"), 1, 1, "F008",
                       head.format(c=code) + f" no alt in the record, {what}", hint)


SVG_MAX = 300_000      # bytes: F006


def _size(n: int) -> str:
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{round(n / 1e3)} KB"


def _heavy(book: Book, code: str, diags: Diags):
    """F006: an SVG picture of a figure, in English or in a language (`<name>.<lang>.svg`), over SVG_MAX bytes. The
    reader serves each picture as it is and the EPUB carries it, so a picture of 1 MB is 1 MB on each phone that opens
    the page. A warning, at the picture."""
    folder = os.path.join(book.root, "figs", code)
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith(".svg"))
    except OSError:
        return
    for name in names:
        n = os.path.getsize(os.path.join(folder, name))
        if n > SVG_MAX:
            diags.warn(f"figs/{code}/{name}", 1, 1, "F006", f"the picture is {_size(n)} ({n} bytes), over "
                       f"{_size(SVG_MAX)}", "draw it with fewer points or paths, or with rounder coordinates, in "
                       "the program; then run mhb figs")


def _colours(book: Book, code: str, diags: Diags):
    """F007: the colours of the figure programs of a volume, and of their helpers, come from the palette (see
    figcolour). A warning at the line of the program."""
    from . import figcolour, figs

    folder = os.path.join(book.root, "figs", code)
    try:
        files = sorted(n for n in os.listdir(folder) if n.endswith(".py"))
    except OSError:
        return
    byfile: dict[str, list[tuple[str, str]]] = {}
    for p in figs.programs(book.root, code):
        byfile.setdefault(os.path.basename(p.path), []).append((p.name, p.function))
    for name in files:
        text = open(os.path.join(folder, name), encoding="utf-8").read()
        for line, col, msg, hint in figcolour.check(text, byfile.get(name, [])):
            diags.warn(f"figs/{code}/{name}", line, col, "F007", msg, hint)


def _blurbs(book: Book, diags: Diags):
    """P002: a blurb of the plan that the site cannot show (catalogue.blurb_faults), found here and not by the check
    of the site at the end of a deploy."""
    from . import catalogue
    for rel, line, msg in catalogue.blurb_faults(book.root):
        diags.fault(rel, line, 0, "P002", f"the blurb of the plan: {msg}",
                    "the site shows Why read it. on the shelf and the volume page; write the math as $...$")


def _released(book: Book, diags: Diags):
    """R003: each label of .mhb/labels-released.txt is still defined."""
    rel = ".mhb/labels-released.txt"
    p = os.path.join(book.root, rel)
    if not os.path.exists(p):
        return
    for i, ln in enumerate(open(p, encoding="utf-8").read().split("\n"), 1):
        key = ln.split("#")[0].strip()
        if key and key not in book.state.labels:
            diags.fault(rel, i, 1, "R003", f"the released label {key} is gone",
                        "a released label stays: put it back, or keep it on the block that took its place")


def _rules_doc(book: Book, diags: Diags):
    """S010 (warning): the tables of the rules in docs/quality.md, between the marks of rules.py, are the list of the
    rules of mhb. A file with no marks is not checked."""
    from . import rules

    p = os.path.join(book.root, rules.DOC)
    if not os.path.exists(p):
        return
    text = open(p, encoding="utf-8").read()
    have = rules.part(text)
    if have is not None and have != rules.markdown():
        diags.warn(rules.DOC, text[:text.find(rules.BEGIN)].count("\n") + 1, 1, "S010",
                   "the tables of the rules differ from the rules of mhb", f"run mhb rules --write {rules.DOC}")


def _uncited(book: Book, cited: set[str], diags: Diags):
    """R005 (warning): each record of refs/ is cited by the text, an exercise or a chapter.yaml."""
    for v in book.volumes:
        for ch in v.chapters:
            cited.update(ch.sources)
    for key, r in sorted(book.refs.refs.items()):
        if key not in cited:
            diags.warn(os.path.relpath(r.path, book.root).replace(os.sep, "/"), 1, 1, "R005",
                       f"the record {key} is cited nowhere")


def _records(book: Book, diags: Diags):
    """R006: each record of refs/ is YAML whose key is the name of its file (a fault), and has a title, a year, the
    authors and a way to find the work, and only the fields of the schema in refs.py (a warning)."""
    for err in book.refs.errors:
        path, _, msg = err.partition(": ")
        diags.fault(os.path.relpath(path, book.root).replace(os.sep, "/"), 1, 1, "R006", msg)
    for _, r in sorted(book.refs.refs.items()):
        for line, msg in book.refs.check(r):
            hint = "the fields are in the docstring of mhb/refs.py; journal and booktitle are other names for venue"
            diags.warn(os.path.relpath(r.path, book.root).replace(os.sep, "/"), line, 1, "R006", msg.split(": ", 1)[1],
                       hint if "the field" in msg else "")


def allowances(book: Book, diags: Diags, files=None) -> tuple[Diags, list[Allowance]]:
    """Drop the diagnostics that a comment on the line before allows. A comment with no reason is a fault, and a
    comment that allows nothing is a warning."""
    texts: dict[str, list[str]] = {}

    def lines(rel: str) -> list[str]:
        if rel not in texts:
            try:
                texts[rel] = open(os.path.join(book.root, rel), encoding="utf-8").read().split("\n")
            except OSError:
                texts[rel] = []
        return texts[rel]

    found: dict[tuple[str, int], Allowance] = {}
    keep = Diags()
    for d in diags:
        ls = lines(d.path) if d.line > 1 else []
        m = ALLOW.match(ls[d.line - 2]) if 1 < d.line <= len(ls) + 1 else None
        codes = tuple(c.strip() for c in m.group(1).split(",")) if m else ()
        if m and d.code in codes and m.group(2):
            a = found.get((d.path, d.line - 1)) or Allowance(d.path, d.line - 1, codes, m.group(2))
            found[(d.path, d.line - 1)] = Allowance(a.path, a.line, a.codes, a.reason, a.used + 1)
            continue
        keep.append(d)
    for _, rel in (_files(book) if files is None else files):
        for i, ln in enumerate(lines(rel), 1):
            if "mhb:allow" not in ln:
                continue
            m = ALLOW.match(ln)
            if not m:
                keep.fault(rel, i, 1, "S004", "an mhb:allow comment needs a code, as <!-- mhb:allow W003 reason -->")
            elif not m.group(2):
                keep.fault(rel, i, 1, "S004", "an mhb:allow comment needs a reason after the code")
            elif (rel, i) not in found:
                keep.warn(rel, i, 1, "S004", f"the mhb:allow comment allows nothing: the next line has no "
                          f"{m.group(1)}")
    return keep, sorted(found.values(), key=lambda a: (a.path, a.line))


def check(book: Book, codes: list[str] | None = None, web_pages: bool = True) -> Diags:
    """The diagnostics of run_checks, from the store of past checks when nothing that the check reads changed since a
    check with the same key (see check_key): the files of the handbook, mhb, pandoc, the page counts of the budgets
    and the pictures that the reader takes. MHB_NO_CHECK_CACHE=1 runs the checks in any case."""
    if os.environ.get("MHB_NO_CHECK_CACHE", "") not in ("", "0"):
        return run_checks(book, codes, web_pages)
    try:
        key = check_key(book, codes, web_pages)
    except OSError:
        return run_checks(book, codes, web_pages)
    f = os.path.join(check_store(), key[:2], f"{key}.json")
    try:
        with open(f, encoding="utf-8") as fh:
            data = json.load(fh)
        out = Diags(Diag(**d) for d in data["diags"])
        out.allowed = [Allowance(a["path"], a["line"], tuple(a["codes"]), a["reason"], a["used"])
                       for a in data["allowed"]]
        _touch_file(f)
        print("mhb check: nothing that the check reads changed since a check that gave these results; "
              "MHB_NO_CHECK_CACHE=1 checks again", file=sys.stderr)
        if _no_pandoc(web_pages) and not pandoc_needed():
            _say_no_pandoc()
        return out
    except (OSError, ValueError, KeyError, TypeError):
        pass
    out = run_checks(book, codes, web_pages)
    try:
        os.makedirs(os.path.dirname(f), exist_ok=True)
        tmp = f"{f}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump({"diags": [d.json() for d in out],
                       "allowed": [{"path": a.path, "line": a.line, "codes": list(a.codes), "reason": a.reason,
                                    "used": a.used} for a in getattr(out, "allowed", [])]}, fh)
        os.replace(tmp, f)
    except OSError:
        pass
    return out


def check_store() -> str:
    """The results of past checks, by key: $MHB_CHECK_DIR, else $XDG_CACHE_HOME/mhb/check (~/.cache/mhb/check)."""
    return os.environ.get("MHB_CHECK_DIR") or os.path.join(
        os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "mhb", "check")


def _handbook_files(root: str) -> list[str]:
    """The files of the handbook that a check reads: those git tracks or would track (not .cache/ nor build/)."""
    import subprocess
    r = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                       capture_output=True)
    if r.returncode == 0:
        return sorted({x for x in r.stdout.decode("utf-8", "surrogateescape").split("\0") if x})
    out = []
    for d, dirs, names in os.walk(root):
        dirs[:] = [x for x in dirs if x not in (".git", ".cache", "build", "node_modules", ".venv")]
        out += [os.path.relpath(os.path.join(d, n), root) for n in names]
    return sorted(out)


def _file_ids(root: str, rels: list[str]) -> dict[str, str]:
    """The git blob id of each file of `rels` that is on the disk. For a file that is as the index of git has it, the id
    comes from the index (git compares the size and the times), so a check in a fresh checkout does not read 30,000
    files, most of them pictures, only for its key: on a busy check host that took most of the time of a check. A
    changed file, a file that git does not track, a link, and a file that git was told not to look at are read."""
    import hashlib
    import subprocess

    def git(*args: str) -> list[str] | None:
        r = subprocess.run(["git", "-C", root, *args], capture_output=True)
        return r.stdout.decode("utf-8", "surrogateescape").split("\0") if r.returncode == 0 else None

    known: dict[str, str] = {}
    entries, changed = git("ls-files", "-z", "-s", "-v"), git("diff-files", "-z", "--name-only")
    if entries is not None and changed is not None:
        dirty = set(changed)
        for e in entries:                       # "H 100644 <id> 0\t<path>"; H: a file that git compares with the disk
            head, _, rel = e.partition("\t")
            part = head.split(" ")
            if len(part) == 4 and part[0] == "H" and part[1].startswith("100") and part[3] == "0" and rel not in dirty:
                known[rel] = part[2]
    out = {}
    for rel in rels:
        p = os.path.join(root, rel)
        if not os.path.isfile(p):
            continue
        if rel not in known:
            data = open(p, "rb").read()
            known[rel] = hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()
        out[rel] = known[rel]
    return out


@functools.cache
def check_builder_hash() -> str:
    """A hash of mhb (each file of the package) and of the version of pandoc: a new mhb checks again."""
    import glob
    import hashlib
    import shutil
    import subprocess
    here = os.path.dirname(os.path.abspath(__file__))
    h = hashlib.sha256()
    for f in sorted(glob.glob(os.path.join(here, "**", "*"), recursive=True)):
        if os.path.isfile(f) and "__pycache__" not in f:
            h.update(os.path.relpath(f, here).encode() + b"\0" + open(f, "rb").read())
    if shutil.which("pandoc"):
        h.update(subprocess.run(["pandoc", "--version"], capture_output=True, text=True).stdout.split("\n")[0]
                 .encode())
    return h.hexdigest()


# the files of mhb that the labels of a figure come from: the runner of the programs, the library that they import,
# and the modules that these import; check.py itself counts by the source of the functions of FIG_LABEL_CODE
FIG_LABEL_FILES = ("figs.py", "figlib/**/*.py", "util.py", "languages.py", "diag.py", "paths.py", "yamlio.py")
FIG_LABEL_CODE = ("figure_labels", "figure_labels_stored", "_fig_label_key", "_line_of_alt", "_line_of_key")
# the pool of figs.run_volumes does not make a label: fig_label_hash reads the line of mhb 0.2.48 in place of the line
# of mhb 0.2.49 (a new process for each volume), so that the stored labels keep their key
FIG_POOL_AS_HASHED = (
    (b"        with ProcessPoolExecutor(workers, mp_context=ctx, max_tasks_per_child=1) as ex:"
     b"    # a new process a volume\n",
     b"        with ProcessPoolExecutor(workers, mp_context=ctx) as ex:\n"),
)


@functools.cache
def fig_label_hash() -> str:
    """A hash of the parts of mhb that figure_labels runs (FIG_LABEL_FILES and the code of FIG_LABEL_CODE), so that a
    new mhb that does not change them keeps the stored labels of the figures. Before mhb 0.2.47 the key was
    check_builder_hash, and each release ran every figure program again in the check of each language."""
    return _fig_code_hash(os.path.dirname(os.path.abspath(__file__)))


def _fig_code_hash(here: str) -> str:
    """fig_label_hash of the files of mhb in the folder `here`, with the versions of the libraries that the programs
    draw with."""
    import hashlib
    import inspect
    from importlib.metadata import PackageNotFoundError, version
    h = hashlib.sha256()
    for pat in FIG_LABEL_FILES:
        for f in sorted(glob.glob(os.path.join(here, pat), recursive=True)):
            if os.path.isfile(f) and "__pycache__" not in f:
                data = open(f, "rb").read()
                if os.path.basename(f) == "figs.py":
                    for new, old in FIG_POOL_AS_HASHED:
                        data = data.replace(new, old)
                h.update(os.path.relpath(f, here).replace(os.sep, "/").encode() + b"\0" + data)
    mod = sys.modules[__name__]
    for name in FIG_LABEL_CODE:
        h.update(name.encode() + b"\0" + inspect.getsource(getattr(mod, name)).encode() + b"\0")
    for lib in ("numpy", "matplotlib"):
        try:
            h.update(f"{lib}={version(lib)}".encode() + b"\0")
        except PackageNotFoundError:
            h.update(f"{lib}=none".encode() + b"\0")
    return h.hexdigest()


def texcheck_needed() -> bool:
    """MHB_KATEX=need (mhb release and mhb publish set it): P003 must run with KaTeX, and with no node or npm it is a
    fault, not the rule of thumb."""
    return os.environ.get("MHB_KATEX", "") == "need"


def pandoc_needed() -> bool:
    """MHB_PANDOC=need (mhb release and scripts/volcheck.sh set it): the dry run of the reader (P001) must run, and
    with no pandoc on PATH it is a fault, not one line on stderr."""
    return os.environ.get("MHB_PANDOC", "") == "need"


NO_PANDOC = ("mhb check: P001 skipped: no pandoc on PATH, so no dry run of the web reader; the CI of the handbook "
             "installs pandoc and runs it. MHB_PANDOC=need makes this a fault, --no-web says that it is meant")
_said_pandoc = False        # the line NO_PANDOC goes out once in a check


def _no_pandoc(web_pages: bool) -> bool:
    """The dry run of the reader is asked for (no `--no-web`, no MHB_NO_WEB=1) and cannot run: no pandoc on PATH."""
    import shutil
    return web_pages and os.environ.get("MHB_NO_WEB", "") in ("", "0") and shutil.which("pandoc") is None


def _say_no_pandoc() -> None:
    global _said_pandoc
    if not _said_pandoc:
        _said_pandoc = True
        print(NO_PANDOC, file=sys.stderr)


def check_key(book: Book, codes: list[str] | None, web_pages: bool) -> str:
    """What a check reads: mhb and pandoc, the arguments, the files of the handbook, the page counts of the budgets
    (budget.py, in the clone and in the shared store), and the names of the drawn pictures in .cache/figs/ (the dry
    run of the reader, P001, takes them)."""
    import glob
    import hashlib
    import shutil
    h = hashlib.sha256()
    web = web_pages and os.environ.get("MHB_NO_WEB", "") in ("", "0") and shutil.which("pandoc") is not None
    for part in (check_builder_hash(), book.lang.tag if book.lang else "", ",".join(codes or ["*"]), str(web)):
        h.update(part.encode() + b"\0")
    # P003, in the dry run or on the sources: the KaTeX of the site, and whether it runs or the rule of thumb
    from .paths import asset
    for f in ("texrender.mjs", "texcheck.mjs", "package-lock.json"):
        h.update(open(asset("site", f), "rb").read() + b"\0")
    h.update(f"node={shutil.which('node') is not None} need={texcheck_needed()}".encode() + b"\0")
    # MHB_PANDOC=need with no pandoc: the fault P001 (with pandoc, or with no dry run asked, the results are the same)
    h.update(f"no-pandoc-fault={pandoc_needed() and _no_pandoc(web_pages)}".encode() + b"\0")
    for rel, blob in _file_ids(book.root, _handbook_files(book.root)).items():
        h.update(rel.encode("utf-8", "surrogateescape") + b"\0" + blob.encode() + b"\0")
    pages = glob.glob(os.path.join(book.root, ".cache", "pages", "*.json"))
    pages += glob.glob(os.path.join(budget.store_dir(), "*.json"))
    for p in sorted(pages):
        h.update(p.encode() + b"\0" + open(p, "rb").read())
    for p in sorted(glob.glob(os.path.join(book.root, ".cache", "figs", "*", "*"))):
        h.update(os.path.relpath(p, book.root).encode() + b"\0")
    return h.hexdigest()


def _touch_file(p: str) -> None:
    try:
        os.utime(p)
    except OSError:
        pass


def run_checks(book: Book, codes: list[str] | None = None, web_pages: bool = True) -> Diags:
    """All diagnostics of the volumes `codes` (all volumes when None). The loader and the first pass always read the
    whole series, because references cross volumes. The allowances are in the attribute `allowed` of the result.
    A translated book gives the checks of its language instead. With `web_pages` (the default), a dry run of the
    web reader on the volumes (P001)."""
    if book.lang is not None:
        return check_lang(book, codes, web_pages)
    _style(book, book.diags)
    _registry_dashes(book, book.diags)
    book.collect()
    cited: set[str] = set()
    all_codes = [v.code for v in book.volumes]

    def one(code: str) -> tuple[list[Diag], set[str], str]:
        """The converter and the checks of one volume (in a process of pool.py)."""
        v = book.volume(code)
        mark = len(book.diags)
        md, _, conv = book.markdown(v)
        _concepts(book, v, conv, book.diags)
        _anatomy(v, book.diags)
        budget.check(book.root, v, all_codes, book.diags)
        _pictures(book, v.code, book.diags)
        _heavy(book, v.code, book.diags)
        _colours(book, v.code, book.diags)
        lean.check_volume(book, v, conv, book.diags)
        found = book.diags[mark:]
        del book.diags[mark:]
        return found, conv.cited_all, _md_hash(md)

    todo = [v.code for v in book.volumes if codes is None or v.code in codes]
    for code, (found, seen, md) in zip(todo, pool.run(one, todo), strict=True):
        book.diags.extend(found)
        cited |= seen
        _md_hashes(book)[code] = md
    # the tables of symbols of every volume, also with `codes`: a new form in notation/registry.yaml can take the
    # symbols of a table in another volume (C007, C008), and the check of all the tables takes less than a second
    for v in book.volumes:
        homes: dict[str, list[str]] = {}
        for c in book.concepts.concepts.values():
            if c.home and c.home.volume == v.code:
                homes.setdefault(str(c.home.chapter), []).append(c.id)
        notation.check_tables(v, notation.collect(v), book.notation, homes, book.diags)
    lean.check_ties(book, codes, book.diags)
    lean.check_pin(book, book.diags)
    if web_pages:
        web(book, codes, book.diags)
    if not web_runs(web_pages):
        maths(book, codes, book.diags)
    _released(book, book.diags)
    languages.check_strings(book.root, book.diags)
    _blurbs(book, book.diags)
    if codes is None:
        _uncited(book, cited, book.diags)
        _records(book, book.diags)
        _rules_doc(book, book.diags)
    kept, allowed = allowances(book, Diags(dict.fromkeys(book.diags)))
    out = Diags(sorted(kept, key=lambda d: (d.path, d.line, d.col, d.code, d.msg)))
    out.allowed = allowed
    return out


FIGURE = re.compile(r"^(\w+): the figure (\S+) is not drawn")
KEPT = re.compile(r"^\w+: the heading .* of (\S+) prints its attributes$")
EMPTY_CAPTION = re.compile(r"^\w+: the figure \S+ of (\S+) has an empty caption$")
EMPTY_ITEM = re.compile(r"^\w+: \d+ list items? of (\S+) prints? empty$")
RAW_CONCEPT = re.compile(r"^\w+: \d+ concept references? of (\S+) prints? as written, with \[\[ \]\]$")


def web(book: Book, codes: list[str] | None, diags: Diags, english: bool = True) -> None:
    """P001: a dry run of the web reader (reader.py, the step `mhb site pages` of a deploy) on the volumes `codes`
    with written chapters, into a temporary folder that it removes. A fault of the reader, as a figure with no
    picture that the reader can use, or an error, is a fault of the check, so that a pull request shows it and not
    the next deploy. The check of English also runs the reader of each language of the site (active or released)
    on its translated volumes, because the deploy writes those pages too; `mhb check --lang` runs only its own.
    A dry run that passed leaves its key in web_store(), so the next check runs the reader only on the volumes whose
    Markdown, pictures or strings changed, or on all after a change of mhb that shapes the pages (see
    web_builder_hash). With no pandoc on PATH there is no reader and no dry run; MHB_NO_WEB=1 (or `mhb check
    --no-web`) skips it too."""
    import shutil

    from . import texcheck, website

    if os.environ.get("MHB_NO_WEB", "") not in ("", "0"):
        return
    if shutil.which("pandoc") is None:
        _web_no_pandoc(book, codes, diags)
        return
    books = [book]
    if english:
        books += [Book(book.root, x.tag) for x in website.site_languages(book.root)]
    todo = []
    for i, b in enumerate(books):
        b.collect()
        for v in b.volumes:
            if not v.chapters or (codes is not None and v.code not in codes):
                continue
            if b.lang is not None and v.translation.get("total", 0) <= v.translation.get("missing", 0):
                continue
            todo.append((i, v.code))
    if pool.jobs() > 1 and len(todo) > 1:
        texcheck.katex_dir()        # npm ci, when it is needed, once and before the processes of the pool
    for found in pool.run(lambda t: _web_volume(book, books[t[0]], books[t[0]].volume(t[1])), todo):
        diags.extend(found)


def _web_no_pandoc(book: Book, codes: list[str] | None, diags: Diags) -> None:
    """No pandoc on PATH, so no dry run of the reader: one line on stderr, or with MHB_PANDOC=need a fault P001 at the
    first checked volume (its translated folder for `mhb check --lang`), so that the check does not pass."""
    if not pandoc_needed():
        _say_no_pandoc()
        return
    v = next((v for v in book.volumes if codes is None or v.code in codes), None)
    path = "content" if v is None else v.yaml_rel
    if book.lang is not None:
        path = f"i18n/{book.lang.folder}/" + path.removeprefix("content/")
    diags.fault(path, 0, 0, "P001", "the web reader did not run: no pandoc on PATH (MHB_PANDOC=need)",
                "install pandoc, as the CI of the handbook does (PANDOC_VERSION in its workflow), or check with "
                "--no-web when no dry run is meant")


def _web_volume(book: Book, b: Book, v) -> list[Diag]:
    """The dry run of the reader of the book `b` (`book` or a book of a language) on the volume `v`, for web: the
    faults P001 and P003, and nothing when a dry run with the same key passed before."""
    import shutil
    import tempfile

    from . import reader, texcheck

    diags = Diags()
    who = f"{b.lang.tag}: " if b.lang is not None else ""
    prefix = f"{b.lang.url}read/" if b.lang is not None else "/read/"
    mark = len(b.diags)
    key = _web_key(b, v, prefix)
    done = os.path.join(web_store(), key)
    faults = []
    math = []
    if not os.path.exists(done):
        out = tempfile.mkdtemp(prefix="mhb-web-")
        try:
            _, faults = reader.run(b, os.path.join(out, "read"), volumes=v.code, prefix=prefix, downloads="yes")
            if not any(not f.startswith("warning:") for f in faults):
                math = texcheck.check(os.path.join(out, "read"), b.root, check_store())
        except Exception as e:      # noqa: BLE001 - any error stops `mhb site pages`, so it is a fault here
            faults = [f"{v.code}: the reader stops: {type(e).__name__}: {str(e).strip()[:500]}"]
        finally:
            shutil.rmtree(out, ignore_errors=True)
        if not any(not f.startswith("warning:") for f in faults) and not math:
            _touch(done)
    else:
        _touch(done)        # in use: the prune of mhb publish keeps it
    if b is book:
        del b.diags[mark:]      # the converter ran again: its diagnostics are in the list already
    for f in faults:
        if f.startswith("warning:"):
            continue
        path = (v.yaml_rel if b.lang is None else
                f"i18n/{b.lang.folder}/" + v.yaml_rel.removeprefix("content/"))     # the files of check_lang
        hint = f"run mhb site pages --volume {v.code} to see the fault"
        m = FIGURE.match(f)
        if m:
            prog = f"figs/{v.code}/{m.group(2)}.py"
            if b.lang is None and os.path.exists(os.path.join(book.root, prog)):
                path = prog
            hint = (f"commit the picture figs/{v.code}/{m.group(2)}.svg (or .png) beside the program, "
                    f"drawn with mhb figs --volume {v.code}")
        k = KEPT.match(f)
        if k:
            path = k.group(1) or path
            hint = "escape a * or _ of the title that opens no emphasis, as C\\*-algebras"
        e = EMPTY_CAPTION.match(f)
        if e:
            path = e.group(1) or path
            hint = "write the caption of the figure: the text between its line ::: figure and its :::"
        e = EMPTY_ITEM.match(f)
        if e:
            path = e.group(1) or path
            hint = ("an item whose text starts with a citation and a colon (S018) or an empty item: start the item "
                    "with its words")
        e = RAW_CONCEPT.match(f)
        if e:
            path = e.group(1) or path
            hint = ("the converter did not read a concept reference (C003): an id has lower-case letters, digits "
                    "and hyphens only, as [[nilpotent-group]], and the text after | has no brackets and no line break")
        diags.fault(path, 0, 0, "P001", f"{who}the web reader cannot make the pages: {f}", hint)
    for path, line, msg, hint, fault in dict.fromkeys(math):
        path = path or v.yaml_rel
        (diags.fault if fault else diags.warn)(path, line, 0, "P003", who + msg, hint)
    return list(diags)


def web_runs(web_pages: bool) -> bool:
    """The dry run of the reader runs: not `--no-web` nor MHB_NO_WEB=1, and pandoc is on PATH."""
    import shutil
    return web_pages and os.environ.get("MHB_NO_WEB", "") in ("", "0") and shutil.which("pandoc") is not None


def maths(book: Book, codes: list[str] | None, diags: Diags) -> None:
    """P003 with no dry run of the reader (`mhb check --no-web`, MHB_NO_WEB=1, or no pandoc): each formula of the
    source files of the volumes `codes`, with the macros of the registry written out as the build writes them, goes
    to KaTeX as the site renders it, so a pull request sees a formula that would stop the release. A formula that
    rendered is kept by its hash in check_store(), so a check renders only new formulas. A translated book takes its
    translated files, as text of a page in its language; the English files of a missing translation are the
    business of the English check. With no node, the check prints one line "P003 skipped: no node" and only the
    rule of thumb gives warnings, as in the dry run."""
    from . import texcheck

    plain = book.lang is not None
    items, where = [], ""
    for v in book.volumes:
        if codes is not None and v.code not in codes:
            continue
        where = where or v.yaml_rel
        items += texcheck.from_files([f for f in v.files if not f.fallback], book.notation, plain)
    for path, line, msg, hint, fault in dict.fromkeys(texcheck.check_items(items, book.root, check_store())):
        (diags.fault if fault else diags.warn)(path or where, line, 0, "P003", msg, hint)


def web_store() -> str:
    """The folder of the dry runs of the reader that passed, which all the clones on the computer share:
    $MHB_WEB_DIR, else $XDG_CACHE_HOME/mhb/web, else ~/.cache/mhb/web."""
    if os.environ.get("MHB_WEB_DIR"):
        return os.environ["MHB_WEB_DIR"]
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "mhb", "web")


def _web_key(b: Book, v, prefix: str) -> str:
    """What the pages of a volume come from: mhb, the Markdown of the volume (with the numbers and the references),
    its pictures, and the strings of the language. A dry run with the same key passed before, so it runs only for
    the volumes that changed."""
    import glob
    import hashlib
    import shutil

    from .__main__ import web_builder_hash
    from .paths import asset
    h = hashlib.sha256()
    md = _md_hashes(b).get(v.code) or _md_hash(b.markdown(v)[0])     # the check converted the volume before
    for part in (web_builder_hash(), prefix, v.code, md):
        h.update(part.encode() + b"\0")
    files = glob.glob(os.path.join(b.root, "figs", v.code, "*")) + glob.glob(os.path.join(b.figdir(v), "*"))
    files += [os.path.join(b.root, "i18n", "languages.yaml")]
    for f in ("texrender.mjs", "texcheck.mjs", "package-lock.json"):     # the KaTeX of P003
        h.update(f.encode() + b"\0" + open(asset("site", f), "rb").read())
    h.update(f"node={shutil.which('node') is not None} need={texcheck_needed()}".encode())   # rule of thumb or KaTeX
    if b.lang is not None:
        files += [os.path.join(b.root, "i18n", b.lang.folder, "strings.yaml")]
    for f in sorted(files):
        if os.path.isfile(f):
            h.update(os.path.relpath(f, b.root).encode() + b"\0" + open(f, "rb").read())
    return h.hexdigest()[:32]


def _md_hash(md: str) -> str:
    import hashlib
    return hashlib.sha256(md.encode()).hexdigest()


def _md_hashes(b: Book) -> dict[str, str]:
    """The hash of the Markdown of each volume that the check of `b` converted, so that _web_key does not convert the
    volume a second time."""
    return b.__dict__.setdefault("_md_hashes", {})


def _touch(p: str) -> None:
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").close()
    except OSError:
        pass


def counts(diags: Diags) -> tuple[int, int]:
    return sum(d.level == FAULT for d in diags), sum(d.level == WARNING for d in diags)


def figure_labels(book: Book, v, diags: Diags) -> int:
    """I006 (a warning): the labels of the figures of a translated volume that its sidecars do not translate, the
    entries of a sidecar that are no label of its figures (mhb/figlib/i18n.py), and a picture of the language beside
    the program (figs/<code>/<name>.<folder>.svg) that is missing or drawn from another version of its program (by
    the hash in its record, not the file times). A sidecar with only the map `alt:` draws no picture of the language,
    so none is missing, and a figure whose program does not run here (or whose sidecar does not read), as its labels
    were not looked at. I007 (a fault): a name in the map `alt:` of a sidecar that is no figure of its program, or
    whose alt is no text. Gives the count of the figures that did not run."""
    from . import figs
    from .figlib import i18n

    lang = book.lang
    names: dict[str, set[str]] = {}
    for p in figs.programs(book.root, v.code):
        names.setdefault(i18n.sidecar(book.root, lang.folder, p.path), set()).add(p.name)
    for side, have in sorted(names.items()):
        rel = os.path.relpath(side, book.root).replace(os.sep, "/")
        try:
            whole = i18n.data(side).get("alt")
        except Exception:       # noqa: BLE001 - a sidecar that does not read: no labels of it count
            continue
        if not isinstance(whole, dict):
            continue
        for name, alt in whole.items():
            prog = os.path.relpath(side, os.path.join(book.root, "i18n", lang.folder))[:-5] + ".py"
            if name not in have:
                diags.fault(rel, _line_of_alt(book.root, rel, name), 1, "I007",
                            f"“{name}” in alt: is no figure of {prog}",
                            f"a name of alt: is the name of a figure of {prog}, as in its @figure")
            elif not isinstance(alt, str):
                diags.fault(rel, _line_of_alt(book.root, rel, name), 1, "I007",
                            f"the alt of “{name}” in alt: is no text", "write the alt text on one line, in quotes")
    failed: list = []
    for p, rel, missing, extra in figs.label_report(book.root, lang.tag, v.code, failed):
        if missing:
            shown = ", ".join(f"“{x}”" for x in missing[:8]) + (", ..." if len(missing) > 8 else "")
            n = len(missing)
            diags.warn(rel, 0, 0, "I006", f"figure {p.name}: {n} label{'s' if n != 1 else ''} with no {lang.tag} "
                       f"entry: {shown}", f"map each English label to its translation in {rel}")
        if os.path.exists(os.path.join(book.root, rel)) and figs.lang_draws(os.path.join(book.root, rel)):
            why = figs.stale(book.root, p, f".{lang.folder}")
            if why:
                diags.warn(rel, 0, 0, "I006", f"figure {p.name}: {why}",
                           f"run mhb figs --volume {p.code} --lang {lang.tag}, and commit the picture")
        for w in extra:
            diags.warn(rel, _line_of_key(book.root, rel, w), 1, "I006",
                       f"“{w}” is no label of the figures of {os.path.relpath(p.path, book.root)}",
                       "the program changed its labels, or the entry has a typo")
    for p, rel, why in failed:
        diags.warn(rel, 0, 0, "I006", f"figure {p.name}: {why}, so its labels were not looked at",
                   f"run mhb figs --volume {p.code} to see the error, and correct the program or the sidecar")
    return len(failed)


_OTHER_FIGS = re.compile(r"""["']\.\.["']\s*,\s*["']([A-Z]\d+)["']""")


def figure_labels_stored(book: Book, v, diags: Diags) -> None:
    """figure_labels, from check_store()/figlabels/ when nothing that it reads changed (see _fig_label_key).
    figure_labels runs every program of the volume: on server1 that was 3 of the 4 minutes of a vi check after an
    edit of one section."""
    key = _fig_label_key(book, v)
    f = os.path.join(check_store(), "figlabels", key[:2], f"{key}.json")
    try:
        with open(f, encoding="utf-8") as fh:
            found = [Diag(**d) for d in json.load(fh)]
        _touch_file(f)
    except (OSError, ValueError, KeyError, TypeError):
        mine = Diags()
        failed = figure_labels(book, v, mine)
        found = list(mine)
        # a program that fails here can run in the next check (a module that was missing, a full disk): keep no result
        with contextlib.suppress(OSError):
            if not failed:
                os.makedirs(os.path.dirname(f), exist_ok=True)
                tmp = f"{f}.{os.getpid()}.tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump([d.json() for d in found], fh)
                os.replace(tmp, f)
    diags.extend(found)


def _fig_label_key(book: Book, v) -> str:
    """What figure_labels reads for the volume `v`: the parts of mhb that run the programs (fig_label_hash), the
    language, and the files of figs/<code>/ (the programs, their helpers and their data; of a picture beside them only
    its name and the hash in its record, see _picture_part) and of the sidecars, i18n/<folder>/figs/<code>/, and the
    Python files of the folder of another volume that a file of the volume names as `os.path.join(..., "..", "D1")`
    (d3kit.py of D3 imports from D1)."""
    import hashlib

    lang = book.lang
    h = hashlib.sha256()
    for part in (fig_label_hash(), lang.tag, lang.folder, v.code):
        h.update(part.encode() + b"\0")
    other: set[str] = set()         # the folders of other volumes that a helper imports from, as D3 from D1
    for d in (os.path.join(book.root, "figs", v.code), os.path.join(book.root, "i18n", lang.folder, "figs", v.code)):
        for top, dirs, names in os.walk(d):
            dirs[:] = sorted(x for x in dirs if x != "__pycache__")
            for n in sorted(names):
                f = os.path.join(top, n)
                if n.endswith(".pdf"):     # an output of a draw that figure_labels does not read
                    continue
                if n.endswith((".svg", ".png")):
                    h.update(os.path.relpath(f, book.root).encode() + b"\0" + _picture_part(f) + b"\0")
                    continue
                with contextlib.suppress(OSError):
                    data = open(f, "rb").read()
                    h.update(os.path.relpath(f, book.root).encode() + b"\0" + data + b"\0")
                    if n.endswith(".py"):
                        other.update(_OTHER_FIGS.findall(data.decode("utf-8", "replace")))
    for c in sorted(other - {v.code}):
        for f in sorted(glob.glob(os.path.join(book.root, "figs", c, "*.py"))):
            with contextlib.suppress(OSError):
                h.update(os.path.relpath(f, book.root).encode() + b"\0" + open(f, "rb").read() + b"\0")
    return h.hexdigest()


def _picture_part(path: str) -> bytes:
    """What figure_labels reads of a picture beside a program: only the hash of the program in its record (figs.stale
    of I006 compares it). A draw writes other metadata into the picture each time, so the bytes of a picture are no
    part of _fig_label_key: with them the key changed after each draw and the programs ran again."""
    from . import figs

    rec = figs.read_record(path)
    if not isinstance(rec, dict):
        return b"no record"
    return b"sha256=" + str(rec.get("sha256")).encode()


def _line_of_alt(root: str, rel: str, name: str) -> int:
    """The line of a name in the map `alt:` of a sidecar (indented, with or without quotes), or 0."""
    try:
        for i, ln in enumerate(open(os.path.join(root, rel), encoding="utf-8"), 1):
            if re.match(r"\s+[\"']?" + re.escape(name) + r"[\"']?\s*:", ln):
                return i
    except OSError:
        pass
    return 0


def _line_of_key(root: str, rel: str, key: str) -> int:
    try:
        for i, ln in enumerate(open(os.path.join(root, rel), encoding="utf-8"), 1):
            if ln.lstrip("\"'").startswith(key):
                return i
    except OSError:
        pass
    return 0


def check_lang(book: Book, codes: list[str] | None = None, web_pages: bool = True) -> Diags:
    """The checks of a translation (`mhb check --lang vi`): the checks of translation.py on the translated files, the
    faults that the converter finds in them (as R002 for a reference to no label), the terms (I002), and the strings
    of the languages (I003). The diagnostics of the English files are the business of `mhb check`."""
    from . import translation

    lang = book.lang
    translation.check(book, lang, codes, book.diags)
    book.collect()

    def one(code: str) -> tuple[list[Diag], str]:
        """The converter, the terms and the labels of the figures of one volume (in a process of pool.py)."""
        v = book.volume(code)
        mark = len(book.diags)
        md, _, conv = book.markdown(v)
        translation.terms(book, v, conv, book.diags)
        if v.translation.get("total", 0) > v.translation.get("missing", 0):
            figure_labels_stored(book, v, book.diags)
        found = book.diags[mark:]
        del book.diags[mark:]
        return found, _md_hash(md)

    todo = [v.code for v in book.volumes if codes is None or v.code in codes]
    for code, (found, md) in zip(todo, pool.run(one, todo), strict=True):
        book.diags.extend(found)
        _md_hashes(book)[code] = md
    languages.check_strings(book.root, book.diags)
    if web_pages:
        web(book, codes, book.diags, english=False)
    if not web_runs(web_pages):
        maths(book, codes, book.diags)
    mine = (f"i18n/{lang.folder}/", "mhb/i18n/")
    found = Diags(d for d in dict.fromkeys(book.diags) if d.path.startswith(mine))
    kept, allowed = allowances(book, found, list(translation.files(book.root, lang)))
    out = Diags(sorted(kept, key=lambda d: (d.path, d.line, d.col, d.code, d.msg)))
    out.allowed = allowed
    return out
