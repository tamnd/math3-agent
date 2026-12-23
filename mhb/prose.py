"""The style checks of the prose of the content: the words a writer should not use, and the sentences that are hard
to read.

- W002 (fault): a word or phrase of the banned list. The list is style/banned.yaml of the handbook when it has one,
  else the list of mhb (i18n/en/style.yaml). Each entry has a word, a reason and, where there is one, a replacement.
- W003 (warning): a sentence of more than 35 words. A formula, a reference or a citation counts as one word.
- W004 (warning): more than a quarter of the sentences of a file in the passive voice, in a file of at least eight
  sentences. A sentence is passive when a form of "be" comes before a past participle: "is defined", "was given".
- W005 (warning): an informal word or phrase: "a lot", "stuff", and "kind of" or "sort of" when no determiner
  makes a noun of them ("this kind of matrix" is fine).
- W006 (warning): a word of the banned list that is banned only in one sense (an entry with `context`), as "deep"
  as praise; the check cannot see the sense, so the second reading decides.

The banned list of the handbook is `entries:` with `phrase`, `group`, `reason`, `use` and `context`, or the older
`banned:` with `word`. Entries of the group `marks` (the dashes and the ellipsis character) are left to W001.

The checks read only prose: the body of a Markdown file without its code blocks, displays, tables, block fences and
comments, and in each line without its inline code, mathematics, references, citations, concept references, link
targets and attributes. One paragraph is one line (S005), so a sentence never crosses a line.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass

from . import yamlio
from .style import Fault, front_end

HERE = os.path.dirname(os.path.abspath(__file__))
LONG = 35
PASSIVE_SHARE = 0.25
PASSIVE_MIN = 8

# the parts of a line that are not prose, in the order they are taken out
_MASKS = [
    re.compile(r"`[^`\n]*`"),                                    # inline code
    re.compile(r"(?<![\\$])\$[^$\n]+\$"),                        # inline mathematics
    re.compile(r"\[\[[^\]\n]*\]\]"),                             # [[concept]]
    re.compile(r"\[@[^\]\n]*\]"),                                # [@key, p. 3]
    re.compile(r"@[a-z]+:[a-z0-9-]+(?:\[[^\]\n]*\])?"),          # @thm:label[(b)]
    re.compile(r"\]\([^)\n]*\)"),                                # ](target)
    re.compile(r"\{[^{}\n]*\}"),                                 # {attributes}
    re.compile(r"<[^<>\n]*>"),                                   # <https://...>
    re.compile(r"https?://\S+"),
]
_SKIP = re.compile(r"^\s*(:::|\||<!--|\$\$)")
# The head of a box, as ::: pitfall pit:label (Title) {attributes}: its title is prose; the site shows it.
_BOX_TITLE = re.compile(r"^(\s*:::+\s*[A-Za-z][\w-]*(?:\s+[a-z]+:[\w.:-]+)?\s*\()(.*)\)(\s*\{.*\})?\s*$")


@dataclass
class Words:
    banned: list[tuple[re.Pattern, str, str, str, str]]     # pattern, word, reason, replacement, context
    informal: list[tuple[re.Pattern, str]]
    participles: set[str]
    determiners: set[str]
    abbreviations: list[str]
    allowed: dict[str, re.Pattern | None] | None = None    # word: the phrases with it that are allowed


def _phrase(w: str) -> re.Pattern:
    body = r"\s+".join(re.escape(x) for x in w.split())
    return re.compile(r"(?<![\w'’-])" + body + r"(?![\w'’-])", re.I)


def allowed_phrases(word: str, entry: dict) -> list[str]:
    """The phrases with the word that an entry allows: its list `allow`, and each phrase in quotes in its `context`
    that has the word and more words, as 'simply connected' in "as false ease; 'simply connected' in topology is
    allowed". A quote of the word alone (as 'just' in the sense of exactly) is a sense, not a phrase."""
    out = [str(a).strip() for a in entry.get("allow") or [] if str(a).strip()]
    for q in re.findall(r"'([^']+)'|\"([^\"]+)\"|‘([^’]+)’|“([^”]+)”", str(entry.get("context") or "")):
        q = next(x for x in q if x).strip()
        if _phrase(word).search(q) and q.lower() != word.lower():
            out.append(q)
    return out


