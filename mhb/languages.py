"""The languages of the handbook and the state of each translated file.

English is the source: the text is in content/, and every other language follows it file by file. The translation of
content/<path> is i18n/<folder>/<path>, with the same folders and file names. Its front matter (a YAML file: its top
level) records the English text it comes from:

    source_hash: 9c1f4e2a          # the first 8 hexadecimal digits of the sha256 of the English file
    translator: a person or an agent
    reviewed_by: Duc-Tam Nguyen    # empty until a reviewer reads it

Each English file has one of four states in each language:

    missing   there is no translated file
    draft     there is a file, but `reviewed_by` is empty
    current   reviewed, and `source_hash` is the hash of the English file now
    stale     reviewed, but the English file has changed since

A chapter is whole in a language when chapter.yaml and every file of the chapter, its solutions too, have a translated
file, in any state (chapter_whole). A release of the language includes a volume with at least one whole chapter; the
other parts stay English, with a note.

The list of languages is mhb/i18n/languages.yaml, or i18n/languages.yaml of the handbook when it has one. The check
of the strings of each language (I003) is here too: a translated message must parse, must be a message of English,
and must use the values of the English message; a language in the state `active` or `released` must translate every
message. The file is a list of languages, or a map whose key `languages` holds it; the names `full_tag`, `terminology`
and `reviewer` of the handbook are read as `full`, `terms` and `reviewers`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

import yaml

from . import yamlio
from .content import front, source_hash

HERE = os.path.dirname(os.path.abspath(__file__))
STATES = ("current", "stale", "draft", "missing")
LANG_STATES = ("source", "active", "released", "planned")
FIELDS = {"tag", "full", "folder", "name", "script", "state", "plural", "fonts", "terms", "reviewers", "url"}
# the names of the handbook's i18n/languages.yaml for the same fields, and its fields that mhb does not use
ALIASES = {"full_tag": "full", "terminology": "terms", "reviewer": "reviewers"}
OTHER = {"order"}


@dataclass
class Language:
    tag: str
    folder: str
    name: str
    state: str
    plural: str = "one-other"
    full: str = ""
    script: str = ""
    fonts: dict = field(default_factory=dict)
    terms: str = ""
    reviewers: list = field(default_factory=list)
    url: str = ""          # the path of the language on the site: / for English, /vi/ for Vietnamese


def path(root: str = "") -> str:
    """The file of the languages: the one of the handbook, else the one of mhb."""
    own = os.path.join(root, "i18n", "languages.yaml") if root else ""
    return own if own and os.path.exists(own) else os.path.join(HERE, "i18n", "languages.yaml")


def load(root: str = "", diags=None) -> list[Language]:
    """The languages in their order, English first. A bad entry is an S003 fault when `diags` is given, and is left
    out."""
    p = path(root)
    rel = "i18n/languages.yaml" if root and p.startswith(root) else "mhb/i18n/languages.yaml"

    def bad(line: int, msg: str):
        if diags is not None:
            diags.fault(rel, line, 1, "S003", msg)

    try:
        data = yamlio.load(open(p, encoding="utf-8")) or []
    except yaml.YAMLError as e:
        bad(1, f"the YAML does not parse: {e}")
        return []
    if isinstance(data, dict) and set(data) <= {"languages"}:
        data = data.get("languages") or []        # the form `languages: [...]`
    if not isinstance(data, list):
        bad(1, "the languages are a list, or a map with `languages:`")
        return []
    own = {x.tag: x for x in load()} if root and p != path() else {}
    out: list[Language] = []
    for d in data:
        tag = str(d.get("tag") or "") if isinstance(d, dict) else ""
        line = _line(p, f"- tag: {tag}")
        if not tag:
            bad(line, f"a language needs a tag: {d!r:.60}")
            continue
        for k in sorted(set(d) - FIELDS - set(ALIASES) - OTHER):
            bad(line, f"language {tag}: `{k}` is not a field of a language")
        d = {ALIASES.get(k, k): v for k, v in d.items()}
        if isinstance(d.get("reviewers"), str):
            d["reviewers"] = [d["reviewers"]] if d["reviewers"] else []
        state = d.get("state", "planned")
        plural = d.get("plural") or (own[tag].plural if tag in own else "one-other")
        # the folder below i18n/, written as `vi` or `i18n/vi`; the source stays in content/
        folder = str(d.get("folder") or tag.lower()).removeprefix("i18n/")
        if state == "source" and folder == "content":
            folder = tag.lower()
        if state not in LANG_STATES:
            bad(line, f"language {tag}: the state must be one of {', '.join(LANG_STATES)}, not {state}")
            continue
        if plural not in ("one-other", "other"):
            bad(line, f"language {tag}: the plural rule must be one-other or other, not {plural}")
            continue
        if folder != folder.lower():
            bad(line, f"language {tag}: the folder must be in lower case")
        if (state == "source") != (not out):
            bad(line, f"language {tag}: the source language comes first, and only it has the state source")
        if any(x.tag == tag or x.folder == folder for x in out):
            bad(line, f"language {tag}: the tag or the folder is given twice")
            continue
        out.append(Language(tag, folder, str(d.get("name") or tag), state, plural, str(d.get("full") or tag),
                            str(d.get("script") or ""), dict(d.get("fonts") or {}), str(d.get("terms") or ""),
                            list(d.get("reviewers") or []),
                            _url(d.get("url"), "/" if state == "source" else f"/{folder}/")))
    return out


def _url(u, default: str) -> str:
    u = str(u or default).strip()
    return "/" + u.strip("/") + "/" if u.strip("/") else "/"


def language(tag: str, root: str = "") -> Language | None:
    """The language with this tag or folder, in any case."""
    t = tag.lower()
    return next((x for x in load(root) if x.tag.lower() == t or x.folder == t), None)


# ------------------------------------------------------------------ the state of each file
@dataclass
class FileState:
    source: str        # the English file, relative to the root
    path: str          # the translated file, relative to the root
    state: str         # one of STATES
    recorded: str = "" # the hash in the translated file
    hash: str = ""     # the hash of the English file now

    @property
    def behind(self) -> bool:
        """A draft whose English file has changed since the translator read it."""
        return self.state == "draft" and self.recorded != self.hash


def sources(vol) -> list[str]:
    """The English files of a volume, relative to the root, in the order of the book."""
    def rel(f) -> str:
        return f.source or f.rel        # a translated file keeps the path of its English file

    out = [vol.yaml_rel] + [rel(f) for f in vol.front]
    for ch in vol.chapters:
        out += chapter_sources(ch)
    return out + [rel(f) for f in vol.back]


def chapter_sources(ch) -> list[str]:
    """The English files of a chapter, relative to the root: chapter.yaml, its pages and its solutions."""
    def rel(f) -> str:
        return f.source or f.rel

    return [ch.yaml_rel] + [rel(f) for f in ch.files] + ([rel(ch.solutions)] if ch.solutions else [])


def translated(lang: Language, rel: str) -> str:
    """The translation of content/<path>: i18n/<folder>/<path>."""
    return f"i18n/{lang.folder}/{rel.removeprefix('content/')}"


def meta(text: str, rel: str) -> dict:
    """The fields of a translated file: its front matter, or the top level of a YAML file."""
    try:
        data = yamlio.load(text) if rel.endswith(".yaml") else front(text)[0]
    except yaml.YAMLError:
        return {}
    return data if isinstance(data, dict) else {}


def state(root: str, lang: Language, rel: str) -> FileState:
    with open(os.path.join(root, rel), "rb") as f:
        now = source_hash(f.read())
    t = translated(lang, rel)
    p = os.path.join(root, t)
    if not os.path.exists(p):
        return FileState(rel, t, "missing", "", now)
    m = meta(open(p, encoding="utf-8").read(), t)
    recorded = str(m.get("source_hash") or "")
    if not str(m.get("reviewed_by") or "").strip():
        return FileState(rel, t, "draft", recorded, now)
    return FileState(rel, t, "current" if recorded == now else "stale", recorded, now)


def status(book, lang: Language, codes: list[str] | None = None) -> dict[str, list[FileState]]:
    """The state of each English file of each volume in a language."""
    return {v.code: [state(book.root, lang, rel) for rel in sources(v)]
            for v in book.volumes if codes is None or v.code in codes}


def summary(states: list[FileState]) -> str:
    """"7 of 12 current (58%), 2 stale, 1 draft, 2 missing"; a draft of an older English text is "behind"."""
    n = {s: sum(1 for f in states if f.state == s) for s in STATES}
    share = round(100 * n["current"] / len(states)) if states else 0
    rest = [f"{n[s]} {s}" + (f" ({b} behind)" if s == "draft" and (b := sum(f.behind for f in states)) else "")
            for s in STATES[1:] if n[s]]
    return f"{n['current']} of {len(states)} current ({share}%)" + (f", {', '.join(rest)}" if rest else "")


def counts(states: list[FileState]) -> dict[str, int]:
    """The count of files in each state, and of drafts that are behind."""
    out = {s: sum(1 for f in states if f.state == s) for s in STATES}
    out["behind"] = sum(f.behind for f in states)
    out["total"] = len(states)
    return out


def chapter_whole(root: str, lang: Language, ch) -> bool:
    """A chapter that the books of the language print in the language: chapter.yaml and every file of the chapter,
    its solutions too, have a translated file. A stale file or a draft of an older English text counts: the book shows
    that translation, as the website does, and `mhb check --lang` reports it."""
    return all(os.path.exists(os.path.join(root, translated(lang, rel))) for rel in chapter_sources(ch))


def chapters_done(root: str, lang: Language, vol) -> tuple[int, int]:
    """How many chapters of the volume are whole in the language (chapter_whole), and how many chapters it has."""
    return sum(chapter_whole(root, lang, ch) for ch in vol.chapters), len(vol.chapters)


def strings_done(root: str, lang: Language) -> tuple[int, int]:
    """How many messages of English the language translates, in mhb or in the handbook, and how many there are."""
    from .strings import load_file

    english = load_file(os.path.join(HERE, "i18n", "en", "strings.yaml"))
    if lang.state == "source":
        return len(english), len(english)
    have = set(load_file(os.path.join(HERE, "i18n", lang.folder, "strings.yaml")))
    have |= set(load_file(os.path.join(root, "i18n", lang.folder, "strings.yaml")))
    return len(have & set(english)), len(english)


# ------------------------------------------------------------------ the strings of each language (I003)
def check_strings(root: str, diags) -> None:
    from .strings import check_message, load_file, names

    english = load_file(os.path.join(HERE, "i18n", "en", "strings.yaml"))
    for lang in load(root, diags)[1:]:
        done: set[str] = set()
        for base, shown in ((HERE, "mhb"), (root, "")):
            rel = "/".join(x for x in (shown, "i18n", lang.folder, "strings.yaml") if x)
            p = os.path.join(base, "i18n", lang.folder, "strings.yaml")
            for key, msg in load_file(p).items():
                line = _line(p, f"{key}:")
                why = check_message(msg)
                if key not in english:
                    diags.fault(rel, line, 1, "I003", f"{key} is not a message of English")
                elif why:
                    diags.fault(rel, line, 1, "I003", f"{key}: {why}")
                elif names(msg) != names(english[key]):
                    want = ", ".join(sorted(names(english[key]))) or "none"
                    diags.fault(rel, line, 1, "I003", f"{key} must use the values of the English message: {want}")
                else:
                    done.add(key)
        lost = [k for k in english if k not in done]
        if lang.state in ("active", "released") and lost:
            diags.fault(f"i18n/{lang.folder}/strings.yaml", 1, 1, "I003",
                        f"the language {lang.tag} is active but does not translate {len(lost)} messages: "
                        f"{', '.join(lost[:5])}{', ...' if len(lost) > 5 else ''}")


def _line(p: str, start: str) -> int:
    """The first line of the file that starts with the text; 1 when none does."""
    try:
        for i, ln in enumerate(open(p, encoding="utf-8"), 1):
            if ln.startswith(start):
                return i
    except OSError:
        pass
    return 1
