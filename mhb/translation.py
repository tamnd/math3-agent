"""A volume in another language, and the checks of a translation (`mhb check --lang vi`).

A translated volume is the English volume with its prose taken from i18n/<folder>/: the structure, the labels, the
numbers, the figures, the references, the concept graph and the Lean ties stay those of English. `overlay` swaps each
file of the English book for its translation (content/<path> becomes i18n/<folder>/<path>), and takes the titles of
the volume and of the chapters from the translated volume.yaml and chapter.yaml. A file with no translation stays
English and is marked `fallback`: a draft build prints it with the note "not translated yet" of the strings.

The checks of a translated file, beside the text rules of style.py (W001 dashes, S005) and
of lists.py (S016, S017, S018) and proofs.py (S019, a warning):

- I001 (fault): the translation has the structure of its English file. A Markdown file has the same blocks, of the
  same kinds, with the same labels and attributes, the same headings, the same display math and the same code, in
  the same order; and between two of these, the same cross references, citations, concept references and figure
  references, in any order (the order of words changes from one language to another). The name of a block, its
  `title`, the reason of `lean="none: ..."`, and the words in `\\text{...}` of mathematics are translated, so they
  are not compared. The front matter names the English file in `source` and keeps the English fields; a YAML file
  keeps every key and value but `title`. When the translation is behind its English file (its `source_hash` is not
  the hash of the English file now), a difference of the structure, of the references or of a kept field is a
  warning: an English fix must not break the check, and the books of a release print that file as the website shows
  it (languages.chapter_whole). A wrong `source`, a missing field of the front matter, a field that English does not
  have and a file that translates no English file stay faults.
- I002 (warning): the terms. The bold term at the home of a concept is the term of the language in the concept
  registry (concepts/<shelf>.yaml, `term: vi:`), and a reference [[id]] to a concept with no term in the language
  gives its text, as [[id|text]], so that no English word is left in the text.
- I004 (fault): a word of the banned list of the language, i18n/<folder>/banned.yaml (a list of words, or a map of
  a word to the word to use).
- I005 (fault): the text is in Unicode NFC, the form with precomposed letters.
- I006 (warning, in check.py): a label of a figure of a translated volume that the sidecar of its program,
  i18n/<folder>/figs/<code>/<program>.yaml, does not translate, or an entry of a sidecar that is no label of its
  figures (mhb/figlib/i18n.py). The sidecars get I004 and I005 too.
- I007 (fault, in check.py): a name in the map `alt:` of a sidecar that is no figure of its program, or whose alt is
  no text.
"""

from __future__ import annotations

import os
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

import yaml

from . import content, languages, yamlio
from .concepts import norm
from .diag import Diags
from .index import _BOLD, mask
from .refs import CITE

META = ("source", "source_hash", "translator", "reviewed_by")
_SPEC_TEXT = ("title",)          # the attributes of a block that are reader text
_YAML_TEXT = ("title", "description")    # the keys of a volume.yaml that are reader text; a translation may have a
#                                          description when English has none
_TEXT = re.compile(r"\\(?:text|textrm|textit|textbf|textsf|texttt|mbox|intertext)\s*\{(?:[^{}]|\{[^{}]*\})*\}")


# ------------------------------------------------------------------ the translated book
def overlay(book: content.Book, lang: languages.Language, diags: Diags) -> None:
    """Swap the files of each volume for their translations, in place."""
    root = book.root
    loader = content.Loader(root)
    loader.diags = diags

    def swap(f: content.File) -> content.File:
        p = os.path.join(root, languages.translated(lang, f.rel))
        if not os.path.exists(p):
            f.fallback = True
            return f
        g = loader.file(p)
        g.source = f.rel
        return g

    def title(rel: str, english: str, key: str = "title") -> str:
        p = os.path.join(root, languages.translated(lang, rel))
        if not os.path.exists(p):
            return english
        t = loader.yaml(p).get(key)
        return " ".join(t.split()) if isinstance(t, str) and t.strip() else english

    for v in book.volumes:
        v.translation = languages.counts([languages.state(root, lang, rel) for rel in languages.sources(v)])
        v.lang = lang.tag
        v.title = title(v.yaml_rel, v.title)
        v.description = title(v.yaml_rel, "", "description")    # no English text on a page of the language
        v.front = [swap(f) for f in v.front]
        v.back = [swap(f) for f in v.back]
        for ch in v.chapters:
            ch.english = not os.path.exists(os.path.join(root, languages.translated(lang, ch.yaml_rel)))
            ch.whole = languages.chapter_whole(root, lang, ch)
            ch.title = title(ch.yaml_rel, ch.title)
            ch.sections = [swap(f) for f in ch.sections]
            for part in ("index", "notes", "summary", "exercises", "solutions"):
                f = getattr(ch, part)
                if f is not None:
                    setattr(ch, part, swap(f))