def _allow(phrases: list[str]) -> re.Pattern | None:
    """One pattern for the allowed phrases, with a space or a hyphen between the words (simply-connected)."""
    if not phrases:
        return None
    parts = [r"[\s-]+".join(re.escape(x) for x in re.split(r"[\s-]+", p)) for p in phrases]
    return re.compile(r"(?<![\w'’-])(?:" + "|".join(parts) + r")(?![\w'’-])", re.I)


def load_words(root: str = "", lang: str = "en") -> Words:
    """The word lists of a language, with the banned list of the handbook when it has one."""
    d = yamlio.load(open(os.path.join(HERE, "i18n", lang, "style.yaml"), encoding="utf-8")) or {}
    banned = d.get("banned") or []
    own = os.path.join(root, "style", "banned.yaml") if root else ""
    if own and os.path.exists(own):
        data = yamlio.load(open(own, encoding="utf-8")) or []
        if isinstance(data, dict):
            data = data.get("entries", data.get("banned"))
        if not isinstance(data, list):
            raise ValueError(f"{own}: the banned list must be a list, or a map with `entries:`")
        banned = data
    out, allowed = [], {}
    for e in banned:
        e = e if isinstance(e, dict) else {"word": str(e)}
        w = str(e.get("phrase") or e.get("word") or "").strip()
        if not w or e.get("group") == "marks" or not re.search(r"\w", w):
            continue                                  # the marks are W001
        out.append((_phrase(w), w, str(e.get("reason") or e.get("group") or ""), str(e.get("use") or ""),
                    str(e.get("context") or "")))
        allowed[w] = _allow(allowed_phrases(w, e))
    return Words(out, [(_phrase(w), w) for w in d.get("informal") or []], set(d.get("participles") or []),
                 set(d.get("determiners") or []), list(d.get("abbreviations") or []), allowed)


def mask(line: str) -> str:
    """The line with each part that is not prose replaced by X and spaces, so that the columns stay."""
    for rx in _MASKS:
        line = rx.sub(lambda m: "X" + " " * (len(m.group(0)) - 1), line)
    return line


def prose_lines(text: str):
    """(line number from 1, masked line) for each line of prose of a Markdown file."""
    lines = text.split("\n")
    front = front_end(lines)
    fence, display = None, False
    for i, ln in enumerate(lines, 1):
        if i <= front:
            continue
        f = re.match(r"^\s*(`{3,}|~{3,})", ln)
        if f:
            if fence is None:
                fence = f.group(1)[0]
            elif fence == f.group(1)[0]:
                fence = None
            continue
        if fence:
            continue
        s = ln.strip()
        if display:
            if "$$" in s:
                display = False
            continue
        if s.startswith("$$"):
            display = s.count("$$") < 2
            continue
        box = _BOX_TITLE.match(ln)
        if box and box.group(2).strip():
            yield i, " " * len(box.group(1)) + mask(box.group(2))
            continue
        if not s or _SKIP.match(ln):
            continue
        yield i, mask(ln)


def sentences(line: str, abbreviations: list[str]) -> list[tuple[int, str]]:
    """The sentences of a line of prose, each with its column from 0."""
    guard = line
    for a in abbreviations:
        guard = re.sub(r"(?<![\w])" + re.escape(a), lambda m: m.group(0).replace(".", "\x01"), guard)
    out, start = [], 0
    for m in re.finditer(r"[.?!:]\s+(?=[A-Z0-9X(\[*\"'])|[.?!]\s*$", guard):
        if m.group(0).startswith(":"):
            continue          # a colon goes on with the sentence
        out.append((start, line[start:m.end()]))
        start = m.end()
    if line[start:].strip():
        out.append((start, line[start:]))
    return [(c + len(s) - len(s.lstrip()), s.strip()) for c, s in out if s.strip()]


