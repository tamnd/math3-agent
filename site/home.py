#!/usr/bin/env python3
"""Put the shelf of books on the home page of the built site.

mhb site pages writes <lang>/read/volumes.json: each volume with written chapters (its URL, cover, state and files)
and the volumes of the series that are not started yet ("next"). In the built home page:

    <!-- shelf:css -->                          the link to the colours of the shelves (covers-<hash>.css)
    <!-- shelf:books --> ... <!-- /shelf:books -->  a shelf for each stage (school, university, beyond), with a
                                                card for each volume: cover, code, level, title, state, the links
                                                Read, PDF and EPUB, and the languages of the volume
    <!-- shelf:next --> ... <!-- /shelf:next -->    the spines of the volumes that come next

The text between the markers in shell/ stays when there is no volumes.json. The first file is the data of the page;
the others are the data of the other languages, so that a card links the same volume in each language, and the home
page of a translation also shows the volumes that are only in English yet.

    python3 home.py public/index.html site/read/volumes.json site/vi/read/volumes.json
    python3 home.py public/vi/index.html site/vi/read/volumes.json site/read/volumes.json
"""

from __future__ import annotations

import html
import json
import re
import sys

NAMES = {"en": "English", "vi": "Tiếng Việt", "zh-CN": "中文", "ja": "日本語"}
STAGES = (("school", ("elementary", "middle", "high")), ("university", ("undergraduate",)),
          ("beyond", ("graduate", "research")))
WORDS = {
    "en": {"school": "School", "school_sub": "From the first numbers to the end of high school.",
           "university": "University", "university_sub": "The first years of a degree in mathematics.",
           "beyond": "Beyond", "beyond_sub": "Graduate study and research.",
           "read": "Read", "pdf": "PDF", "epub": "EPUB", "languages": "Languages",
           "english_only": "Not translated yet", "read_en": "Read in English"},
    "vi": {"school": "Phổ thông", "school_sub": "Từ những con số đầu tiên đến hết trung học phổ thông.",
           "university": "Đại học", "university_sub": "Những năm đầu của ngành toán ở đại học.",
           "beyond": "Sau đại học", "beyond_sub": "Cao học và nghiên cứu.",
           "read": "Đọc", "pdf": "PDF", "epub": "EPUB", "languages": "Ngôn ngữ",
           "english_only": "Chưa dịch", "read_en": "Đọc bằng tiếng Anh"},
}


def esc(x: str) -> str:
    return html.escape(str(x))


def stage(level: str) -> str:
    return next((name for name, levels in STAGES if level in levels), "university")


def card(v: dict, lang: str, W: dict, others: dict[str, dict]) -> str:
    """A volume on the shelf. `v` is in the language of the page, or in English (its key `lang`) when the page is a
    translation that does not have it yet. `others` gives the same volume in each other language."""
    own = v["lang"] == lang
    la = "" if own else f' lang="{v["lang"]}"'
    links = [f'<a href="{v["first"]}">{esc(W["read"] if own else W["read_en"])}</a>']
    links += [f'<a href="{u}"{la}>{esc(W[ext])}</a>' for ext, u in v.get("files", {}).items() if ext in W]
    langs = [f'<span>{esc(NAMES.get(v["lang"], v["lang"]))}</span>']
    for tag, x in others.items():
        langs.append(f'<a href="{x["url"]}" hreflang="{tag}" lang="{tag}">{esc(NAMES.get(tag, tag))}</a>')
    status = esc(v["status"]) if own else esc(W["english_only"])
    return (f'<li class="book">\n<a class="book-cover" href="{v["url"]}" tabindex="-1" aria-hidden="true">'
            f'{v["cover_html"]}</a>\n<div class="book-text">\n'
            f'<p class="book-code">{esc(v["code"])}<span>{esc(v.get("level_name", ""))}</span></p>\n'
            f'<h3 class="book-title"><a href="{v["url"]}"{la}>{esc(v["title"])}</a></h3>\n'
            f'<p class="book-status">{status}</p>\n'
            f'<p class="book-links">{" ".join(links)}</p>\n'
            f'<p class="book-langs" aria-label="{esc(W["languages"])}">{" ".join(langs)}</p>\n</div>\n</li>')