# ------------------------------------------------------------------ the structure of a file (I001)
_OPEN = re.compile(r"^(:{3,})\s*(\S.*?)\s*$")
_CLOSE = re.compile(r"^:{3,}\s*$")
_FENCE = re.compile(r"^\s*(`{3,}|~{3,})\s*([^\s{`]*)")
_HEAD = re.compile(r"^(#{1,6})\s+.*?(\{[^{}]*\})?\s*$")
_XREF = re.compile(r"(?<![\w@\\/`])@([a-z]+:[a-z0-9]+(?:-[a-z0-9]+)*)(\[[^\]\n]*\])?")
_CONCEPT = re.compile(r"\[\[([a-z0-9]+(?:-[a-z0-9]+)*)(>)?(?:\|[^\[\]|\n]+)?\]\]")
_CODE = re.compile(r"`[^`\n]*`")


@dataclass
class Item:
    """A structural item of a file: a block, a heading, display math or code, with the line where it starts."""
    what: str
    line: int


def _block(spec: str) -> str:
    """A block opening without its translated parts: the name in parentheses, the title and the lean reason."""
    from .md import _SPEC, attrs

    m = _SPEC.match(spec)
    if not m:
        return spec
    kind, label, _, braces, plain = m.groups()
    a = attrs(braces or plain or "")
    if braces and not a:              # {.class #id} forms: keep them as they are
        a = {"": braces.strip()}
    for k in _SPEC_TEXT:
        a.pop(k, None)
    if "lean" in a and a["lean"].startswith("none"):
        a["lean"] = "none"
    shown = " ".join(f"{k}={v}" if k else v for k, v in sorted(a.items()))
    return " ".join(x for x in (kind, label or "", f"{{{shown}}}" if shown else "") if x)


def _math(tex: str) -> str:
    """Display math as it is compared: the words of \\text{...} out, and no spaces."""
    return re.sub(r"\s+", "", _TEXT.sub(r"\\text{}", tex))


def _refs(ln: str) -> list[str]:
    """The cross references, citations and concept references of a line of prose, outside inline code."""
    ln = _CODE.sub(" ", ln)
    out = [f"@{m[1]}{m[2] or ''}" for m in _XREF.finditer(ln)]
    for m in CITE.finditer(ln):
        out += [f"cite {m[1]}"] + [f"cite {k}" for k in re.findall(r"@([A-Za-z][A-Za-z0-9_+-]*)", m[2] or "")]
    out += [f"[[{m[1]}{m[2] or ''}]]" for m in _CONCEPT.finditer(ln)]
    return out


