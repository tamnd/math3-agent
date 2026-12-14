#!/usr/bin/env python3
"""Show the written chapters of each volume on the home page of the built site.

mhb site pages writes site/read/volumes.json: each volume with written chapters, its URL and its chapters. In the
built public/index.html, the text between <!-- read:CODE --> and <!-- /read:CODE --> (in the list "The first
volumes") becomes a link to the volume and the list of its written chapters. A volume without written chapters keeps
the text of shell/index.html. A volume with written chapters and no such marker gets a row between
<!-- read:more --> and <!-- /read:more -->, in a list of its own after the first volumes. When a volume is complete,
the text between <!-- read:state --> and <!-- /read:state --> (the state of the handbook at the top of the page)
names it. build.sh runs this script after it copies the pages.

    python3 home.py public/index.html site/read/volumes.json
"""

from __future__ import annotations

import html
import json
import re
import sys


def block(v: dict) -> str:
    n, total = len(v["written"]), v["chapters"]
    words = f"{n} chapter{'s' if n != 1 else ''} of {total} written"
    chapters = ", ".join(f'<a href="{c["url"]}">{html.escape(c["title"])}</a>' for c in v["written"])
    links = [f'<a href="{v["url"]}">Read online</a>']
    draft = "" if v.get("complete") else "Draft "
    if v.get("files", {}).get("pdf"):
        links.append(f'<a href="{v["files"]["pdf"]}">{draft}PDF</a>')
    if v.get("files", {}).get("epub"):
        links.append(f'<a href="{v["files"]["epub"]}">{draft}EPUB</a>')
    state = ' <span aria-hidden="true">·</span> '.join(links)
    told = f"All {total} chapters written." if n == total else f"{words}: {chapters}."
    return (f'<p class="vol-state">{state}</p>\n'
            f'        <p class="vol-written">{told}</p>')


def joined(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def row(v: dict) -> str:
    """A row of the list of volumes, as in shell/index.html, for a volume that has no row there."""
    facts = []
    if v.get("needs"):
        facts.append("Needs " + joined([html.escape(x) for x in v["needs"]]))
    if v.get("pages_planned"):
        facts.append(f'{v["pages_planned"]} pages')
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
    page, data = sys.argv[1], sys.argv[2]
    vols = json.load(open(data, encoding="utf-8"))["volumes"]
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
    extra = (f'    <p class="prose intro more">Other volumes with written chapters, open to read now.</p>\n'
             f'    <ul class="vols">\n{rows}\n    </ul>\n    ') if rows else ""
    text = re.sub(r"(<!-- read:more -->)(.*?)(<!-- /read:more -->)",
                  lambda m: f"{m.group(1)}\n{extra}{m.group(3)}" if rows else m.group(0), text, flags=re.S)
    done += [v["code"] for v in more] if "<!-- read:more -->" in text else []
    full = [v for v in vols if v.get("complete")]
    if full:
        names = joined([f'<a href="{v["url"]}">{html.escape(v["code"])} {html.escape(v["title"])}</a>' for v in full])
        verb = "is" if len(full) == 1 else "are"
        pdf = all(v.get("files", {}).get("pdf") for v in full)
        state = (f'<span class="label">Out now</span> {names} {verb} complete, to read here'
                 + (" or as a PDF." if pdf else "."))
        text = re.sub(r"(<!-- read:state -->)(.*?)(<!-- /read:state -->)",
                      lambda m: m.group(1) + state + m.group(3), text, flags=re.S)
    open(page, "w", encoding="utf-8").write(text)
    print(f"home page: written chapters of {', '.join(done) or 'no volume'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