def _words(s: str) -> list[str]:
    return re.findall(r"[^\W_](?:[\w'’-]*\w)?", s)


# A subscript written with a bare underscore (S_4, D_n, GL_{2}) where the title is not mathematics or code.
_SUBSCRIPT = re.compile(r"[A-Za-z]_[0-9A-Za-z{]")
_CODE_OR_MATH = _MASKS[:2]


def box_subscripts(text: str) -> list[Fault]:
    """W008 (a warning): a box title with a subscript outside $...$ and backticks, as (The group S_4). The PDF prints
    the underscore and the letter after it on the line; the title wants $S_4$."""
    out = []
    lines = text.split("\n")
    for n, _ in prose_lines(text):
        box = _BOX_TITLE.match(lines[n - 1])
        if not box:
            continue
        title = box.group(2)
        for rx in _CODE_OR_MATH:
            title = rx.sub(lambda m: "X" * len(m.group(0)), title)
        seen = set()
        for m in _SUBSCRIPT.finditer(title):
            head = re.search(r"[\w{}]*$", box.group(2)[:m.start() + 1])
            word = head.group(0) + re.match(r"[\w{}]*", box.group(2)[m.start() + 1:]).group(0)
            if head.start() in seen:
                continue
            seen.add(head.start())
            out.append(Fault(n, len(box.group(1)) + head.start() + 1, "W008",
                             f"the box title has the subscript {word} outside $...$; the PDF prints the underscore",
                             f"write ${word}$, or `{word}` for a name of code"))
    return out


def check(text: str, words: Words) -> list[Fault]:
    out: list[Fault] = []
    total, passive, first = 0, 0, 0
    part_rx = re.compile(r"\b(?:is|are|was|were|be|been|being)\s+(?:(?:not|also|then|now|often|always|usually|"
                         r"never|only|first|still|each|all)\s+)?(?:\w+ly\s+)?(\w+)\b", re.I)
    for n, ln in prose_lines(text):
        body = re.sub(r"^\s*(?:#+|[-*+]|\d+\.)\s+", lambda m: " " * len(m.group(0)), ln)
        for rx, word, reason, use, context in words.banned:
            ok = (words.allowed or {}).get(word)
            spans = [a.span() for a in ok.finditer(body)] if ok else []
            for m in rx.finditer(body):
                if any(a <= m.start() and m.end() <= b for a, b in spans):
                    continue          # inside a phrase that the entry allows, as "simply connected"
                hint = f"use {use}" if use else "leave it out or say it in plain words"
                if context:
                    out.append(Fault(n, m.start() + 1, "W006", f"\"{m.group(0)}\" is banned {context} ({reason})",
                                     hint))
                else:
                    out.append(Fault(n, m.start() + 1, "W002",
                                     f"\"{m.group(0)}\" is on the banned list ({reason})", hint))
        for rx, w in words.informal:
            for m in rx.finditer(body):
                if w in ("kind of", "sort of"):
                    before = re.findall(r"[\w']+", body[:m.start()].lower())
                    if before and before[-1] in words.determiners:
                        continue
                out.append(Fault(n, m.start() + 1, "W005", f"\"{m.group(0)}\" is informal"))
        if ln.lstrip().startswith("#"):
            continue
        for col, s in sentences(body, words.abbreviations):
            ws = _words(s)
            if len(ws) < 3:
                continue
            total += 1
            if len(ws) > LONG:
                out.append(Fault(n, col + 1, "W003", f"a sentence of {len(ws)} words; the limit is {LONG}"))
            for m in part_rx.finditer(s):
                p = m.group(1).lower()
                if p in words.participles or (p.endswith("ed") and len(p) > 3):
                    passive += 1
                    first = first or n
                    break
    out += box_subscripts(text)
    if total >= PASSIVE_MIN and passive / total > PASSIVE_SHARE:
        out.append(Fault(first, 1, "W004", f"{passive} of {total} sentences ({round(100 * passive / total)}%) are in "
                         f"the passive voice; the limit is {round(100 * PASSIVE_SHARE)}%"))
    return out