def skeleton(body: str, line0: int = 1) -> tuple[list[Item], list[tuple[int, Counter]]]:
    """The structural items of a body in order, and for each stretch of prose before an item (and after the last)
    the references it makes, with the line where the stretch starts."""
    items: list[Item] = []
    stretches: list[tuple[int, Counter]] = []
    refs: Counter = Counter()
    start = line0
    lines = body.split("\n")
    i = 0

    def cut(at: int):
        nonlocal refs, start
        stretches.append((start, refs))
        refs, start = Counter(), at + 1

    while i < len(lines):
        ln = lines[i]
        at = line0 + i
        f = _FENCE.match(ln)
        if f:
            fence, info = f.group(1), f.group(2)
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith(fence):
                j += 1
            code = "\n".join(x.rstrip() for x in lines[i + 1:j])
            cut(at)
            items.append(Item(f"code {info or '(no language)'}" + ("" if info in ("text", "txt") else f":\n{code}"),
                              at))
            start = line0 + j + 1
            i = j + 1
            continue
        if ln.lstrip().startswith("$$"):
            j, tex = i, ln.strip()[2:]
            end = re.search(r"\$\$\s*(\{#[^}]*\})?\s*$", tex)
            while not end and j + 1 < len(lines):
                j += 1
                tex += "\n" + lines[j]
                end = re.search(r"\$\$\s*(\{#[^}]*\})?\s*$", tex)
            label = end.group(1) or "" if end else ""
            tex = tex[:end.start()] if end else tex
            cut(at)
            items.append(Item(f"display math {label}".rstrip() + f": $${_math(tex)}$$", at))
            start = line0 + j + 1
            i = j + 1
            continue
        if _CLOSE.match(ln):
            cut(at)
            items.append(Item("the end of a block", at))
        elif m := _OPEN.match(ln):
            cut(at)
            items.append(Item(f"::: {_block(m.group(2))}", at))
            refs.update(_refs(m.group(2)))
        elif m := _HEAD.match(ln):
            cut(at)
            items.append(Item(f"{m.group(1)} heading {m.group(2) or ''}".rstrip(), at))
            refs.update(_refs(ln))
        else:
            refs.update(_refs(ln))
        i += 1
    stretches.append((start, refs))
    return items, stretches


def _show(c: Counter) -> str:
    return ", ".join(f"{k} ({n} times)" if n > 1 else k for k, n in sorted(c.items())) or "nothing"


def compare(en: content.File, tr: content.File, diags: Diags) -> None:
    """I001 for a translated Markdown file: the front matter, then the structure, then the references."""
    report = _report(en.text, tr.fm, diags)
    _front(en, tr, diags, report)
    since = _since(en, tr)
    a_items, a_refs = skeleton(en.body, en.line0)
    b_items, b_refs = skeleton(tr.body, tr.line0)
    for a, b in zip(a_items, b_items, strict=False):     # a different count is the next check
        if a.what != b.what:
            report(tr.rel, b.line, 1, "I001", f"the translation has {_first(b.what)} where English has "
                        f"{_first(a.what)} ({en.rel}:{a.line})",
                        "keep the blocks, labels, attributes, headings, display math and code of English, in order"
                        + since)
            return
    if len(a_items) != len(b_items):
        if len(a_items) > len(b_items):
            a = a_items[len(b_items)]
            report(tr.rel, b_items[-1].line if b_items else tr.line0, 1, "I001",
                        f"the translation stops before {_first(a.what)} ({en.rel}:{a.line})", since.lstrip("; "))
        else:
            b = b_items[len(a_items)]
            report(tr.rel, b.line, 1, "I001", f"the translation has {_first(b.what)}, which English does not "
                        "have", since.lstrip("; "))
        return
    for (_, a), (line, b) in zip(a_refs, b_refs, strict=False):  # the same items give the same stretches
        if a != b:
            lost, extra = a - b, b - a
            what = "; ".join(x for x in (f"it lacks {_show(lost)}" if lost else "",
                                         f"it adds {_show(extra)}" if extra else "") if x)
            report(tr.rel, line, 1, "I001", f"the references differ from English: {what}",
                        "keep each @label, [@key] and [[concept]] of the English paragraph" + since)


def behind(en_text: str | bytes, fm: dict) -> bool:
    """The translation records a hash of its English file, and the English file has changed since."""
    was = str(fm.get("source_hash") or "")
    return bool(was) and was != content.source_hash(en_text)


def _report(en_text: str | bytes, fm: dict, diags: Diags):
    """diags.fault, or diags.warn for a translation that is behind its English file."""
    return diags.warn if behind(en_text, fm) else diags.fault


def _since(en: content.File, tr: content.File) -> str:
    """When the English file changed after the translation was made: a hint to compare the two English texts."""
    was, now = str(tr.fm.get("source_hash") or ""), content.source_hash(en.text)
    if not was or was == now:
        return ""
    return (f"; the English file changed since the translation (source_hash {was}, now {now}): see what changed "
            f"with git log -p {en.rel}")