def shelves(data: dict, others: list[dict]) -> str:
    lang = data.get("lang", "en")
    W = WORDS.get(lang, WORDS["en"])
    english = next((d for d in others if d.get("lang") == "en"), None)
    mine = {v["code"]: dict(v, lang=lang) for v in data.get("volumes", [])}
    # the order of the series: that of English when the page is a translation, so that the shelves match
    order = [v["code"] for v in (english or data).get("volumes", [])]
    order += [c for c in mine if c not in order]
    groups: dict[str, list[str]] = {}
    for code in order:
        v = mine.get(code)
        if v is None and english is not None:
            v = next((dict(x, lang="en") for x in english["volumes"] if x["code"] == code), None)
        if v is None:
            continue
        same = {d["lang"]: x for d in others for x in d.get("volumes", [])
                if x["code"] == code and d.get("lang") != lang and d.get("lang") != v["lang"]}
        if v["lang"] != lang:
            same.pop("en", None)
        groups.setdefault(stage(v.get("level", "")), []).append(card(v, lang, W, same))
    out = []
    for name, _ in STAGES:
        if name not in groups:
            continue
        cards = "\n".join(groups[name])
        out.append(f'<section class="shelf" aria-labelledby="shelf-{name}">\n'
                   f'<div class="shelf-head"><h2 id="shelf-{name}">{esc(W[name])}</h2>'
                   f'<p>{esc(W[name + "_sub"])}</p></div>\n<ul class="books">\n{cards}\n</ul>\n</section>')
    return "\n".join(out)


def spines(data: dict, others: list[dict]) -> str:
    """The volumes that come next, as spines on a shelf; the plan names them in English."""
    lang = data.get("lang", "en")
    src = data if data.get("next") is not None and lang == "en" else next(
        (d for d in others if d.get("lang") == "en"), data)
    la = "" if src.get("lang", "en") == lang else f' lang="{src.get("lang", "en")}"'
    rows = [f'<li class="spine shelf-{esc(x["shelf"])}{cloth(x)}"><span class="spine-code">{esc(x["code"])}</span>'
            f'<span class="spine-title"{la}>{esc(x["title"])}</span></li>' for x in src.get("next") or []]
    return '<ul class="spines">\n' + "\n".join(rows) + "\n</ul>" if rows else ""


def cloth(x: dict) -> str:
    """The class of the cloth of one volume (cloth-S1), when volumes.json gives it a cloth: covers-<hash>.css of the
    reader gives the class the colour of the cover. No style attribute: the check of the site allows none."""
    code, c = str(x.get("code", "")), str(x.get("cloth", ""))
    return f" cloth-{code}" if re.fullmatch(r"[0-9A-Fa-f]{6}", c) and re.fullmatch(r"[A-Z][A-Z0-9]*", code) else ""


def put(text: str, name: str, inner: str) -> str:
    pat = re.compile(rf"(<!-- shelf:{name} -->)(.*?)(<!-- /shelf:{name} -->)", re.S)
    return pat.sub(lambda m: f"{m.group(1)}\n{inner}\n{m.group(3)}", text) if inner else text


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2:
        print("usage: home.py PAGE DATA [OTHER_DATA ...]", file=sys.stderr)
        return 2
    page, path, rest = argv[0], argv[1], argv[2:]
    data = json.load(open(path, encoding="utf-8"))
    others = [json.load(open(p, encoding="utf-8")) for p in rest]
    text = open(page, encoding="utf-8").read()
    if data.get("css"):
        text = text.replace("<!-- shelf:css -->", f'<link rel="stylesheet" href="{data["css"]}">', 1)
    text = put(text, "books", shelves(data, others))
    text = put(text, "next", spines(data, others))
    open(page, "w", encoding="utf-8").write(text)
    codes = ", ".join(v["code"] for v in data.get("volumes", []))
    print(f"home page {page}: {codes or 'no volume'} on the shelf")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
