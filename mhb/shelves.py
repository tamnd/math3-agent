"""One static site for each shelf of the library: the pages inside the books of shelf A at math3-a.tamnd.com, those of
shelf G at math3-g.tamnd.com, and the home pages, the lists of the books and the other top pages at math3.tamnd.com.

A version of a Cloudflare Worker takes at most 20,000 static files (Workers Free), and the site has a page for each
section in each language. With MHB_SHELVES=1, `mhb publish` and `mhb site deploy` split the built and checked public/
just before the deploy. Without it nothing here runs, and the site is one Worker as before.

    <site>/public/                    the top pages (the main site)
    <site>/shelves/<letter>/public/   /read/<volume>/... and /<lang>/read/<volume>/... of the shelf, at the same paths,
                                      with the shared files that they load, 404.html, version.json, _headers, and a
                                      robots.txt, sitemaps, _redirects and /read/moved.json of their own
    <site>/shelves/<letter>/wrangler.jsonc   the settings of the main site, with the name and the host of the shelf
    <site>/shelves/shelves.json       what the split wrote (last, so a split that stopped has none)

The letters come from the volumes in public/, so the first volume of a new shelf makes its site with no change by hand.

- The files are moved, not copied, and each page is written once, so the split runs under squeeze.py --during and the
  disk holds one copy of the site. A shared file on a shelf is a hard link where the disk has them.
- A link to a page of another host becomes absolute; a link inside a host stays as it is. The canonical, hreflang and
  og:url addresses name the host of their page. What a page loads (scripts, style sheets, images, fonts) is always on
  its own host, as the Content-Security-Policy asks: a shelf gets the shared files, and the main site gets the
  pictures of volumes that its pages show below /books/.
- _redirects of the main site sends each old address of a page to its shelf. Cloudflare follows a rule also when a file
  is at that address, so a rule such as /read/c* would take /read/code-<hash>.css. The rules are /read/c:n/* (one for
  each shelf and language, dynamic) and /read/c17 (one for each volume and language, static). Their status is
  MHB_SHELVES_REDIRECT (302 by default: a browser does not keep it, so the split can be taken back; 301 later).
- _redirects of a shelf has the rules of its volumes that public/_redirects had, and as many of the old addresses of
  sections in moved.json as fit, so most of them no longer need the 404 page. The top addresses go to the main site.
- The split stops, and nothing is deployed, when a link that had its page before has none on the host that it names,
  when a file is lost, when a rule takes the address of a file, or when a page loads what the policy of its host blocks.
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import sys
import time
from dataclasses import dataclass, field

FOLDER = "shelves"
RECORD = "shelves.json"
BOOKS = "books"                 # the main site keeps the pictures of volumes that its pages show below /books/
STATUSES = (301, 302, 307, 308)
STATIC_RULES, DYNAMIC_RULES = 1900, 100     # Cloudflare takes 2,000 static rules and 100 dynamic ones

VOLUME = re.compile(r"/(?:([a-z]{2,3}(?:-[A-Za-z0-9]+)?)/)?read/(([a-z])[0-9]+)(?=/|$)")
SETTINGS = ("_headers", "_redirects", "_worker.js", ".assetsignore")


class Fault(Exception):
    """The split or its check finds something wrong; nothing is deployed."""


def on() -> bool:
    """Whether MHB_SHELVES asks for one site for each shelf."""
    return os.environ.get("MHB_SHELVES", "").strip().lower() in ("1", "yes", "on", "true")


def redirect_status() -> int:
    """The status of the redirects of the main site to the shelves ($MHB_SHELVES_REDIRECT, by default 302)."""
    raw = os.environ.get("MHB_SHELVES_REDIRECT", "").strip() or "302"
    if not raw.isdigit() or int(raw) not in STATUSES:
        raise Fault(f"MHB_SHELVES_REDIRECT is {raw}; it takes {', '.join(map(str, STATUSES))}")
    return int(raw)


def shelf(path: str) -> str:
    """The letter of the shelf of a URL path (/read/a1/..., /vi/read/a1), or "" for a path of the main site."""
    m = VOLUME.match(path)
    return m[3] if m else ""


# ---------------------------------------------------------------- rules of _redirects

def parse_rules(text: str) -> list[tuple[str, str, int]]:
    """The rules of a _redirects file: (source, destination, status), in the order of the file."""
    out = []
    for line in text.splitlines():
        words = line.split()
        if len(words) >= 2 and not words[0].startswith("#"):
            out.append((words[0], words[1], int(words[2]) if len(words) > 2 and words[2].isdigit() else 302))
    return out


def dynamic(source: str) -> bool:
    return "*" in source or re.search(r":[A-Za-z]", source) is not None


def rules_regex(rules: list[tuple[str, str, int]]) -> re.Pattern:
    """One pattern for each URL path that a rule takes."""
    pats = ["".join(".*" if p == "*" else "[^/]+" if p.startswith(":") else re.escape(p)
                    for p in re.split(r"(\*|:[A-Za-z]\w*)", src)) for src, _, _ in rules]
    return re.compile("|".join(pats) if pats else r"(?!)")


# ---------------------------------------------------------------- the links of a page

LINK_TEXT = (r'(?<=\s)(href|src|srcset|poster|data|content|xlink:href|data-[a-z-]+)='
             r'"((?:ORIGIN)?/(?!/)[^"]*|\d+;[^"]*)"')
TAG = re.compile(r"""<([A-Za-z][\w:-]*)(?=[\s/>])(?:[^>"']|"[^"]*"|'[^']*')*>""")
REL = re.compile(r'\srel="([^"]*)"')
LOADS = {"script", "img", "source", "iframe", "frame", "embed", "object", "audio", "video", "track", "image", "use",
         "input"}
LOAD_RELS = {"stylesheet", "icon", "apple-touch-icon", "preload", "modulepreload", "manifest", "mask-icon"}
REFRESH = re.compile(r"(\d+\s*;\s*url=\s*)(\S.*)", re.I | re.S)


def tag_at(text: str, at: int) -> re.Match | None:
    """The tag that holds the attribute at `at`, or None when the place is in the text of the page."""
    lt = at
    for _ in range(20):         # a `<` in the value of an attribute before it starts no tag
        lt = text.rfind("<", 0, lt)
        if lt < 0:
            return None
        m = TAG.match(text, lt)
        if m:
            return m if m.end() > at else None
    return None


@dataclass
class Page:
    """A page with the links of its host."""
    text: str
    links: set = field(default_factory=set)         # (letter of the host, URL path) of each local link
    loads: set = field(default_factory=set)         # the URL paths, before the split, of the files that it loads
    tags: list = field(default_factory=list)        # the tags that load them, for the check of the policy


class Rewriter:
    def __init__(self, origin: str, hosts: dict[str, str]):
        self.origin = origin                        # https://math3.tamnd.com
        self.hosts = {"": origin, **hosts}          # letter -> https://math3-a.tamnd.com
        self.link = re.compile(LINK_TEXT.replace("ORIGIN", re.escape(origin)))

    def owner(self, path: str) -> str:
        s = shelf(path)
        return s if s in self.hosts else ""

    def page(self, text: str, here: str) -> Page:
        out = Page("")
        parts, done = [], 0
        for m in self.link.finditer(text):
            tag = tag_at(text, m.start())
            if tag is None:
                continue
            attr, value = m[1], m[2]
            name = tag[1].lower()
            new = value
            if attr == "content":
                r = REFRESH.fullmatch(value)
                if name == "meta" and r:
                    new = r[1] + self.go(r[2], here, out)
                elif value.startswith(self.origin):
                    new = self.go(value, here, out)
            elif value[0].isdigit():
                continue
            elif self.loaded(name, attr, tag[0]):
                new = (", ".join(" ".join([self.load(w[0], here, out), *w[1:]])
                                 for w in (c.split() for c in value.split(",")) if w)
                       if attr == "srcset" else self.load(value, here, out))
                out.tags.append(tag[0].replace(f'"{value}"', f'"{new}"'))
            else:
                new = self.go(value, here, out)
            if new != value:
                parts += [text[done:m.start(2)], new]
                done = m.end(2)
        out.text = "".join(parts) + text[done:]
        return out

    @staticmethod
    def loaded(name: str, attr: str, tag: str) -> bool:
        if name == "link":
            rel = REL.search(tag)
            return bool(rel) and bool(LOAD_RELS & set(rel[1].lower().split()))
        return name in LOADS

    def split(self, ref: str) -> tuple[bool, str]:
        """(whether the link names the origin, its path with the query and the fragment)"""
        if ref.startswith(self.origin + "/"):
            return True, ref[len(self.origin):]
        return False, ref

    @staticmethod
    def path(ref: str) -> str:
        return html.unescape(ref).split("#", 1)[0].split("?", 1)[0]

    def go(self, ref: str, here: str, page: Page) -> str:
        """A link that a reader follows, or the address of a page."""
        absolute, rest = self.split(ref)
        if not rest.startswith("/") or rest.startswith("//"):
            return ref
        path = self.path(rest)
        to = self.owner(path)
        page.links.add((to, path))
        return self.hosts[to] + rest if absolute or to != here else rest

    def load(self, ref: str, here: str, page: Page) -> str:
        """A file that the page loads: it is on the host of the page."""
        absolute, rest = self.split(ref)
        if not rest.startswith("/") or rest.startswith("//"):
            return ref
        path = self.path(rest)
        page.loads.add(path)
        if not here and self.owner(path):
            rest = f"/{BOOKS}{rest}"
            path = f"/{BOOKS}{path}"
        page.links.add((here, path))
        return rest


# ---------------------------------------------------------------- the split

@dataclass
class Shelf:
    letter: str
    host: str
    name: str
    folder: str
    pages: int = 0              # the pages of its volumes (404.html is a copy)
    files: int = 0              # the files that wrangler uploads
    copies: int = 0             # those of them that are copies of shared files or made for the shelf
    rules: int = 0              # the static rules
    volumes: list = field(default_factory=list)
    marks: list = field(default_factory=list)       # the pages that the check after a deploy fetches

    @property
    def public(self) -> str:
        return os.path.join(self.folder, "public")

    @property
    def origin(self) -> str:
        return "https://" + self.host


def settings(site: str) -> dict:
    """The settings of the main site with no Worker code (pack.py --static-config)."""
    from pathlib import Path

    from . import website
    return website.module("pack").static_config(Path(site) / "wrangler.jsonc")


def main_host(cfg: dict) -> str:
    for r in cfg.get("routes") or []:
        pattern = r.get("pattern", "") if isinstance(r, dict) else r
        if re.fullmatch(r"[\w-]+(\.[\w-]+)+", pattern) and isinstance(r, dict) and r.get("custom_domain"):
            return pattern
    raise Fault("wrangler.jsonc has no route with a custom domain, so the hosts of the shelves have no name")


def shelf_settings(cfg: dict, letter: str) -> dict:
    """The settings of the site of a shelf: math3 at math3.tamnd.com gives math3-a at math3-a.tamnd.com."""
    first, rest = main_host(cfg).split(".", 1)
    out = {**cfg, "name": f"{cfg['name']}-{letter}",
           "routes": [{"pattern": f"{first}-{letter}.{rest}", "custom_domain": True}]}
    out["assets"] = {**cfg["assets"], "directory": "./public"}
    return out


def files_below(folder: str) -> list[str]:
    """The files below a folder, as paths with /, sorted."""
    out = []
    for top, _, names in os.walk(folder):
        rel = os.path.relpath(top, folder).replace(os.sep, "/")
        out += [n if rel == "." else f"{rel}/{n}" for n in names]
    return sorted(out)


def read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def share(src: str, dst: str) -> None:
    """One more name for a file that does not change, or a copy on a disk with no hard links."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def url_of(rel: str) -> str:
    """The URL path of a file: read/a1/index.html is /read/a1/."""
    return "/" + (rel[:-len("index.html")] if rel == "index.html" or rel.endswith("/index.html") else rel)


def record_path(site: str) -> str:
    return os.path.join(site, FOLDER, RECORD)


def load(site: str) -> tuple[dict, list[Shelf]]:
    """What the split of this checkout wrote: (the record, the shelves), or ({}, []) with no finished split."""
    try:
        data = json.loads(read(record_path(site)))
    except (OSError, ValueError):
        return {}, []
    keys = Shelf.__dataclass_fields__
    return data, [Shelf(**{**{k: v for k, v in s.items() if k in keys},
                           "folder": os.path.join(site, FOLDER, s["letter"])}) for s in data["shelves"]]


def marked_pages(public: str, langs: list[str], letters: list[str]) -> dict[str, list[str]]:
    """For each shelf the pages that the check after a deploy fetches: the first page of its first volume, the first
    chapter of that, and the first page of the first volume in each other language."""
    out: dict[str, list[str]] = {x: [] for x in letters}
    for lang in ["", *langs]:
        try:
            vols = json.loads(read(os.path.join(public, *([lang] if lang else []), "read", "volumes.json")))
        except (OSError, ValueError):
            continue
        vols = vols.get("volumes", []) if isinstance(vols, dict) else vols
        seen = set()
        for v in vols:
            x = shelf(v.get("url", ""))
            if x in out and x not in seen:
                seen.add(x)
                out[x].append(v["url"])
                if not lang and v.get("written"):
                    out[x].append(v["written"][0].get("url", ""))
    return {x: [u for u in urls if u] for x, urls in out.items()}


SCRIPT_FILE = re.compile(r"""["'](/[\w./-]+\.(?:json|js|css|svg|woff2?))["']""")
CSS_URL = re.compile(r"""url\(\s*["']?([^"')]+?)["']?\s*\)|@import\s+["']([^"']+)["']""")


def used_by(rel: str, text: str) -> list[str]:
    """The URL paths of the files of the site that a style sheet or a script loads."""
    from urllib.parse import urljoin, urlparse
    if rel.endswith(".js"):
        return SCRIPT_FILE.findall(text)
    out = []
    for a, b in CSS_URL.findall(text):
        u = urlparse(urljoin("//x/" + rel, a or b))
        if u.netloc == "x" and not (a or b).startswith("data:"):
            out.append(u.path)
    return out


def sitemaps(text: str, owner, hosts: dict[str, str], origin: str) -> dict[str, str]:
    """The sitemap of a reader in parts: letter -> the sitemap with its pages, "" for the main site."""
    rows = re.findall(r"[ \t]*<url>.*?</url>\n?", text, re.S)
    parts: dict[str, list[str]] = {}
    for row in rows:
        m = re.search(r"<loc>\s*([^<]*?)\s*</loc>", row)
        path = m[1][len(origin):] if m and m[1].startswith(origin) else "/"
        parts.setdefault(owner(path), []).append(row)
    at = text.find(rows[0]) if rows else len(text)
    end = text.rfind(rows[-1]) + len(rows[-1]) if rows else len(text)

    def moved(row: str) -> str:
        return re.sub(re.escape(origin) + r"(/[^<\"\s]*)", lambda m: hosts[owner(m[1])] + m[1], row)
    return {x: text[:at] + "".join(moved(r) for r in rs) + text[end:] for x, rs in parts.items()}


def main_rules(volumes: list[tuple[str, str]], hosts: dict[str, str], status: int) -> str:
    """_redirects of the main site: each address of a page of a volume goes to the host of its shelf. A rule with the
    slash after the number (/read/c:n/*) leaves /read/covers-<hash>.css and /read/sitemap.xml alone; the address of a
    volume with no slash at its end (/read/c17) has a static rule. The static rules come first."""
    lines = ["# made by mhb/shelves.py of tamnd/math3-agent: the pages of the volumes are on the site of their shelf"]
    fixed = [f"{p}read/{code} {hosts[code[0]]}{p}read/{code}/ {status}" for p, code in volumes]
    kinds = sorted({(p, code[0]) for p, code in volumes}, key=lambda x: (x[0], x[1]))
    loose = [f"{p}read/{x}:n/* {hosts[x]}{p}read/{x}:n/:splat {status}" for p, x in kinds]
    limits("the main site", len(fixed), len(loose))
    return "\n".join(lines + fixed + loose) + "\n"


def limits(who: str, fixed: int, loose: int) -> None:
    if fixed > STATIC_RULES or loose > DYNAMIC_RULES:
        raise Fault(f"_redirects of {who} would have {fixed} static rules and {loose} dynamic ones; the split takes "
                    f"at most {STATIC_RULES} and {DYNAMIC_RULES} (Cloudflare 2,000 and 100)")


def shelf_rules(letter: str, rules: list[tuple[str, str, int]], moved: dict, langs: list[str], tops: list[str],
                own: set[str], origin: str, status: int) -> tuple[str, int]:
    """_redirects of a shelf, and the number of its static rules: the top addresses go to the main site; the rules of
    public/_redirects for its volumes as they were; then the old addresses of sections in moved.json (`moved`), in
    English and in each language that has the new page, as many as fit; then the dynamic rules."""
    lines = [f"# made by mhb/shelves.py of tamnd/math3-agent: shelf {letter.upper()}"]
    fixed = [f"{t} {origin}{t if t.endswith('/') else t + '/'} {status}" for t in tops]
    kept = [r for r in rules if not dynamic(r[0]) and shelf(r[0]) == letter]
    fixed += [f"{a} {b} {s}" for a, b, s in kept]
    ruled = {a for a, _, _ in kept}
    room = STATIC_RULES - len(fixed)
    for lang in ["", *langs]:
        p = f"/{lang}/read/" if lang else "/read/"
        for at, secs in sorted(moved.items()):
            for old, new in sorted(secs.items()):
                a, b = f"{p}{at}{old}/", f"{p}{at}{new}"
                if room > 0 and a not in ruled and b.split("#", 1)[0] in own and a not in own:
                    fixed.append(f"{a} {b} 301")
                    room -= 1
    loose = [f"{a} {b} {s}" for a, b, s in rules if dynamic(a)]
    limits(f"shelf {letter.upper()}", len(fixed), len(loose))
    return "\n".join(lines + fixed + loose) + "\n", len(fixed)


def split(site: str) -> tuple[dict, list[Shelf]]:
    """Split the built public/ of a checkout of tamnd/math3 (see the text of this module). Raise Fault, with no
    shelves.json, when a check of the split fails: public/ is then not whole, and the next build writes it again."""
    from . import csp, stamp
    status = redirect_status()
    cfg = settings(site)
    public, top = os.path.join(site, "public"), os.path.join(site, FOLDER)
    if os.path.isdir(top):              # public/ may lack the volumes that the split before moved
        raise Fault(f"{public} is split already, or a split of it stopped; build the site again first")
    before = files_below(public)
    names = set(before)
    if any(f.endswith("/pack.txt") for f in before):
        raise Fault("the pages of public/ are in packs, which need Worker code; build the site again with MHB_PACK=0")
    for need in ("404.html", "_headers", "version.json", "robots.txt"):
        if need not in names:
            raise Fault(f"{public} has no {need}")
    found = {(m[1] or "", m[2]) for f in before if (m := VOLUME.match("/" + f)) and f != m[0].lstrip("/")}
    letters = sorted({code[0] for _, code in found})
    if not letters:
        raise Fault(f"{public} has no volume, so there is no shelf")
    langs = sorted({lang for lang, _ in found if lang})
    volumes = sorted(((f"/{lang}/" if lang else "/", code) for lang, code in found),
                     key=lambda v: (v[0], v[1][0], int(v[1][1:])))
    origin = "https://" + main_host(cfg)
    shelves = []
    for x in letters:
        conf = shelf_settings(cfg, x)
        folder = os.path.join(top, x)
        write(os.path.join(folder, "wrangler.jsonc"), json.dumps(conf, indent=2) + "\n")
        shelves.append(Shelf(x, conf["routes"][0]["pattern"], conf["name"], folder,
                             volumes=sorted({c for _, c in found if c[0] == x}, key=lambda c: int(c[1:]))))
    write(os.path.join(top, ".gitignore"), "*\n")
    hosts = {s.letter: s.origin for s in shelves}
    rw = Rewriter(origin, hosts)
    hosts = rw.hosts
    folders = {"": public, **{s.letter: s.public for s in shelves}}
    build = json.loads(read(os.path.join(public, "version.json"))).get("build", "")
    marks = marked_pages(public, langs, letters)
    mark = {os.path.relpath(stamp.page_file(public, u), public).replace(os.sep, "/")
            for urls in marks.values() for u in urls}
    tag = f'<meta name="{stamp.META}" content="{build}">'
    policy = csp.parse_headers(read(os.path.join(public, "_headers")))
    links: dict[tuple[str, str, str], str] = {}     # (host of the page, host of the target, path) -> a page with it
    loads: dict[str, set[str]] = {x: set() for x in folders}
    judged: dict[tuple, list[str]] = {}
    faults: list[str] = []

    def rewrite(rel: str, here: str, src: str, dst: str) -> None:
        old = read(src)
        page = rw.page(old, here)
        if build and rel in mark and f'name="{stamp.META}"' not in page.text:
            page.text = page.text.replace("</head>", tag + "\n</head>", 1)
        for to, path in page.links:
            links.setdefault((here, to, path), rel)
        loads[here] |= page.loads
        path = url_of(rel)
        value = csp.policy_for(policy, path)
        key = (here, value, "".join(page.tags))
        if key not in judged:
            needs = csp.needs_html(key[2], hosts[here] + path)
            judged[key] = csp.judge(csp.parse_csp(value), needs, hosts[here]) if value else ["no policy in _headers"]
            faults.extend(f"{hosts[here]}{path}: the CSP blocks {b}" for b in judged[key])
        if src != dst or page.text != old:
            write(dst, page.text)

    # the pages of the volumes go to their shelf: each is written once at its new place and then leaves public/
    pages_before = sum(f.endswith(".html") for f in before)
    at = {}                                         # file -> letter of its host
    for rel in before:
        x = at[rel] = rw.owner("/" + rel)
        if not x:
            continue
        src, dst = os.path.join(public, rel), os.path.join(folders[x], rel)
        if rel.endswith(".html"):
            rewrite(rel, x, src, dst)
            os.remove(src)
        else:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            os.replace(src, dst)
    for lang in ["", *langs]:                       # their folders are empty now
        read_dir = os.path.join(public, *([lang] if lang else []), "read")
        for n in os.listdir(read_dir):
            d = os.path.join(read_dir, n)
            if shelf(f"/read/{n}") in hosts and shelf(f"/read/{n}") and os.path.isdir(d):
                for dirpath, _, _ in os.walk(d, topdown=False):
                    os.rmdir(dirpath)

    # 404.html of each shelf first, from the page before its links change, then the pages of the main site
    for s in shelves:
        rewrite("404.html", s.letter, os.path.join(public, "404.html"), os.path.join(s.public, "404.html"))
    top_pages = [rel for rel in before if not at[rel] and rel.endswith(".html")]
    for rel in top_pages:
        rewrite(rel, "", os.path.join(public, rel), os.path.join(public, rel))

    # the files that each shelf shares with the main site: what its pages load, and what those files load
    made = {"read/moved.json", "read/sitemap.xml", "robots.txt", "_redirects",
            *(f"{x}/read/sitemap.xml" for x in langs)}
    for s in shelves:
        todo = [*sorted(loads[s.letter]), "/version.json", "/_headers", "/favicon.svg", "/favicon.ico"]
        done = set()
        while todo:
            path = todo.pop()
            rel = path.lstrip("/")
            dst = os.path.join(s.public, rel)
            if rel in done:
                continue
            done.add(rel)
            if rel not in made and rel in names and not os.path.exists(dst):
                share(os.path.join(folders[at[rel]], rel), dst)
            if rel in names and rel.endswith((".css", ".js")):
                todo += used_by(rel, read(os.path.join(folders[at[rel]], rel)))
    for path in sorted(loads[""]):                  # the pictures of volumes on the pages of the main site
        rel = path.lstrip("/")
        if at.get(rel):
            share(os.path.join(folders[at[rel]], rel), os.path.join(public, BOOKS, rel))

    # the settings of each host: the sitemaps, robots.txt, the map of the 404 page and the rules
    rules = parse_rules(read(os.path.join(public, "_redirects"))) if "_redirects" in names else []
    moved = json.loads(read(os.path.join(public, "read", "moved.json"))) if "read/moved.json" in names else {}
    robots = [ln for ln in read(os.path.join(public, "robots.txt")).splitlines() if not ln.startswith("Sitemap:")]
    maps: dict[str, list[str]] = {s.letter: [] for s in shelves}
    for rel in ["read/sitemap.xml", *(f"{x}/read/sitemap.xml" for x in langs)]:
        if rel not in names:
            continue
        parts = sitemaps(read(os.path.join(public, rel)), rw.owner, hosts, origin)
        for x, text in sorted(parts.items()):
            write(os.path.join(folders[x], rel), text)
            if x:
                maps[x].append(rel)
    if moved:
        os.remove(os.path.join(public, "read", "moved.json"))
    tops = [t for lang in ["", *langs] for t in ([f"/{lang}", f"/{lang}/"] if lang else ["/"])
            if f"{url_of(t[1:] + '/').strip('/')}/index.html".lstrip("/") in names]
    tops += [t for lang in ["", *langs] for p in [f"/{lang}/read" if lang else "/read"]
             for t in (p, p + "/") if f"{p[1:]}/index.html" in names]
    tops += [t for t in ("/map", "/map/") if "map/index.html" in names]
    for s in shelves:
        write(os.path.join(s.public, "robots.txt"),
              "\n".join(robots).rstrip("\n") + "\n\n" + "".join(f"Sitemap: {s.origin}/{m}\n" for m in maps[s.letter]))
        mine = {k: v for k, v in moved.items() if shelf(f"/read/{k}") == s.letter}
        write(os.path.join(s.public, "read", "moved.json"),
              json.dumps(mine, sort_keys=True, separators=(",", ":")) + "\n")
        own = {url_of(rel) for rel in before if at[rel] == s.letter}
        text, s.rules = shelf_rules(s.letter, rules, mine, langs, tops, own, origin, status)
        write(os.path.join(s.public, "_redirects"), text)
        s.marks = marks[s.letter]
    write(os.path.join(public, "_redirects"), main_rules(volumes, hosts, status))

    # the check: nothing is lost, each link has its file, and no rule takes a page or a file away
    after = {x: files_below(d) for x, d in folders.items()}
    have = {x: set(fs) for x, fs in after.items()}
    for rel in before:
        if rel not in have[at[rel]] and rel != "read/moved.json":
            faults.append(f"{rel}: the file was in public/ and is on no site")
    taken = {x: rules_regex(parse_rules(read(os.path.join(d, "_redirects")))) for x, d in folders.items()}
    ruled = rules_regex(rules)
    dead = []           # a link with no page before the split: the site check judges it, so it is no fault here
    for (here, to, path), rel in sorted(links.items()):
        if not served(have[to], path) and not taken[to].fullmatch(path):
            was = path.removeprefix(f"/{BOOKS}")
            (faults if served(names, was) or ruled.fullmatch(was) else dead).append(
                f"{hosts[here]}{url_of(rel)}: a link to {hosts[to]}{path}, which is not there")
    if dead:
        print(f"shelves: {len(dead)} links had no page before the split either, for example {dead[0]}", file=sys.stderr)
    for x, paths in loads.items():
        for path in sorted(paths):
            p = f"/{BOOKS}{path}" if not x and rw.owner(path) else path
            if taken[x].fullmatch(p):
                faults.append(f"{hosts[x]}{p}: a page loads this file, and a rule of _redirects takes its address")
    for x, fs in after.items():
        for rel in fs:
            if rel not in SETTINGS and taken[x].fullmatch(url_of(rel)):
                faults.append(f"{hosts[x]}{url_of(rel)}: a rule of _redirects takes the address of this file")
    for s in shelves:
        moved_here = sum(at[rel] == s.letter for rel in before)
        s.pages = sum(rel.endswith(".html") for rel in before if at[rel] == s.letter)
        s.files = sum(f not in SETTINGS for f in after[s.letter])
        s.copies = s.files - moved_here
    if faults:
        raise Fault(f"{len(faults)} faults in the split of the site:\n  " + "\n  ".join(faults[:20])
                    + (f"\n  and {len(faults) - 20} more" if len(faults) > 20 else ""))
    data = {"host": main_host(cfg), "name": cfg["name"], "build": build, "status": status, "languages": langs,
            "pages_before": pages_before, "files_before": sum(f not in SETTINGS for f in before),
            "pages": len(top_pages), "files": sum(f not in SETTINGS for f in after[""]),
            "shelves": [{k: v for k, v in vars(s).items() if k != "folder"} for s in shelves]}
    write(record_path(site), json.dumps(data, indent=1) + "\n")
    return data, shelves


def served(files: set[str], path: str) -> bool:
    """Whether a host with these files has a page or a file at a URL path (html_handling auto-trailing-slash)."""
    from urllib.parse import unquote
    rel = unquote(path).lstrip("/")
    if not rel or rel.endswith("/"):
        return rel + "index.html" in files
    return rel in files or f"{rel}/index.html" in files or f"{rel}.html" in files


# ---------------------------------------------------------------- before and during the deploy

def pages_below(folder: str) -> int:
    return sum(n.endswith(".html") for _, _, names in os.walk(folder) for n in names)


def check(site: str, most: int = 0) -> list[str]:
    """What stops a deploy of the split site, from the files on the disk, before anything is uploaded: a shelf with no
    settings, a volume left in public/, a site over `most` files, or a number of pages that is not that before the
    split."""
    from .publish import asset_count
    data, shelves = load(site)
    if not data:
        return [f"{site} has no finished split ({FOLDER}/{RECORD})"]
    out = []
    public = os.path.join(site, "public")
    known = {s.letter: s for s in shelves}
    here = sorted(n for n in os.listdir(os.path.join(site, FOLDER)) if os.path.isdir(os.path.join(site, FOLDER, n)))
    out += [f"shelf {x.upper()} is in {RECORD} and has no folder" for x in sorted(set(known) - set(here))]
    left = sorted({shelf("/" + f) for f in files_below(public)} - {""})
    out += [f"public/ still has a volume of shelf {x.upper()}" for x in left]
    first, rest = data["host"].split(".", 1)
    for x in here:
        try:
            cfg = json.loads(read(os.path.join(site, FOLDER, x, "wrangler.jsonc")))
            ok = (x in known and cfg["name"] == known[x].name == f"{data['name']}-{x}" and "main" not in cfg
                  and cfg["routes"] == [{"pattern": f"{first}-{x}.{rest}", "custom_domain": True}])
        except (OSError, ValueError, KeyError):
            ok = False
        if not ok:
            out.append(f"shelf {x.upper()} has no site settings ({FOLDER}/{x}/wrangler.jsonc)")
    sent = {m[1] for a, _, _ in parse_rules(read(os.path.join(public, "_redirects")))
            if (m := re.search(r"/read/([a-z])", a))}
    out += [f"the main site redirects shelf {x.upper()}, which has no site" for x in sorted(sent - set(known))]
    pages = pages_below(public) + sum(pages_below(s.public) - 1 for s in shelves if s.letter in here)      # 404.html
    if pages != data["pages_before"]:
        out.append(f"the site had {data['pages_before']} pages before the split and has {pages} after it")
    for name, folder in [(data["name"], public)] + [(s.name, s.public) for s in shelves]:
        n = asset_count(folder)
        if most and n > most:
            out.append(f"the site {name} has {n} static files, over the most that a deploy takes ({most})")
    return out


def table(data: dict, shelves: list[Shelf]) -> str:
    """The numbers of the split, one line for each site."""
    out = [f"shelves: {data['pages_before']} pages and {data['files_before']} files before the split",
           f"  {data['host']}: {data['pages']} pages, {data['files']} files"]
    out += [f"  {s.host}: {len(s.volumes)} volumes, {s.pages} pages, {s.files} files ({s.copies} shared or made for "
            f"it), {s.rules} static rules" for s in shelves]
    return "\n".join(out)


def wait_live(origin: str, build: str, tries: int = 120, wait: float = 5.0, get=None, sleep=time.sleep) -> str:
    """Wait until a host serves this build; "" when it does, else what it gives. A host that the deploy made for the
    first time needs some minutes for its name and its certificate."""
    from . import publish
    get = get or publish.http
    got = ""
    for i in range(tries):
        r = get(f"{origin}/version.json?t={int(time.time())}")
        try:
            live = json.loads(r.body).get("build", "") if r.status == 200 else ""
        except (ValueError, AttributeError):
            live = ""
        if live == build:
            return ""
        got = f"{origin}/version.json: status {r.status} {r.error or 'build ' + (live or 'unknown')}".rstrip()
        if i < tries - 1:
            sleep(wait)
    return got


def deploy(site: str, dry_run: bool = False, before_main=None, tries: int = 120, wait: float = 5.0) -> list[str]:
    """Deploy each shelf, wait until each one serves the build, and then deploy the main site, so that no redirect
    points to a host that does not answer. A shelf that fails stops the run, and the main site keeps its version. With
    `before_main`, what it finds on the live shelves stops the main site too. Give back what failed."""
    from . import website
    data, shelves = load(site)
    for s in shelves:
        print(f"shelves: deploy {s.name} to {s.host}: {s.files} files", file=sys.stderr)
        if website.deploy(s.folder, no_build=True, dry_run=dry_run) != 0:
            return [f"wrangler failed for {s.host}; the main site keeps its version"]
    if not dry_run:
        for s in shelves:
            if why := wait_live(s.origin, data["build"], tries, wait):
                return [f"{why}, not {data['build']}; the main site keeps its version"]
        problems = before_main(shelves) if before_main else []
        if problems:
            return [f"{p}; the main site keeps its version" for p in problems]
    if website.deploy(site, no_build=True, dry_run=dry_run) != 0:
        return [f"wrangler failed for {data['host']}"]
    return []


def verify(s: Shelf, data: dict, tries: int = 18, wait: float = 5.0, get=None, sleep=time.sleep) -> list[str]:
    """Check a live shelf as publish.verify() checks the site: the build, its marked pages, its policy, an old address
    of a summary, and an old address of a section with no rule."""
    from . import publish
    english = [p for p in s.marks if p.startswith("/read/")]
    return publish.verify(s.origin, data["build"], s.marks, tries=tries, wait=wait, get=get, sleep=sleep, home=False,
                          moved=publish.moved_page(english), relocated=publish.relocated_page(s.public))


def verify_redirects(base: str, shelves: list[Shelf], status: int, tries: int = 18, wait: float = 5.0, get=None,
                     sleep=time.sleep) -> list[str]:
    """Check on the live main site that the old address of a page of each shelf goes to the host of the shelf."""
    from . import publish
    get = get or publish.http
    out = []
    for s in shelves:
        path = s.marks[-1] if s.marks else f"/read/{s.volumes[0]}/"
        want = (status, s.origin + path)
        for i in range(tries):
            r = get(base + path, follow=False)
            got = (r.status, r.headers.get("location", ""))
            if got == want:
                break
            if i < tries - 1:
                sleep(wait)
        if got == want:
            print(f"verify: {base}{path}: {status} to {want[1]}", file=sys.stderr)
        else:
            out.append(f"{base}{path}: status {got[0]} {got[1] or r.error}, not {status} to {want[1]}")
            print(f"verify: problem: {out[-1]}", file=sys.stderr)
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] != "split":
        print("usage: python -m mhb.shelves split <checkout of tamnd/math3>", file=sys.stderr)
        return 2
    try:
        data, shelves = split(os.path.abspath(argv[1]))
    except Fault as e:
        print(f"mhb: {e}", file=sys.stderr)
        return 1
    print(table(data, shelves), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