def _first(what: str) -> str:
    """The first line of an item, for a message."""
    head = what.split("\n", 1)[0]
    return head if len(head) <= 90 else head[:87] + "..."


def _front(en: content.File, tr: content.File, diags: Diags, report) -> None:
    fm = tr.fm
    if fm.get("source") != en.rel:
        diags.fault(tr.rel, 1, 1, "I001", f"the front matter must have source: {en.rel}")
    for k in META:
        if k not in fm:
            diags.fault(tr.rel, 1, 1, "I001", f"the front matter has no `{k}`", "see docs/languages.md, section 3")
    for k, v in en.fm.items():
        if k not in _SPEC_TEXT and fm.get(k) != v:
            report(tr.rel, 1, 1, "I001", f"the front matter must keep `{k}: {v}` of English")
    for k in sorted(set(fm) - set(en.fm) - set(META)):
        diags.fault(tr.rel, 1, 1, "I001", f"the front matter has `{k}`, which English does not have")


def compare_yaml(root: str, en_rel: str, tr_rel: str, diags: Diags) -> None:
    """I001 for a translated volume.yaml or chapter.yaml: every key and value of English but the title, and the
    description of a volume."""
    try:
        en_bytes = open(os.path.join(root, en_rel), "rb").read()
        en = yamlio.load(en_bytes.decode("utf-8")) or {}
        tr = yamlio.load(open(os.path.join(root, tr_rel), encoding="utf-8")) or {}
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return                      # the loader reports a file that does not parse (S003)
    if not isinstance(tr, dict) or not isinstance(en, dict):
        return
    if tr.get("source") != en_rel:
        diags.fault(tr_rel, 1, 1, "I001", f"the file must have source: {en_rel}")
    for k in META:
        if k not in tr:
            diags.fault(tr_rel, 1, 1, "I001", f"the file has no `{k}`", "see docs/languages.md, section 3")
    text = _YAML_TEXT if tr_rel.endswith("volume.yaml") else _SPEC_TEXT
    report = _report(en_bytes, tr, diags)
    for k, v in en.items():
        if k not in text and tr.get(k) != v:
            report(tr_rel, content._line_of(root, tr_rel, k), 1, "I001", f"`{k}` must be as in English: {v}")
    for k in sorted(set(tr) - set(en) - set(META) - set(text)):
        diags.fault(tr_rel, content._line_of(root, tr_rel, k), 1, "I001", f"`{k}` is not a key of the English file")


# ------------------------------------------------------------------ the checks of a language
def banned(root: str, lang: languages.Language) -> dict[str, str]:
    """The banned words of the language: word: the word to use, or ""."""
    p = os.path.join(root, "i18n", lang.folder, "banned.yaml")
    if not os.path.exists(p):
        return {}
    try:
        data = yamlio.load(open(p, encoding="utf-8")) or {}
    except yaml.YAMLError:
        return {}
    if isinstance(data, list):
        return {str(w): "" for w in data}
    if isinstance(data, dict):
        return {str(k): str(v or "") for k, v in data.items()}
    return {}


def text_checks(root: str, rel: str, text: str, words: dict[str, str], diags: Diags) -> None:
    """I005 (NFC) and I004 (banned words) of the text of one translated file."""
    for i, ln in enumerate(text.split("\n"), 1):
        if unicodedata.is_normalized("NFC", ln):
            continue
        col = next(k for k in range(len(ln)) if not unicodedata.is_normalized("NFC", ln[:k + 1] + " "))
        diags.fault(rel, i, col + 1, "I005", "the text is not in Unicode NFC",
                    "use precomposed letters: unicodedata.normalize('NFC', text)")
    if not words:
        return
    body = content.front(text)[2] if rel.endswith(".md") else 1
    for i, ln in enumerate(text.split("\n"), 1):
        if i < body:
            continue
        low = ln.lower()
        for w, use in words.items():
            m = re.search(r"(?<!\w)" + re.escape(w.lower()) + r"(?!\w)", low)
            if m:
                diags.fault(rel, i, m.start() + 1, "I004", f"“{w}” is on the banned list of the language",
                            f"write “{use}”" if use else "")


