#!/usr/bin/env python3
"""Show the written chapters of each volume on the home page of the built site.

mhb site pages writes site/read/volumes.json: each volume with written chapters, its URL and its chapters. In the
built public/index.html, the text between <!-- read:CODE --> and <!-- /read:CODE --> (in the list "The first
volumes") becomes a link to the volume and the list of its written chapters. A volume without written chapters keeps
the text of shell/index.html. A volume with written chapters and no such marker gets a row between
<!-- read:more --> and <!-- /read:more -->, in a list of its own after the first volumes. When a volume is complete,
the text between <!-- read:state --> and <!-- /read:state --> (the state of the handbook at the top of the page)
names it. build.sh runs this script after it copies the pages.

The words are those of the language of volumes.json (its key `lang`): English, or Vietnamese for the home page of
/vi/ (shell/vi/index.html, filled from site/vi/read/volumes.json), where each volume also says how much of it is
translated.

    python3 home.py public/index.html site/read/volumes.json
    python3 home.py public/vi/index.html site/vi/read/volumes.json
"""

from __future__ import annotations

import html
import json
import re
import sys

WORDS = {
    "en": {"written": lambda n, t: f"{n} chapter{'s' if n != 1 else ''} of {t} written",
           "all": "All {t} chapters written.", "read": "Read online", "draft": "Draft {f}",
           "needs": "Needs {x}",
           "and": " and ", "pages": "{n} pages", "translated": "", "english": "",
           "more": "Other volumes with written chapters, open to read now.",
           "out": "Out now", "complete": "{names} {verb} complete, to read here", "is": "is", "are": "are",
           "pdf": " or as a PDF."},
    "vi": {"written": lambda n, t: f"Đã viết {n} trong {t} chương",
           "all": "Đã viết đủ {t} chương.", "read": "Đọc trên web", "draft": "{f} bản nháp",
           "needs": "Cần {x}",
           "and": " và ", "pages": "{n} trang", "translated": "Đã dịch {d} trong {t} tệp.",
           "english": " (chưa dịch)",
           "more": "",
           "out": "Đã ra mắt", "complete": "{names} đã có đủ bản tiếng Việt, đọc được ở đây", "is": "", "are": "",
           "pdf": " hoặc dưới dạng PDF."},
}
W = WORDS["en"]


def chapter(c: dict) -> str:
    """A written chapter; in a translation, a chapter that is not translated yet keeps its English title, marked."""
    if c.get("english") and W["english"]:
        return f'<a href="{c["url"]}" lang="en">{html.escape(c["title"])}</a>{W["english"]}'
    return f'<a href="{c["url"]}">{html.escape(c["title"])}</a>'


def block(v: dict) -> str:
    n, total = len(v["written"]), v["chapters"]
    words = W["written"](n, total)
    chapters = ", ".join(chapter(c) for c in v["written"])
    links = [f'<a href="{v["url"]}">{W["read"]}</a>']
    for kind in ("pdf", "epub"):
        if v.get("files", {}).get(kind):
            name = kind.upper() if v.get("complete") else W["draft"].format(f=kind.upper())
            links.append(f'<a href="{v["files"][kind]}">{name}</a>')
    state = ' <span aria-hidden="true">·</span> '.join(links)
    told = W["all"].format(t=total) if n == total else f"{words}: {chapters}."
    if v.get("translated") and W["translated"]:
        told += " " + W["translated"].format(d=v["translated"][0], t=v["translated"][1])
    return (f'<p class="vol-state">{state}</p>\n'
            f'        <p class="vol-written">{told}</p>')


def joined(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + W["and"] + items[-1]


def row(v: dict) -> str:
    """A row of the list of volumes, as in shell/index.html, for a volume that has no row there."""
    facts = []
    if v.get("needs"):
        facts.append(W["needs"].format(x=joined([html.escape(x) for x in v["needs"]])))
    if v.get("pages_planned"):
        facts.append(W["pages"].format(n=v["pages_planned"]))
    meta = ' <span aria-hidden="true">·</span> '.join(facts)
    return (f'      <li class="vol">\n'
            f'        <p class="vol-code">{html.escape(v["code"])}</p>\n'
            f'        <div class="vol-head">\n'
            f'          <h3>{html.escape(v["title"])}</h3>\n'
            + (f'          <p class="vol-meta">{meta}</p>\n' if meta else "")
            + f'        </div>\n'
            f'        {block(v)}\n'
            f'      </li>')


def main() -> int:
    global W
    page, data = sys.argv[1], sys.argv[2]
    got = json.load(open(data, encoding="utf-8"))
    vols = got["volumes"]
    W = WORDS.get(got.get("lang", "en"), WORDS["en"])
    text = open(page, encoding="utf-8").read()
    done: list[str] = []
    more: list[dict] = []
    for v in vols:
        if not v["written"]:
            continue
        pat = re.compile(rf"(<!-- read:{re.escape(v['code'])} -->)(.*?)(<!-- /read:{re.escape(v['code'])} -->)", re.S)
        if pat.search(text):
            text = pat.sub(lambda m, v=v: f"{m.group(1)}\n        {block(v)}\n        {m.group(3)}", text)
            done.append(v["code"])
        else:
            more.append(v)
    rows = "\n".join(row(v) for v in more)
    lead = f'    <p class="prose intro more">{W["more"]}</p>\n' if W["more"] else ""
    extra = (lead +
             f'    <ul class="vols">\n{rows}\n    </ul>\n    ') if rows else ""
    text = re.sub(r"(<!-- read:more -->)(.*?)(<!-- /read:more -->)",
                  lambda m: f"{m.group(1)}\n{extra}{m.group(3)}" if rows else m.group(0), text, flags=re.S)
    done += [v["code"] for v in more] if "<!-- read:more -->" in text else []
    # A volume is out when all its chapters are written and, in a translation, all its files are translated.
    full = [v for v in vols if v.get("complete") and v.get("translated", [0, 0])[0] == v.get("translated", [0, 0])[1]]
    if full:
        names = joined([f'<a href="{v["url"]}">{html.escape(v["code"])} {html.escape(v["title"])}</a>' for v in full])
        verb = W["is"] if len(full) == 1 else W["are"]
        pdf = all(v.get("files", {}).get("pdf") for v in full)
        state = (f'<span class="label">{W["out"]}</span> '
                 + re.sub(r"\s+", " ", W["complete"].format(names=names, verb=verb))
                 + (W["pdf"] if pdf else "."))
        text = re.sub(r"(<!-- read:state -->)(.*?)(<!-- /read:state -->)",
                      lambda m: m.group(1) + state + m.group(3), text, flags=re.S)
    open(page, "w", encoding="utf-8").write(text)
    print(f"home page: written chapters of {', '.join(done) or 'no volume'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