def files(root: str, lang: languages.Language):
    """(path, relative path) of each Markdown and YAML file under i18n/<folder>/ but strings.yaml and the lists."""
    base = os.path.join(root, "i18n", lang.folder)
    for d, dirs, names in os.walk(base):
        dirs.sort()
        for name in sorted(names):
            path = os.path.join(d, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            if d == base or not name.endswith((".md", ".yaml")):
                continue                # strings.yaml, banned.yaml, figs.yaml, style.md
            yield path, rel


def check(book, lang: languages.Language, codes: list[str] | None, diags: Diags) -> None:
    """The checks of the translated files of the volumes `codes` (all when None)."""
    from . import letters, lists, proofs, style

    root = book.root
    words = banned(root, lang)
    english = {f"i18n/{lang.folder}/{rel.removeprefix('content/')}": rel
               for v in book.volumes for rel in languages.sources(v)}
    prefix = tuple(f"i18n/{lang.folder}/{v.dirname}/" for v in book.volumes
                   if codes is None or v.code in codes)
    figs = f"i18n/{lang.folder}/figs/"
    for path, rel in files(root, lang):
        if rel.startswith(figs):        # the labels of the figures (figlib/i18n.py, I006)
            code = rel[len(figs):].split("/", 1)[0]
            if codes is None or code in codes:
                text_checks(root, rel, open(path, encoding="utf-8").read(), words, diags)
            continue
        if not rel.startswith(prefix):
            if codes is None and rel not in english:
                diags.fault(rel, 0, 0, "I001", "the file translates no English file of the book",
                            "a translation has the path of its English file below i18n/" + lang.folder + "/")
            continue
        text = open(path, encoding="utf-8").read()
        md = rel.endswith(".md")
        of_md = lists.check(text) if md else []
        for f in style.check_text(text, md) + style.dash_faults(text, md) + letters.check(text) + of_md:
            diags.fault(rel, f.line, f.col, f.code, f.message, f.hint)
        for f in proofs.check(text) if md else []:
            diags.warn(rel, f.line, f.col, f.code, f.message, f.hint)
        text_checks(root, rel, text, words, diags)
        en = english.get(rel)
        if en is None:
            diags.fault(rel, 0, 0, "I001", "the file translates no English file of the book",
                        "a translation has the path of its English file below i18n/" + lang.folder + "/")
        elif rel.endswith(".yaml"):
            compare_yaml(root, en, rel, diags)
    for v in book.volumes:
        if codes is not None and v.code not in codes:
            continue
        for tr in v.files:
            if tr.source:
                compare(_english(root, tr.source), tr, diags)


def _english(root: str, rel: str) -> content.File:
    text = content.read(os.path.join(root, rel))
    fm, body, line0 = content.front(text)
    return content.File(os.path.join(root, rel), rel, fm, body, line0, text)


def _bold_name(body: str, names: list[str]) -> bool:
    """A bold text of the body is one of the names. The converter sees only the bold that the index takes as a term:
    up to mhb 0.2.55 none of more than 6 words, as "phân tích ra thừa số nguyên tố", and none in a table or the head of
    a statement; this finds it in the file."""
    want = {norm(x) for x in names}
    return any(norm(ln[x.start(1):x.end(1)]) in want
               for ln in body.split("\n") if "**" in ln for x in _BOLD.finditer(mask(ln)) if not x.group(2))


def terms(book, v, conv, diags: Diags) -> None:
    """I002 at the end of a volume: each concept homed in the volume with a term in the language has that term in
    bold at its home, when the home is translated."""
    lang = book.s.lang
    homes = {f.source: f for f in v.files if f.source}
    english = {f.rel: f.source for f in v.files if f.source}   # in a translated book a home is the translated file
    for c in book.concepts.concepts.values():
        if not c.home or c.home.volume != v.code or c.id in conv.bolded or lang not in c.term:
            continue
        f = homes.get(english.get(c.home.file, c.home.file))
        if f is None or _bold_name(f.body, c.names(lang)):
            continue
        diags.warn(f.rel, f.line0, 1, "I002", f"the home of the concept {c.id} has no bold term **{c.term[lang]}**",
                   f"write **{c.term[lang]}** where the file defines it, or change `term: {lang}:` in {c.path}")
