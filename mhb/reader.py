"""mhb site pages: the web reader. Each volume with written chapters becomes a set of HTML pages for the site.

    mhb site pages [--site DIR] [--out DIR] [--volume all] [--split auto|section|chapter] [--downloads auto|yes|no]

The pages use the same Markdown as the PDF and the EPUB (book.py and md.py: the numbers, the cross references, the
concepts and the macros of the notation registry), so the three outputs agree. Pandoc with filters/site.lua turns the
Markdown of a volume into one HTML text with a marker in front of each chapter, section and appendix; this module
cuts it into pages, puts each solution, hint and answer in a <details> element after its exercise or check, points
each link at the page of its target, copies the figures, and fills the page template of the site
(shell/layout/page.html). The math stays as <span class="tex"> and <div class="tex-d"> for the KaTeX step of the
site build.

The pages, under <out>/ (default <site>/site/read/):

    index.html                       the volumes with written chapters
    <code>/index.html                a volume: its contents and the links to its PDF and EPUB
    <code>/<chapter>/index.html      a chapter: its opening text and its sections (or the whole chapter)
    <code>/<chapter>/<section>/      a section; exercises/ for the exercises of the chapter (the notes and the
                                     summary are at the end of the chapter page, #notes and #summary); the
                                     sections that come after it on its page when they fit (MHB_JOIN_KB), each
                                     at its anchor (the old URL of each goes there: redirects(), moved_map())
    <code>/<front or back file>/     the front and back matter; the files of GUIDE (how to use the book, the test
                                     "Are you ready?", its answers, where next) are on the page of the first of them
    <code>/notation/                 the appendices Notation and Index (#index); <code>/index/ when the two
                                     are too large for one page (JOIN_MOST)
    <code>/figs/<name>.svg           the figures, with the hue of the shelf in the blue of the site (a raster
                                     figure is <name>.png, with its own colours)
    <code>/cover.svg                 the picture of the cover (mhb/cover.py); the page sets the type over it
                                     (a translated reader links the English picture when it is the same)
    covers-<hash>.css                the cloth colour of each shelf, for the covers and the shelf of the home page
                                     (all the volumes of the series), and one for the pages of each volume
    build.js                         puts the commit and the date of the build (from /version.json) in the footer
    volumes.json                     for the home page: each volume, its URL, cover and written chapters, and the
                                     volumes of the series not started yet ("next")
    sitemap.xml                      each page of the reader, for search engines (build.sh names it in robots.txt)
    moved.json                       (English only, by mhb site pages) the map of the 404 page of the site for the
                                     old URLs of the sections on the page of another section (moved_map())

A chapter goes on one page when its sections are short (--split auto, under 600 words on average), else its
sections and its exercises go on pages of up to MHB_JOIN_KB kilobytes each after KaTeX (join_most()), in the order
of reading, and its opening has a page of its own.
"""

from __future__ import annotations

import concurrent.futures
import dataclasses
import datetime
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import threading
import urllib.parse
import urllib.request
from collections.abc import Callable

from . import catalogue, codestyle
from . import cover as covers
from .content import Chapter, Volume
from .md import label_id
from .paths import asset
from .textmath import tex_text
from .util import shelf_hue

SITE_URL = "https://math3.tamnd.com"
RELEASE_URL = "https://github.com/tamnd/math3-handbook/releases/latest/download/"
SOURCE_URL = "https://github.com/tamnd/math3-handbook/blob/main/"
REPO_URL = "https://github.com/tamnd/math3-handbook"
BUILD_JS = "build.js"
# The commit and the date of the build in the footer of each page of the reader. The page has the text of
# site.built in data-built, with {commit} and {date}; this script fills them from /version.json. With no script,
# or no /version.json, the footer keeps the short text of site.built_from.
BUILD_SCRIPT = """// made by mhb/reader.py of tamnd/math3-agent: the commit and the date of the build in the footer
(function () {
  "use strict";
  var el = document.querySelector("[data-built]");
  if (!el || !window.fetch) return;
  fetch("/version.json", {cache: "no-cache"}).then(function (r) {
    return r.ok ? r.json() : null;
  }).then(function (v) {
    var sha = v && typeof v.handbook === "string" ? v.handbook : "";
    if (!/^[0-9a-f]{7,40}$/.test(sha)) return;
    var date = typeof v.built === "string" ? v.built.slice(0, 10) : "";
    var parts = el.getAttribute("data-built").split(/(\\{commit\\}|\\{date\\})/);
    el.textContent = "";
    parts.forEach(function (p) {
      if (p === "{commit}") {
        var a = document.createElement("a");
        a.href = "https://github.com/tamnd/math3-handbook/tree/" + sha;
        a.textContent = sha.slice(0, 7);
        el.appendChild(a);
      } else {
        el.appendChild(document.createTextNode(p === "{date}" ? date : p));
      }
    });
  }).catch(function () {});
})();
"""
NAV_JS = "nav.js"
# The pages of a chapter with no new request: site/pack.py puts the pages of a chapter into one pack, and this script
# shows the page of a link in the same chapter from that pack. See site/pack.py and site/worker.js.
NAV_SCRIPT = r"""// made by mhb/reader.py of tamnd/math3-agent: the pages of a chapter with no new request. A page that
// the Worker gives from the pack of its chapter (site/pack.py) has <meta name="mhb-pack">. When the browser is idle,
// this script loads that pack (one static file), and a link to a page of the same chapter then shows that page from
// the pack: the same bytes as the page at its URL. Any other link, and any fault, loads the page as usual.
(function () {
  "use strict";
  var meta = document.querySelector('meta[name="mhb-pack"]');
  if (!meta || !window.fetch || !window.DOMParser || !window.TextDecoder || !window.URL || !history.pushState) return;
  var net = navigator.connection;
  if (net && (net.saveData || /(^|-)2g$/.test(net.effectiveType || ""))) return;
  var packUrl = new URL(meta.getAttribute("content"), location.href);
  var base = packUrl.pathname.replace(/[^/]*$/, "");
  var pack = null;      // {key: {bytes, start, e}} of the pages loaded so far
  var here = location.pathname;

  // one file of the pack: its head, and its pages into `pack`
  function part(href) {
    return fetch(href).then(function (r) {
      if (!r.ok) throw new Error("pack " + r.status);
      return r.arrayBuffer();
    }).then(function (buf) {
      var bytes = new Uint8Array(buf);
      var nl = bytes.indexOf(10);
      var line = new TextDecoder().decode(bytes.subarray(0, nl));
      var m = /^MHBPACK 1 (\d+)$/.exec(line);
      if (!m) throw new Error("not a pack");
      var n = +m[1];
      var head = JSON.parse(new TextDecoder().decode(bytes.subarray(nl + 1, nl + 1 + n)));
      var pages = head.pages || {};
      pack = pack || {};
      for (var k in pages) {
        if (Object.prototype.hasOwnProperty.call(pages, k)) pack[k] = {bytes: bytes, start: nl + 1 + n, e: pages[k]};
      }
      return head;
    });
  }

  // pack.txt, then the other parts of a large chapter (pack-2.txt, ...), each one file
  function load() {
    part(packUrl.href).then(function (head) {
      var files = {};
      for (var k in head.parts || {}) {
        var f = head.parts[k];
        if (/^pack-\d+\.txt$/.test(f)) files[f] = 1;
      }
      Object.keys(files).forEach(function (f) {
        part(new URL(f, packUrl.href).href).catch(function () {});
      });
    }).catch(function () { pack = null; });
  }

  // the key of a URL in the pack ("" for the chapter, else the folder of the section), or null
  function key(url) {
    if (url.origin !== location.origin || url.pathname.indexOf(base) !== 0) return null;
    var rest = url.pathname.slice(base.length);
    if (rest === "") return "";
    var m = /^([^/]+)\/$/.exec(rest);
    return m ? decodeURIComponent(m[1]) : null;
  }

  function page(k) {
    if (!pack || !Object.prototype.hasOwnProperty.call(pack, k)) return null;
    var p = pack[k], e = p.e;
    if (e[3]) return null;
    var at = p.start + e[0];
    return new DOMParser().parseFromString(new TextDecoder().decode(p.bytes.subarray(at, at + e[1])), "text/html");
  }

  // the files of the site that a page loads: a page that loads others is loaded as a whole page
  function loads(doc) {
    var out = [];
    doc.querySelectorAll('link[rel="stylesheet"], script').forEach(function (el) {
      var src = el.getAttribute("href") || el.getAttribute("src");
      if (src === null) out.push("inline " + el.textContent);
      else if (src.charAt(0) === "/" && src.charAt(1) !== "/" && src.indexOf("/cdn-cgi/") !== 0) out.push(src);
    });
    return out.join("\n");
  }

  function same(sel, doc) {
    return document.querySelectorAll(sel).length === doc.querySelectorAll(sel).length;
  }

  var PARTS = [".masthead-in > .wordmark", ".masthead-in > nav", "body > .wrap.page"];

  // the page k of the pack, when it can take the place of this one; else null (the browser loads it)
  function ready(k) {
    var doc;
    try {
      doc = page(k);
    } catch (e) {
      return null;
    }
    if (!doc || loads(doc) !== loads(document) || !doc.querySelector("body > .wrap.page")) return null;
    var old = document.querySelector("[data-built]"), neu = doc.querySelector("[data-built]");
    if ((old && old.getAttribute("data-built")) !== (neu && neu.getAttribute("data-built"))) return null;
    for (var i = 0; i < PARTS.length; i++) if (!same(PARTS[i], doc)) return null;
    return doc;
  }

  function setHead(doc) {
    document.title = doc.title;
    var a = document.querySelector('meta[name="description"]'), b = doc.querySelector('meta[name="description"]');
    if (a && b) a.setAttribute("content", b.getAttribute("content"));
    var canon = document.querySelector('link[rel="canonical"]'), nc = doc.querySelector('link[rel="canonical"]');
    if (canon && nc) canon.setAttribute("href", nc.getAttribute("href"));
    document.querySelectorAll('link[rel="alternate"][hreflang], meta[name="math3-build"]').forEach(function (el) {
      el.remove();
    });
    var at = canon && canon.parentNode === document.head ? canon : null;
    doc.querySelectorAll('link[rel="alternate"][hreflang], meta[name="math3-build"]').forEach(function (el) {
      var copy = document.importNode(el, true);
      if (at) at.after(copy);
      else document.head.appendChild(copy);
      if (at) at = copy;
    });
    var lang = doc.documentElement.getAttribute("lang");
    if (lang) document.documentElement.setAttribute("lang", lang);
  }

  // put the parts of doc in place of the parts of this page
  function show(doc, k) {
    setHead(doc);
    PARTS.forEach(function (sel) {
      var olds = document.querySelectorAll(sel), news = doc.querySelectorAll(sel);
      for (var i = 0; i < olds.length; i++) olds[i].replaceWith(document.adoptNode(news[i]));
    });
    document.body.className = doc.body.className;
    var main = document.getElementById("main");
    if (main) {
      if (!main.hasAttribute("tabindex")) main.setAttribute("tabindex", "-1");
      main.style.outline = "none";          // the focus is for screen readers, not a ring around the page
      main.focus({preventScroll: true});
    }
    here = location.pathname;
    document.dispatchEvent(new CustomEvent("mhb:page", {detail: {key: k}}));
  }

  // as a new page does: a jump, not the smooth scroll of the CSS
  function goTo(hash, y) {
    var id = hash ? decodeURIComponent(hash.slice(1)) : "";
    var target = id && document.getElementById(id);
    if (target) target.scrollIntoView({behavior: "instant"});
    else window.scrollTo({top: y || 0, left: 0, behavior: "instant"});
  }

  function remember() {
    var state = history.state && typeof history.state === "object" ? history.state : {};
    var copy = {};
    for (var p in state) copy[p] = state[p];
    copy.mhbY = window.scrollY;
    try { history.replaceState(copy, ""); } catch (e) { /* the state is not kept: the scroll starts at the top */ }
  }

  document.addEventListener("click", function (ev) {
    if (ev.defaultPrevented || ev.button !== 0 || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
    var a = ev.target.closest && ev.target.closest("a[href]");
    if (!a || (a.target && a.target !== "_self") || a.hasAttribute("download")) return;
    var url = new URL(a.href, location.href);
    if (url.pathname === location.pathname && url.search === location.search) return;   // a place on this page
    var k = key(url);
    if (k === null || url.search || !pack) return;
    var doc = ready(k);
    if (!doc) return;                          // the browser loads the page
    ev.preventDefault();
    remember();
    history.pushState({mhbY: 0}, "", url.href);
    show(doc, k);
    goTo(url.hash, 0);
  });

  window.addEventListener("popstate", function (ev) {
    if (location.pathname === here) return;    // a place on the same page
    var k = key(new URL(location.href));
    var doc = k === null ? null : ready(k);
    if (!doc) {
      location.reload();
      return;
    }
    show(doc, k);
    var y = ev.state && ev.state.mhbY;
    goTo(y ? "" : location.hash, y);
  });

  window.addEventListener("pagehide", remember);
  if (window.requestIdleCallback) requestIdleCallback(load, {timeout: 4000});
  else setTimeout(load, 1500);
})();
"""
BLUE = (0x1F, 0x4E, 0x8A)
SHORT = 600     # the mean words of a section under which --split auto puts the chapter on one page
NEXT = 12       # the spines of the volumes that come next, on the home page

LEAN_KEYWORDS = ("theorem", "lemma", "def", "example", "instance", "structure", "class", "inductive", "where",
                 "fun", "by", "have", "show", "let", "in", "if", "then", "else", "match", "with", "do", "at",
                 "open", "namespace", "section", "end", "variable", "noncomputable", "abbrev", "calc", "from",
                 "import", "universe")


@dataclasses.dataclass
class Part:
    """A piece of the volume that starts at a heading: the chapter opening, a section, a part, a front or back file,
    an appendix."""
    ident: str
    kind: str              # front, chapter, section, part, works, answers, back, solutions, notation, index
    slug: str
    chapter: Chapter | None = None
    source: str = ""       # the Markdown file, relative to the root of the handbook
    html: str = ""
    draft: bool = False    # in a translated book: the file is a translation that no reviewer has read
    english: bool = False  # in a translated book: the file is not translated, so it is in English
    stale: bool = False    # in a translated book: the English file has changed since the translation (stale())


@dataclasses.dataclass
class Page:
    url: str
    kind: str
    parts: list[Part]
    chapter: Chapter | None = None
    title_html: str = ""
    title_text: str = ""
    long_html: str = ""           # the title with its chapter, for a part such as Exercises
    long_text: str = ""
    html: str = ""
    source: str = ""
    split: bool = False           # the opening page of a chapter that has a page for each section
    joined: bool = False          # a page of the sections (and the exercises) of a chapter with more than one of them


@dataclasses.dataclass
class Web:
    """The pages of one volume."""
    volume: Volume
    url: str
    pages: list[Page]
    figures: list[str]
    titles: dict[str, str]        # the HTML title of each chapter by its number
    splits: dict[int, bool] = dataclasses.field(default_factory=dict)   # a chapter on one page, by its number
    shared: list[str] = dataclasses.field(default_factory=list)   # the figures that link the English file
    inline: list[str] = dataclasses.field(default_factory=list)   # the figures that are <svg> in the page
    # the contents of the volume in the order of reading: a page, or (part, page) for a part on the page of another
    rows: list = dataclasses.field(default_factory=list)
    moved: list[tuple[str, str]] = dataclasses.field(default_factory=list)   # (old URL, new URL) of each such part
    joined: dict[str, bool] = dataclasses.field(default_factory=dict)   # the choice for each group of joint()
    # the sections of a chapter on each of its pages, by the number of the chapter: the slugs of each page, as in
    # [["even-and-odd", "sums"], ["exercises"]]
    pieces: dict[int, list[list[str]]] = dataclasses.field(default_factory=dict)
    relocated: list[tuple[str, str]] = dataclasses.field(default_factory=list)   # (old URL, new URL) of each section
                                                                                # after the first on its page


@dataclasses.dataclass
class Alt:
    """A language of the site: its tag, its own name, the path of its reader and of its home page, and the volumes
    its reader has (None for all)."""
    lang: str
    name: str
    prefix: str
    home: str
    codes: set[str] | None = None


class Fault(Exception):
    pass


# ------------------------------------------------------------------ the plan of a volume
def draft(f) -> bool:
    """A translated file that no reviewer has read."""
    return f is not None and bool(f.source) and not str(f.fm.get("reviewed_by") or "").strip()


def english(f) -> bool:
    return f is not None and bool(getattr(f, "fallback", False))


def stale(f, root: str) -> bool:
    """A translated file whose English file has changed since the translator read it (its source_hash is not the hash
    of the English file now): a stale file, or a draft that is behind. The page shows the older text."""
    from .translation import behind

    if f is None or not f.source or not root:
        return False
    try:
        with open(os.path.join(root, f.source), "rb") as g:
            return behind(g.read(), f.fm)
    except OSError:
        return False


def plan(v: Volume, root: str = "") -> list[Part]:
    """The parts of a volume in the order of the book. With `root`, the root of the handbook, a translated part knows
    whether its English file changed since (stale())."""
    def marks(f) -> dict:
        return {"draft": draft(f), "english": english(f), "stale": stale(f, root)}

    out = []
    for f in v.front:
        out.append(Part(label_id(f"sec:{f.slug}"), "front", f.slug, source=f.rel, **marks(f)))
    for ch in v.chapters:
        n = str(ch.num)
        out.append(Part(label_id(ch.label), "chapter", ch.slug, ch, ch.index.rel if ch.index else ch.yaml_rel,
                        **marks(ch.index)))
        for f in ch.sections:
            out.append(Part(label_id(f"sec:{f.slug}"), "section", f.slug, ch, f.rel, **marks(f)))
        for name in ("notes", "summary", "exercises"):
            f = getattr(ch, name)
            if f is not None:
                out.append(Part(f"{name}-{n}", "part", name, ch, f.rel, **marks(f)))
        out.append(Part(f"answers-{n.lower()}", "answers", "", ch))
        out.append(Part(f"works-{n}", "works", "", ch))
    for f in v.back:
        out.append(Part(label_id(f"sec:{f.slug}"), "back", f.slug, source=f.rel, **marks(f)))
    out += [Part("solutions", "solutions", ""), Part("notation", "notation", "notation"),
            Part("index", "index", "index")]
    return out


def mark(md: str, parts: list[Part]) -> tuple[str, list[Part]]:
    """Put a marker in front of the heading of each part; drop the parts the Markdown does not have."""
    lines = md.split("\n")
    at = {}
    rx = re.compile(r"^#{1,2} .*\{#([^\s}]+)[\s}]")
    for i, ln in enumerate(lines):
        m = rx.match(ln)
        if m:
            at.setdefault(m.group(1), i)
    have = [p for p in parts if p.ident in at]
    for p in have:
        i = at[p.ident]
        lines[i] = f"\n<!-- mhb-page {p.ident} -->\n\n{lines[i]}"
    return "\n".join(lines), have


def blocks_md(conv, expand) -> str:
    """The solutions, the hints and the answers, each between two markers, for the end of the Markdown."""
    out = []
    for b in conv.solutions + conv.answers:
        out.append(f"\n<!-- mhb-block {b.anchor} -->\n\n{expand(b.text.strip())}\n\n<!-- /mhb-block -->\n")
    return "\n".join(out)


PANDOC_RUNS = {"run": 0, "reused": 0}     # the count of this process, for the summary of a publish
_RUNS_LOCK = threading.Lock()


def pandoc_store() -> str:
    """The HTML that pandoc gave for each Markdown, which all the clones on the computer share: $MHB_PANDOC_DIR,
    else $XDG_CACHE_HOME/mhb/pandoc, else ~/.cache/mhb/pandoc. The check (P001) and the site use it. In a run of
    `mhb publish`, a new file replaces the older ones of its volume (replace_html)."""
    if os.environ.get("MHB_PANDOC_DIR"):
        return os.environ["MHB_PANDOC_DIR"]
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "mhb", "pandoc")


_PANDOC_VERSION: list[str] = []


def pandoc_version() -> str:
    if not _PANDOC_VERSION:
        r = subprocess.run(["pandoc", "--version"], capture_output=True, text=True)
        _PANDOC_VERSION.append(r.stdout.split("\n", 1)[0])
    return _PANDOC_VERSION[0]


def pandoc(md: str) -> str:
    """The HTML of the Markdown of a volume. The key of the store is the Markdown, the filter, the theme of the code
    and the version of pandoc, so an unchanged volume does not run pandoc again (it takes most of the time of the
    reader)."""
    lua = asset("filters", "site.lua")
    h = hashlib.sha256(pandoc_version().encode() + b"\0")
    for f in (codestyle.theme(), lua):
        h.update(open(f, "rb").read() + b"\0")
    h.update(md.encode())
    path = os.path.join(pandoc_store(), h.hexdigest()[:2], h.hexdigest()[2:40] + ".html")
    if os.path.isfile(path):
        os.utime(path)          # in use: the pruning keeps it
        with _RUNS_LOCK:
            PANDOC_RUNS["reused"] += 1
        return open(path, encoding="utf-8").read()
    cmd = ["pandoc", "-f", "markdown-auto_identifiers-raw_tex", "-t", "html5", "--wrap=none",
           "--syntax-highlighting=" + codestyle.theme(), "--lua-filter", lua]
    r = subprocess.run(cmd, input=md, capture_output=True, text=True)
    if r.returncode != 0:
        raise Fault(f"pandoc failed: {r.stderr.strip()[:2000]}")
    with _RUNS_LOCK:
        PANDOC_RUNS["run"] += 1
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = f"{path}.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(r.stdout)
        os.replace(tmp, path)
    except OSError:
        pass                    # a full disk: the next run runs pandoc again
    else:
        replace_html(path, r.stdout)
    return r.stdout


_FIRST_PAGE = re.compile(r"<!-- mhb-page (\S+) -->\s*<h(\d)[^>]*>(.*?)</h\2>", re.S)
_HTML_NAMES: dict[str, str] = {}        # a file of pandoc_store(): html_name() of it, read once in a process
_HTML_LOCK = threading.Lock()


def html_name(text: str) -> str:
    """The volume and the language of the HTML of a volume: the id of its first page and the text of the heading of
    that page (the same in each version of the volume, and another one in each language); "" when the HTML does not
    start with a page."""
    m = _FIRST_PAGE.match(text)
    return f"{m.group(1)}\0{m.group(3)}" if m else ""


def replace_html(path: str, text: str) -> int:
    """In a run of `mhb publish` ($MHB_REPLACE_SINCE, replace.replace_since): remove the older HTML of the same
    volume and language as the new file `path`, which no one used since the start of the run. A build of all the
    pages then needs about no more space than the HTML it replaces. Give back the bytes freed."""
    from .replace import replace_since
    since = replace_since()
    name = html_name(text[:8192]) if since is not None else ""
    if not name:
        return 0
    store, freed = pandoc_store(), 0
    with _HTML_LOCK:
        for top, _, files in os.walk(store):
            for f in files:
                p = os.path.join(top, f)
                if p == path or not re.fullmatch(r"[0-9a-f]{38}\.html", f):
                    continue
                if p not in _HTML_NAMES:
                    try:
                        with open(p, encoding="utf-8", errors="replace") as fh:
                            _HTML_NAMES[p] = html_name(fh.read(8192))
                    except OSError:
                        continue
                try:
                    if _HTML_NAMES[p] != name or os.path.getmtime(p) >= since:     # this run uses it
                        continue
                    n = os.path.getsize(p)
                    os.remove(p)
                except OSError:
                    continue
                freed += n
                del _HTML_NAMES[p]
    return freed


def split(text: str, parts: list[Part]) -> dict[str, str]:
    """The HTML of the blocks by anchor; the HTML of the parts goes into each Part."""
    blocks = {}

    def take(m: re.Match) -> str:
        blocks[m.group(1)] = m.group(2).strip()
        return ""

    text = re.sub(r"<!-- mhb-block (\S+) -->(.*?)<!-- /mhb-block -->", take, text, flags=re.S)
    pieces = re.split(r"<!-- mhb-page (\S+) -->", text)
    got = {pieces[i]: pieces[i + 1].strip() for i in range(1, len(pieces) - 1, 2)}
    for p in parts:
        p.html = got.get(p.ident, "")
    return blocks


# ------------------------------------------------------------------ the HTML of a page
def heading(part: Part) -> tuple[str, str]:
    """The HTML and the plain text of the title of a part, from its first heading."""
    m = re.search(r"<h[12][^>]*>(.*?)</h[12]>", part.html, re.S)
    inner = m.group(1).strip() if m else part.slug
    return inner, plain(inner)


_HEADING = re.compile(r"<h[1-6][^>]*>(.*?)</h[1-6]>", re.S)
_KEPT = re.compile(r"\{#[A-Za-z]")


def kept_attributes(code: str, parts: list[Part]) -> list[str]:
    """A heading that prints its attributes, as `C*-algebras {#sec-x num="11.5"}`: pandoc did not read it as a heading
    with attributes, so the page and the menu show the braces and the section has no anchor (math3-agent#94)."""
    out = []
    for x in parts:
        for m in _HEADING.finditer(x.html):
            t = plain(m.group(1))
            if _KEPT.search(t):
                out.append(f"{code}: the heading {t[:120]!r} of {x.source} prints its attributes")
    return out


_FIGCAPTION = re.compile(r'<figure id="([^"]*)"[^>]*>.*?<figcaption>(.*?)</figcaption>', re.S)


def empty_captions(code: str, parts: list[Part]) -> list[str]:
    """A figure whose caption has no text after its number. Up to mhb 0.2.50 each caption that starts with "(a) " had
    none: pandoc reads it as an ordered list, and filters/site.lua took only a paragraph."""
    out = []
    for x in parts:
        for m in _FIGCAPTION.finditer(x.html):
            if not plain(re.sub(r'<span class="fig-n">.*?</span>', "", m.group(2), flags=re.S)):
                out.append(f"{code}: the figure {m.group(1)} of {x.source} has an empty caption")
    return out


_EMPTY_ITEM = re.compile(r"<li>\s*</li>")


def empty_items(code: str, parts: list[Part]) -> list[str]:
    """A list item that prints empty. Up to mhb 0.2.52 an item whose text starts with a citation and a colon, as
    "- [@marker2002, Section 3.1]: quantifier elimination", was one: pandoc read it as a link reference definition
    (S018). One fault for each file, with the number of its empty items."""
    out = []
    for x in parts:
        n = len(_EMPTY_ITEM.findall(x.html))
        if n:
            out.append(f"{code}: {n} list item{'s' if n > 1 else ''} of {x.source} print{'' if n > 1 else 's'} empty")
    return out


_RAW_CONCEPT = re.compile(r"\[\[[^\[\]<>|\n]*(?:\||\]\])")
_VERBATIM_HTML = re.compile(r"<(pre|code|svg|script|style)\b[^>]*>.*?</\1>", re.S)
# A tag with no attributes: the alt of a picture, as "[[a, b]] above and [[a], [b]] below" of F6, is no text of a page
_NO_ATTRS = re.compile(r"""<(/?\w+)(?:[^>"']|"[^"]*"|'[^']*')*>""")


def raw_concepts(code: str, parts: list[Part]) -> list[str]:
    """A concept reference that prints as it was written, [[id]], [[id>]], [[id|text]] or [[an id with spaces]]: the
    converter did not read it (C003 of the converter finds the text). Up to mhb 0.2.53 a term in bold inside one, as
    [[derandomization|**Derandomization**]], was one: the anchor of the index went inside it. Code, inline and
    displayed, math (<span class="tex">, <div class="tex-d">), inline SVG and the attributes of the tags, as the alt of
    a picture, are left out, so [[x]] there is no fault. One fault for each file, with the number of its references."""
    out = []
    for x in parts:
        if "[[" not in x.html:
            continue
        t = _TEX_DISPLAY.sub("", _TEX_INLINE.sub("", _VERBATIM_HTML.sub("", x.html)))
        n = len(_RAW_CONCEPT.findall(_NO_ATTRS.sub(r"<\1>", t)))
        if n:
            out.append(f"{code}: {n} concept reference{'s' if n > 1 else ''} of {x.source} print{'' if n > 1 else 's'} "
                       "as written, with [[ ]]")
    return out


_RAW_MARK = re.compile(r"\{#|\[\[|\]\]|^[ \t]*:::", re.M)
_CITED = re.compile(r"\[<a\b[^>]*>.*?</a>\]", re.S)      # a citation in its brackets, [<a href="#ref-x">Euclid</a>]


def raw_markup(code: str, parts: list[Part]) -> list[str]:
    """Markup of the format left in the text of a page: a {#...} (as {#eq:nsqz-K} after $$, a label with a capital,
    which G16 printed in v0.1.74), [[ or ]] that is no concept reference of raw_concepts, or a ::: at the start of a
    line. The converter did not read it, for a cause that S004 knows or for one that nobody thought of. Code, math and
    inline SVG are left out, as in raw_concepts, and so are the tags with their attributes; a citation in brackets,
    [[@x]], is no fault. A heading that prints its attributes is left to kept_attributes, so it gives one fault, not
    two. One fault for each file, with the marks and their number."""
    out = []
    for x in parts:
        if "{#" not in x.html and "[[" not in x.html and "]]" not in x.html and ":::" not in x.html:
            continue
        t = _HEADING.sub(lambda m: "" if _KEPT.search(plain(m.group(1))) else m.group(0), x.html)
        t = _TEX_DISPLAY.sub("", _TEX_INLINE.sub("", _VERBATIM_HTML.sub("", t)))
        t = _CITED.sub("cited", _RAW_CONCEPT.sub(" ", t))
        t = html.unescape(re.sub(r"<[^>]+>", "\n", _NO_ATTRS.sub("\n", t)))
        marks = [m.group(0).strip() for m in _RAW_MARK.finditer(t)]
        if marks:
            kinds = ", ".join(f"{k} ({marks.count(k)})" for k in dict.fromkeys(marks))
            out.append(f"{code}: {x.source} prints markup as written: {kinds}")
    return out


def plain(s: str) -> str:
    """Text of an HTML title, with the TeX of the math made readable: \\mathbb{R}^n gives R^n."""
    s = re.sub(r'<span class="num">(.*?)</span>', r"\1", s)
    s = re.sub(r'<span class="tex">(.*?)</span>', lambda m: tex_text(html.unescape(m.group(1))), s, flags=re.S)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def describe(text: str) -> str:
    """The alternative text of each figure whose record has no alt (filters/site.lua leaves it empty): its caption
    without the number, with the formulas as plain text. An alt of the record or of a sidecar stays."""
    def one(m: re.Match) -> str:
        cap = re.sub(r'<span class="fig-n">.*?</span>', "", m.group(3), flags=re.S)
        return f"{m.group(1)}{html.escape(plain(cap))}{m.group(2)}{m.group(3)}"
    return re.sub(r'(<img [^>]*data-fig="[^"]+" alt=")("[^>]*>\s*<figcaption>)(.*?)(?=</figcaption>)', one, text,
                  flags=re.S)


def shift(text: str, by: int) -> str:
    """Raise each heading by `by` levels: on a section page the h2 of the section is the h1 of the page."""
    if by <= 0:
        return text
    return re.sub(r"<(/?)h([1-6])\b", lambda m: f"<{m.group(1)}h{max(1, int(m.group(2)) - by)}", text)


def deeper(text: str) -> str:
    """Lower each heading by one level (an h6 stays an h6): a file that is a section of a page of several files."""
    return re.sub(r"<(/?)h([1-6])\b", lambda m: f"<{m.group(1)}h{min(6, int(m.group(2)) + 1)}", text)


def levels(text: str) -> str:
    """No heading skips a level: a ### of a file right under its section heading becomes the next level."""
    last = 0

    def one(m: re.Match) -> str:
        nonlocal last
        n = int(m.group(2))
        if m.group(1) == "":
            n = min(n, last + 1)
            last = n
            one.open.append(n)
            return f"<h{n}"
        return f"</h{one.open.pop() if one.open else n}"
    one.open = []
    return re.sub(r"<(/?)h([1-6])\b", one, text)


def anchors(text: str) -> str:
    """An anchor that is the only thing in a paragraph (the label of a display) needs no paragraph of its own."""
    return re.sub(r'<p><span id="([^"]+)"></span></p>', r'<span id="\1" class="anchor"></span>', text)


def details(blocks: dict[str, str], s) -> callable:
    """The hint, the solution or the answer of the block before a marker, in <details> elements."""
    def put(m: re.Match) -> str:
        ident = m.group(1)
        out = []
        for kind, anchor in (("hint", f"hint-{ident}"), ("solution", f"sol-{ident}"), ("answer", f"ans-{ident}")):
            body = blocks.get(anchor)
            if body is None:
                continue
            cls = {"solution": "sol", "hint": "hint", "answer": "ans"}[kind]
            out.append(f'<details class="{cls}" id="{anchor}">\n<summary>{s(f"kind.{kind}")}</summary>\n{body}\n'
                       "</details>")
        return "\n".join(out)
    return put


def lean(text: str) -> str:
    """Colour the keywords and the attributes of the Lean code."""
    def code(m: re.Match) -> str:
        body = m.group(2)
        body = re.sub(r"(@\[[^\]\n]*\])", r'<span class="tok-a">\1</span>', body)
        body = re.sub(r"(?<![\w.])(" + "|".join(LEAN_KEYWORDS) + r")(?![\w.'])", r'<span class="tok-k">\1</span>', body)
        return m.group(1) + body + "</code></pre>"
    return re.sub(r'(<pre class="lean"><code>)(.*?)</code></pre>', code, text, flags=re.S)


def stars(text: str) -> str:
    def wrap(m: re.Match) -> str:
        n = len(m.group(1))
        word = ["One star", "Two stars", "Three stars", "Four stars"][min(n, 4) - 1]
        return f'<span class="stars" aria-label="{word}">{m.group(1)}</span>'
    return re.sub(r"(★+)", wrap, text)


# ------------------------------------------------------------------ figures
def _rgb(c: str) -> tuple[float, ...] | None:
    m = re.fullmatch(r"rgb\(\s*([\d.]+)%\s*,\s*([\d.]+)%\s*,\s*([\d.]+)%\s*\)", c)
    if m:
        return tuple(float(x) * 2.55 for x in m.groups())
    m = re.fullmatch(r"#([0-9a-fA-F]{6})", c)
    if m:
        return tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))
    return None


def recolour(svg: str, hue: str) -> str:
    """The hue of the shelf, and its tints and shades, in the blue of the site. The ink and the greys stay."""
    acc = tuple(int(hue[i:i + 2], 16) for i in (0, 2, 4))

    def mix(c):
        for toward in (255.0, 0.0):
            ts = [(toward - x) / (toward - a) for x, a in zip(c, acc, strict=True) if abs(toward - a) > 1]
            if ts and max(ts) - min(ts) < 0.02 and 0.05 < sum(ts) / len(ts) <= 1.001:
                t = sum(ts) / len(ts)
                return tuple(round(toward + t * (b - toward)) for b in BLUE)
        return None

    def sub(m: re.Match) -> str:
        c = _rgb(m.group(2))
        if c is None:
            return m.group(0)
        new = mix(c)
        if new is None:
            return m.group(0)
        return f'{m.group(1)}"#{new[0]:02x}{new[1]:02x}{new[2]:02x}"'

    svg = re.sub(r'((?:fill|stroke|stop-color)=)"([^"]+)"', sub, svg)
    return re.sub(r"((?:fill|stroke|stop-color):\s*)(rgb\([^)]*\)|#[0-9a-fA-F]{6})",
                  lambda m: m.group(1) + ((lambda n: f"#{n[0]:02x}{n[1]:02x}{n[2]:02x}" if n else m.group(2))(
                      (lambda c: mix(c) if c else None)(_rgb(m.group(2))))), svg)


def svg_size(svg: str) -> tuple[int, int] | None:
    m = re.search(r'<svg[^>]*\swidth="([\d.]+)(pt|px)?"[^>]*\sheight="([\d.]+)(pt|px)?"', svg)
    if not m:
        return None
    k = 4 / 3 if m.group(2) == "pt" else 1
    return round(float(m.group(1)) * k), round(float(m.group(3)) * k)


# A picture of at most this many bytes goes into the page as an inline <svg>; a larger one stays a file of figs/
INLINE_MAX = 200_000


def inline_max() -> int:
    return int(os.environ.get("MHB_INLINE_FIG_MAX") or INLINE_MAX)


def inline_svg(svg: str, prefix: str, alt: str, name: str, size: tuple[int, int] | None) -> str:
    """The picture as an <svg> element for the page. Each id of the picture gets `prefix`, and so does each
    reference to it (url(#id), href="#id" and xlink:href="#id"), so that the ids of two pictures on a page never
    clash. The alt text of the figure (escaped for an attribute) is the aria-label of the picture (role="img"), and
    the picture gets no <title>, since a browser shows a <title> as a tooltip; a <title> or a <desc> of its own stays,
    and with no alt its own <title> names it. The width and height are in CSS pixels, and the viewBox keeps the shape
    when the CSS scales it."""
    svg = re.sub(r"^\s*<\?xml[^>]*\?>\s*", "", svg)
    svg = re.sub(r"<!DOCTYPE[^>]*>\s*", "", svg)
    svg = re.sub(r"<!--.*?-->", "", svg, flags=re.S).strip()
    ids = set(re.findall(r'\sid="([^"]+)"', svg))
    if ids:
        svg = re.sub(r'(\sid=")([^"]+)"', lambda m: f'{m.group(1)}{prefix}{m.group(2)}"', svg)
        svg = re.sub(r"""url\((['"]?)#([^)'"]+)\1\)""",
                     lambda m: f"url(#{prefix}{m.group(2)})" if m.group(2) in ids else m.group(0), svg)
        svg = re.sub(r'(\s(?:xlink:)?href=")#([^"]+)"',
                     lambda m: f'{m.group(1)}#{prefix}{m.group(2)}"' if m.group(2) in ids else m.group(0), svg)
    m = re.match(r"<svg\b([^>]*)>", svg)
    if not m:
        raise ValueError(f"the picture {name} has no <svg> element")
    attrs = m.group(1)
    if "viewBox=" not in attrs:
        w = re.search(r'\swidth="([\d.]+)', attrs)
        h = re.search(r'\sheight="([\d.]+)', attrs)
        if w and h:
            attrs += f' viewBox="0 0 {w.group(1)} {h.group(1)}"'
    attrs = re.sub(r'\s(?:width|height|class|role|aria-[a-z]+)="[^"]*"', "", attrs)
    dims = f' width="{size[0]}" height="{size[1]}"' if size else ""
    rest = svg[m.end():]
    own = re.match(r'\s*<title\b[^>]*\sid="([^"]+)"', rest)
    if own and not alt:
        name_it = f'aria-labelledby="{own.group(1)}"'
    else:
        name_it = f'aria-label="{alt or html.escape(name)}"'
    return f'<svg{attrs}{dims} class="fig-img" role="img" {name_it} data-fig="{name}">' + rest


def figure_file(book, v: Volume, name: str, variant: str = "") -> str | None:
    """The picture of a figure, an SVG or, for a program that draws a raster image (mhb/figs.py), a PNG: the one of
    the cache, else the one beside the program. With a variant (".vi"), the picture with the labels of the language:
    the one of the cache, else the one beside the program (a draw that failed), and the English one only when the
    language has none."""
    for folder in ((book.figdir(v), os.path.join(book.root, "figs", v.code)) if variant else ()):
        for e in (".svg", ".png"):
            if os.path.exists(os.path.join(folder, name + variant + e)):
                return os.path.join(folder, name + variant + e)
    for base in (os.path.join(book.figdir(v), name), os.path.join(book.root, "figs", v.code, name)):
        for e in (".svg", ".png"):
            if os.path.exists(base + e):
                return base + e
    return None


def png_size(path: str) -> tuple[int, int] | None:
    """The size of a PNG on the page in CSS pixels: its pixels at its resolution (figs.py saves 300 dpi)."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            dpi = float((im.info.get("dpi") or (96, 96))[0]) or 96
            return round(im.size[0] * 96 / dpi), round(im.size[1] * 96 / dpi)
    except (OSError, ValueError, ImportError):
        return None


# ------------------------------------------------------------------ one volume
def volume_url(prefix: str, v: Volume) -> str:
    return f"{prefix}{v.code.lower()}/"


def volume_md(book, v: Volume) -> tuple[str, list[Part]]:
    """The Markdown that pandoc turns into the pages of a volume, with a marker for each page, and the parts."""
    md, _, conv = book.markdown(v)
    md, parts = mark(md, plan(v, book.root))
    return md + "\n\n" + blocks_md(conv, book.notation.expand), parts


def convert_all(book, volumes: list[Volume]) -> dict[str, tuple[str, list[Part]]]:
    """The HTML of each volume and its parts, with pandoc on 8 volumes at a time. One volume after the other,
    pandoc took most of the time of the reader."""
    pandoc_version()
    marked = {v.code: volume_md(book, v) for v in volumes}
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2)) as pool:
        htmls = list(pool.map(pandoc, [md for md, _ in marked.values()]))
    return {code: (html_, parts) for (code, (_, parts)), html_ in zip(marked.items(), htmls, strict=True)}


def build_volume(book, v: Volume, prefix: str, split_mode: str, out: str, faults: list[str],
                 splits: dict[int, bool] | None = None, ready: dict | None = None,
                 shared: tuple[str, str] | None = None, joins: dict[str, bool] | None = None,
                 pieces: dict[int, list[list[str]]] | None = None) -> Web:
    """The pages of a volume. `splits` gives for some chapters whether each is on one page, `joins` for each group of
    joint() whether its files share one page, and `pieces` for some chapters the sections on each of their pages
    (the choices of the English reader, so that a translated reader has the same pages and the same URLs). `ready`
    has the HTML of the volume from convert_all. `shared` is the folder and the URL path of the English reader: a
    figure with the same bytes as the English one links that file and is not written again."""
    from .book import Book
    assert isinstance(book, Book)
    if ready and v.code in ready:
        text, parts = ready[v.code]
    else:
        md, parts = volume_md(book, v)
        text = pandoc(md)
    blocks = split(text, parts)
    s = book.s
    vurl = volume_url(prefix, v)
    faults += (kept_attributes(v.code, parts) + empty_captions(v.code, parts) + empty_items(v.code, parts)
               + raw_concepts(v.code, parts) + raw_markup(v.code, parts))

    # the pages, in the order of reading
    pages: list[Page] = []
    by_ch: dict[int, list[Part]] = {}
    for p in parts:
        if p.chapter is not None:
            by_ch.setdefault(p.chapter.num, []).append(p)
    done: set[int] = set()
    chosen: dict[int, bool] = {}
    rows: list = []
    moved: list[tuple[str, str]] = []
    relocated: list[tuple[str, str]] = []
    cut: dict[int, list[list[str]]] = {}
    most = join_most()
    weight = page_weight(book, v, blocks)
    joined = dict(joins or {})
    lead: dict[str, list[Part]] = {}            # the first part of a joined group: the group
    later: dict[str, list[Part]] = {}           # each other part of a joined group: the group
    for name, members in joint(v.code, [p for p in parts if p.html]).items():
        if name not in joined:
            joined[name] = len(members) > 1 and sum(len(x.html) for x in members) <= JOIN_MOST
        if joined[name] and len(members) > 1:
            lead[members[0].ident] = members
            later.update((x.ident, members) for x in members[1:])
    for p in parts:
        if p.kind in ("answers", "solutions") or not p.html:
            continue
        if p.chapter is None:
            if p.ident in later:        # on the page of the first part of its group, at its anchor
                at = next(x for x in pages if x.parts[0] is later[p.ident][0])
                rows.append((p, at))
                moved.append((f"{vurl}{p.slug}/", f"{at.url}#{p.ident}"))
                continue
            if p.ident in lead:         # the source is the folder of the files
                srcs = [x.source for x in lead[p.ident] if x.source]
                pages.append(Page(f"{vurl}{p.slug}/", p.kind, list(lead[p.ident]),
                                  source=os.path.commonpath(srcs) + "/" if srcs else ""))
            else:
                pages.append(Page(f"{vurl}{p.slug}/", p.kind, [p], source=p.source))
            rows.append(pages[-1])
            continue
        ch = p.chapter
        if ch.num in done:
            continue
        done.add(ch.num)
        mine = [x for x in by_ch[ch.num] if x.html and x.kind != "answers"]
        curl = f"{vurl}{ch.slug}/"
        secs = [x for x in mine if x.kind == "section"]
        words = [len(re.findall(r"\w+", re.sub(r"<[^>]+>", " ", x.html))) for x in secs]
        whole = split_mode == "chapter" or (split_mode == "auto" and (not secs or sum(words) / len(words) < SHORT))
        if splits and ch.num in splits:
            whole = splits[ch.num]
        chosen[ch.num] = whole
        if whole:
            pages.append(Page(curl, "chapter", mine, ch, source=os.path.dirname(ch.yaml_rel) + "/"))
            rows.append(pages[-1])
            continue
        chapter_pages = []
        for x in mine:
            if x.kind == "chapter":
                chapter_pages.append(Page(curl, "chapter", [x], ch, source=x.source))
            elif folded(x):             # the notes and the summary: the last parts of the opening page
                chapter_pages[0].parts.append(x)
            elif x.kind == "works":     # on the exercises page, else on the opening page
                (chapter_pages[-1] if chapter_pages[-1].kind == "part" else chapter_pages[0]).parts.append(x)
            else:
                chapter_pages.append(Page(f"{curl}{x.slug}/", x.kind, [x], ch, source=x.source))
        chapter_pages[0].split = True
        groups = (pieces or {}).get(ch.num)
        if groups is None:
            groups = pieces_of(chapter_pages[1:], most, weight)
        chapter_pages[1:] = join_pages(chapter_pages[1:], groups, relocated)
        cut[ch.num] = [[x.slug for x in headed(pg)] for pg in chapter_pages[1:]]
        pages += chapter_pages
        rows.append(chapter_pages[0])

    titles = {}
    for pg in pages:
        pg.title_html, pg.title_text = heading(pg.parts[0])
        pg.long_html, pg.long_text = pg.title_html, pg.title_text
        if pg.kind in ("part", "works") and pg.chapter is not None:
            pg.long_html = s("site.of_chapter", part=pg.title_html, num=pg.chapter.num)
            pg.long_text = s("site.of_chapter", part=pg.title_text, num=pg.chapter.num)
        if pg.kind == "chapter":
            titles[pg.chapter.num] = pg.title_html
        own = [x for x in pg.parts if not (pg.split and folded(x))]
        # on a joined page (joint()), each part after the first is a section of the page: its h1 becomes an h2
        body = "\n".join(part_html(x, s.lang) if i == 0 or pg.chapter is not None else deeper(part_html(x, s.lang))
                         for i, x in enumerate(own))
        top = re.search(r"<h([12])", body)
        if top and top.group(1) == "2":
            body = shift(body, 1)
        if pg.joined:                   # the sections of the page, each at its anchor, under the first title
            nav, at = on_page(pg, s), body.find("</h1>")
            body = body[:at + 5] + "\n" + nav + body[at + 5:] if at >= 0 else nav + "\n" + body
        if pg.split:                    # the opening, the pages of the chapter, then the notes and the summary
            body += "\n" + in_chapter(pg, pages, s)
            body += "".join("\n" + part_html(x, s.lang) for x in pg.parts if folded(x))
        body = re.sub(r"<!-- mhb-after (\S+) -->", details(blocks, s), body)
        pg.html = stars(lean(anchors(levels(codestyle.web_html(body, SOURCE_URL)))))

    # the figures
    hue = shelf_hue(v.code)
    figs = []
    figs_shared: list[str] = []
    figs_inline: list[str] = []
    fdir = os.path.join(out, v.code.lower(), "figs")

    def put(name: str, ext: str, data: bytes) -> str:
        """Write the picture of a figure, or, when the English reader has the same bytes (a figure without labels
        of the language, or with the same labels), link the English file: the site then has one copy."""
        if shared:
            there = os.path.join(shared[0], v.code.lower(), "figs", f"{name}.{ext}")
            try:
                with open(there, "rb") as f:
                    if f.read() == data:
                        figs_shared.append(name)
                        return f"{volume_url(shared[1], v)}figs/{name}.{ext}"
            except OSError:
                pass
        os.makedirs(fdir, exist_ok=True)
        with open(os.path.join(fdir, f"{name}.{ext}"), "wb") as f:
            f.write(data)
        return f"{vurl}figs/{name}.{ext}"

    def fig(m: re.Match) -> str:
        name, alt = m.group(2), m.group(3)
        variant = re.search(r"(\.[a-z][a-z-]*)\.(?:svg|pdf|png)$", m.group(1))     # <name>.vi.svg of md.py
        path = figure_file(book, v, name, variant.group(1) if variant and
                           os.path.basename(m.group(1)).startswith(name + ".") else "")
        if path is None:
            faults.append(f"{v.code}: the figure {name} is not drawn (run mhb figs --volume {v.code})")
            return f'<p class="fig-missing">{html.escape(s("figure.missing"))}: {html.escape(name)}</p>'
        figs.append(name)
        if path.endswith(".png"):           # a raster picture keeps its colours
            src = put(name, "png", open(path, "rb").read())
            size = png_size(path)
            dims = f' width="{size[0]}" height="{size[1]}"' if size else ""
            return f'<img src="{src}"{dims} loading="lazy" data-fig="{name}" alt="{alt}">'
        svg = recolour(open(path, encoding="utf-8").read(), hue)
        size = svg_size(svg)
        data = svg.encode()
        if len(data) <= limit:          # in the page: no file, so the site stays under the file limit of the host
            seen[name] = seen.get(name, 0) + 1
            prefix = f"{name}--" if seen[name] == 1 else f"{name}-{seen[name]}--"
            figs_inline.append(name)
            return inline_svg(svg, prefix, alt, name, size)
        dims = f' width="{size[0]}" height="{size[1]}"' if size else ""
        return f'<img src="{put(name, "svg", data)}"{dims} loading="lazy" data-fig="{name}" alt="{alt}">'

    limit = inline_max()
    for pg in pages:
        # the link to the program of each figure goes into its caption first, while each figure is still an <img>
        pg.html = describe(pg.html)
        pg.html = re.sub(r'(<img [^>]*data-fig="([^"]+)"[^>]*>\s*<figcaption>)(.*?)(</figcaption>)',
                         lambda m: (f'{m.group(1)}{m.group(3)} <a class="fig-src" '
                                    f'href="{SOURCE_URL}figs/{v.code}/{m.group(2)}.py">{s("site.source")}</a>'
                                    f'{m.group(4)}'), pg.html, flags=re.S)
        seen: dict[str, int] = {}       # a figure twice on a page gets a second prefix
        pg.html = re.sub(r'<img src="([^"]*)" data-fig="([^"]+)" alt="([^"]*)">', fig, pg.html)
    return Web(v, vurl, pages, figs, titles, chosen, figs_shared, figs_inline, rows, moved, joined, cut, relocated)


# The parts of a chapter that go on its opening page, at its end, when the chapter has a page for each section: they
# are short, and a page of their own would cost a static file each (the host takes at most 20,000). Each is in a
# <section> with the id of its name, so /read/<code>/<chapter>/#summary is the summary of a chapter. The _redirects
# of the site (redirects()) send the old URLs /read/<code>/<chapter>/summary/ and notes/ there.
FOLDED = ("notes", "summary")


def folded(x: Part) -> bool:
    return x.kind == "part" and x.slug in FOLDED


# The parts of a volume that share one page, the page of the first of them (in the order of the volume); a page each
# cost a static file each, for each volume in each language (the host takes at most 20,000). The guide: how to use
# the book, the test "Are you ready?", the answers to the test, and where to go next (the other files of the front
# and back matter keep their own pages). The appendix: the appendices Notation and Index. Each part keeps its heading
# and its anchor, the contents of the volume list each part at its own place, with a link to its anchor, and the
# _redirects of the site (redirects()) send its old URL there. A group stays on its pages when the HTML of its parts
# is over JOIN_MOST bytes: KaTeX and the template make the page about twice as large (math3-agent: the pages of
# v0.1.50 that were joined in 0.2.46.1 come to at most 0.7 MB), and a page should stay under about 1.5 MB.
GUIDE = ("how-to-use", "are-you-ready", "answers", "where-next")
JOIN_MOST = 700_000


def guide(code: str, x: Part) -> bool:
    """A file of the front or back matter that goes on the page of the guide: its name is in GUIDE, with or without
    the code of the volume in front (a1-how-to-use, how-to-use)."""
    if x.kind not in ("front", "back"):
        return False
    lead = code.lower() + "-"
    return (x.slug[len(lead):] if x.slug.startswith(lead) else x.slug) in GUIDE


def joint(code: str, parts: list[Part]) -> dict[str, list[Part]]:
    """The groups of parts that may share a page, by name, each in the order of the volume."""
    return {"guide": [x for x in parts if guide(code, x)],
            "appendix": [x for x in parts if x.kind in ("notation", "index")]}


# The sections of a chapter that has a page for each section share pages: the sections in the order of reading, and
# the exercises as the last of them, go on pages of MHB_JOIN_KB kilobytes or less: the page as the reader gets it
# after KaTeX, with the solutions and the figures that go in the page, less the template (page_weight()). KaTeX
# makes a formula some 140 bytes for each of its signs (rendered()), and a page with much math is many times its
# size as written. A chapter gets the fewest pages, cut as evenly as it can be (pieces_of()). The English reader
# chooses, and a translated reader has the same pages. The opening of the chapter keeps its own page. Each section
# keeps its heading and its anchor, the page lists its sections at its top ("On this page"), and the contents of the
# volume and the list of the chapter link each section at its anchor. The old URL of each section after the first
# on its page goes to its anchor: _redirects has a 301 rule for as many as fit (redirects()), and the 404 page of the
# site sends the others (site/moved.js, with the map /read/moved.json of moved_map()), with no Worker. A page each
# cost a static file each (the host takes at most 20,000). MHB_JOIN_KB=0 gives each section its own page.
JOIN_KB = 700         # the phone of a learner first: the math of a joined page is in view, not in closed solutions


def join_most() -> int:
    """The most bytes of the sections on one page after KaTeX (MHB_JOIN_KB, in kilobytes of 1,000 bytes); 0 for a
    page for each section."""
    raw = os.environ.get("MHB_JOIN_KB", "").strip()
    try:
        return max(0, int(raw)) * 1000 if raw else JOIN_KB * 1000
    except ValueError:
        raise Fault(f"MHB_JOIN_KB={raw!r} is not a whole number of kilobytes") from None


def headed(pg: Page) -> list[Part]:
    """The parts of a page of a chapter that have a heading of their own: not the works cited."""
    return [x for x in pg.parts if x.kind != "works"]


_FIG_REF = re.compile(r'<img [^>]*data-fig="([^"]+)"')
_TEX_INLINE = re.compile(r'<span class="tex">(.*?)</span>', re.S)       # as in site/tex.mjs
_TEX_DISPLAY = re.compile(r'<div class="tex-d">(.*?)</div>', re.S)
_TEX_SIGN = re.compile(r"\\[a-zA-Z]+|\\.|[^\s{}]")
_AFTER = re.compile(r"<!-- mhb-after (\S+) -->")


def rendered(text: str) -> int:
    """The bytes of HTML as written with its math as KaTeX writes it, estimated: a formula is about 311 bytes and 141
    for each sign inline, 633 and 137 for each sign on a line of its own (a sign is a command, or a character that is
    not a space or a brace). Measured on 939 pages of the reader with 148,000 formulas: the estimate of a page is
    within 10% for most pages, and within 21% for each page over 500 kB."""
    def signs(tex: str) -> int:
        return len(_TEX_SIGN.findall(re.sub(r"&[a-z]+;|&#\d+;", "x", tex)))

    n = len(text.encode())
    if 'class="tex' in text:
        n += sum(633 + 137 * signs(m.group(1)) - len(m.group(0).encode()) for m in _TEX_DISPLAY.finditer(text))
        n += sum(311 + 141 * signs(m.group(1)) - len(m.group(0).encode()) for m in _TEX_INLINE.finditer(text))
    return n


def page_weight(book, v: Volume, blocks: dict[str, str] | None = None) -> Callable[[Page], int]:
    """The bytes of a page after KaTeX, less the template: the HTML of its parts with their math as rendered()
    estimates it, the hint, the solution and the answer that go after each exercise and check (`blocks`, by anchor,
    as details() puts them), and each figure that goes in the page as inline_svg() writes it, with the prefix of its
    ids (an SVG of inline_max() bytes or less; a larger one or a PNG is a file, and the page has its <img>)."""
    limit = inline_max()
    hue = shelf_hue(v.code)
    blocks = blocks or {}
    sizes: dict[str, int] = {}

    def fig(name: str) -> int:
        if name not in sizes:
            path = figure_file(book, v, name)
            sizes[name] = 0
            if path and path.endswith(".svg"):
                svg = recolour(open(path, encoding="utf-8").read(), hue)
                if len(svg.encode()) <= limit:
                    sizes[name] = len(inline_svg(svg, f"{name}--", "", name, svg_size(svg)).encode())
        return sizes[name]

    def text(t: str) -> int:
        return rendered(t) + sum(fig(n) for n in _FIG_REF.findall(t))

    def after(ident: str) -> int:           # the <details> of details(), with a summary of some 100 bytes
        return sum(100 + text(blocks[a]) for a in (f"hint-{ident}", f"sol-{ident}", f"ans-{ident}") if a in blocks)

    return lambda pg: sum(text(x.html) + sum(after(i) for i in _AFTER.findall(x.html)) for x in pg.parts)


def pieces_of(pages: list[Page], most: int, weight: Callable[[Page], int] | None = None) -> list[list[str]]:
    """The slugs of the sections on each page, in the order of reading: the fewest pages of `most` bytes or less
    each (a section larger than that alone), cut as evenly as they can be (the least sum of the squares of their
    sizes), and each section alone when `most` is 0. `weight` gives the bytes of a page (page_weight()); without it,
    the HTML of its parts."""
    slugs = [pg.parts[0].slug for pg in pages]
    if not most or not pages:
        return [[x] for x in slugs]
    w = [weight(pg) if weight else sum(len(x.html) for x in pg.parts) for pg in pages]
    k, size = 0, None           # the fewest pages: each page takes the next section while it fits
    for n in w:
        if size is not None and size + n <= most:
            size += n
        else:
            k, size = k + 1, n
    at = [0]
    for n in w:
        at.append(at[-1] + n)
    cnt = len(w)
    # cost[j][i]: the least sum of squares of the first i sections on j pages; back[j][i]: where the last page starts
    inf = float("inf")
    cost = [[inf] * (cnt + 1) for _ in range(k + 1)]
    back = [[0] * (cnt + 1) for _ in range(k + 1)]
    cost[0][0] = 0
    for j in range(1, k + 1):
        for i in range(j, cnt + 1):
            for b in range(j - 1, i):
                size = at[i] - at[b]
                if (size > most and i - b > 1) or cost[j - 1][b] == inf:
                    continue
                c = cost[j - 1][b] + size * size
                if c < cost[j][i]:
                    cost[j][i], back[j][i] = c, b
    out: list[list[str]] = []
    i = cnt
    for j in range(k, 0, -1):
        b = back[j][i]
        out.append(slugs[b:i])
        i = b
    return out[::-1]


def join_pages(pages: list[Page], groups: list[list[str]], relocated: list[tuple[str, str]]) -> list[Page]:
    """The pages of the sections of a chapter after the join of the sections of each group (pieces_of()) on the page
    of the first of them. A section that no group names keeps its page. `relocated` gets the old URL and the anchor
    on the new page of each section after the first of a page."""
    of = {slug: i for i, g in enumerate(groups) for slug in g}
    out: list[Page] = []
    lead: dict[int, Page] = {}
    for pg in pages:
        i = of.get(pg.parts[0].slug)
        if i is None:
            out.append(pg)
        elif i not in lead:
            lead[i] = pg
            out.append(pg)
        else:
            first = lead[i]
            relocated.append((pg.url, f"{first.url}#{pg.parts[0].ident}"))
            first.parts += pg.parts
            first.joined = True
            srcs = [x.source for x in headed(first) if x.source]
            first.source = os.path.commonpath(srcs) + "/" if srcs else ""
    return out


def on_page(pg: Page, s) -> str:
    """The list of the sections of a joined page, at its top, each a link to its anchor."""
    items = "\n".join(f'<li><a href="#{x.ident}">{heading(x)[0]}</a></li>' for x in headed(pg))
    return f'<nav class="in-chapter on-page" aria-label="{s("site.on_page")}">\n<p class="label">' \
           f'{s("site.on_page")}</p>\n<ol>\n{items}\n</ol>\n</nav>'


def entries(pg: Page) -> list[tuple[str, Part]]:
    """The links of a page in a list of pages: the page, and on a joined page each section after the first at its
    anchor."""
    return [(pg.url if i == 0 else f"{pg.url}#{x.ident}", x) for i, x in enumerate(headed(pg))]


def exercises_at(rows: list, part_at: int = 1) -> int:
    """The place of the exercises in a list of links of a chapter (rows of (url, part, ...)), else its end: the notes
    and the summary go before it."""
    return next((i for i, r in enumerate(rows) if r[part_at].kind == "part" and r[part_at].slug == "exercises"),
                len(rows))


def part_html(x: Part, lang: str) -> str:
    """The HTML of a part in its page; a folded part is in a <section> with the id of its name."""
    text = in_english(x.html, lang) if x.english else x.html
    return f'<section class="chapter-part" id="{x.slug}">\n{text}\n</section>' if folded(x) else text


def section_rules(moved: list[tuple[str, str]], relocated: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """The sections on the page of another section (`relocated`: the old URL and the new one with its anchor, English
    first, in the order of the volumes) that get a static rule of _redirects: as many as fit after the rules of the
    parts on a joined page (`moved`), with SPARE_RULES free for more volumes. The 404 page of the site sends the
    others (site/moved.js)."""
    return list(relocated)[:max(0, STATIC_RULES - SPARE_RULES - len(moved))]


def redirects(prefixes: list[str], moved: list[tuple[str, str]] = (),
              relocated: list[tuple[str, str]] = ()) -> str:
    """The rules of _redirects that send the old pages of the folded parts to their place on the chapter page, for
    the reader of each language (its URL path, as /read/ and /vi/read/), the old page of each file of the guide
    (`moved`: the old URL and the new one) to its anchor on the page of the guide, and the old page of each section
    that section_rules() takes from `relocated` to its anchor on its new page.

    The parts on a joined page (joint()) have a static rule each: a rule with a placeholder in a part of a name, as
    /read/:code/:v-answers/, would also take a page such as a1-milestone-answers, since the host reads _redirects
    before the files. Cloudflare takes at most 2,000 static rules and 100 dynamic ones (the build stops over
    STATIC_RULES), and a static rule after the first dynamic one counts as dynamic, so the static rules come first."""
    lines = ["# made by mhb/reader.py of tamnd/math3-agent: some parts of a volume share a page, and "
             "the notes and the summary of a chapter are on its page"]
    lines += [f"{old} {new} 301" for old, new in list(moved) + section_rules(list(moved), relocated)]
    dynamic = [f"{p}:code/:chapter/{name}/ {p}:code/:chapter/#{name} 301" for p in prefixes for name in FOLDED]
    if len(moved) > STATIC_RULES or len(dynamic) > DYNAMIC_RULES:
        raise Fault(f"_redirects would have {len(moved)} static rules and {len(dynamic)} dynamic ones; the build takes "
                    f"at most {STATIC_RULES} and {DYNAMIC_RULES} (Cloudflare 2,000 and 100)")
    return "\n".join(lines + dynamic) + "\n"


STATIC_RULES, DYNAMIC_RULES = 1900, 100      # Cloudflare takes 2,000 static rules: a margin of 100
SPARE_RULES = 200       # static rules kept free for the parts of more volumes (the sections take the rest)


def moved_map(relocated: list[tuple[str, str]], prefix: str = "/read/") -> dict[str, dict[str, str]]:
    """The map of the 404 page of the site (site/moved.js) for the old URL of each section on the page of another
    one (`relocated`, of the reader at `prefix`): {"<code>/<chapter>/": {"<old section>": "<section>/#<anchor>"}}.
    The URLs are the same in each language, so the script reads the map for the path after /read/ or
    /<lang>/read/."""
    out: dict[str, dict[str, str]] = {}
    for old, new in relocated:
        if not (old.startswith(prefix) and new.startswith(prefix)):
            continue
        code, chapter, section = old[len(prefix):].strip("/").split("/")
        at = f"{code}/{chapter}/"
        assert new[len(prefix):].startswith(at), (old, new)
        out.setdefault(at, {})[section] = new[len(prefix) + len(at):]
    return out


def in_english(text: str, lang: str) -> str:
    """The HTML of a file that stays English in a translated page, marked as English; its note is in the language."""
    text = text.replace('<div class="untranslated">', f'<div class="untranslated" lang="{lang}">')
    return f'<div lang="en">\n{text}\n</div>'


def in_chapter(pg: Page, pages: list[Page], s) -> str:
    """The list of the pages of a chapter, at the end of its opening page."""
    rows = [r for x in pages if x.chapter is pg.chapter and x is not pg for r in entries(x)]
    at = exercises_at(rows)
    rows[at:at] = [(f"{pg.url}#{x.slug}", x) for x in pg.parts if folded(x)]
    if not rows:
        return ""
    items = "\n".join(f'<li><a href="{u}">{heading(x)[0]}</a></li>' for u, x in rows)
    return f'<nav class="in-chapter" aria-label="{s("site.in_chapter")}">\n<p class="label">' \
           f'{s("site.in_chapter")}</p>\n<ol>\n{items}\n</ol>\n</nav>'


# ------------------------------------------------------------------ links
def link_all(webs: list[Web], faults: list[str]) -> None:
    """Point each link #id at the page of its target, in any volume. A link to nothing keeps its text."""
    where: dict[str, str] = {}
    for w in webs:
        for pg in w.pages:
            for ident in re.findall(r'\sid="([^"]+)"', pg.html):
                where.setdefault(ident, pg.url)
    lost: list[str] = []
    for w in webs:
        for pg in w.pages:
            def one(m: re.Match, pg=pg) -> str:
                url = where.get(html.unescape(m.group(1)))
                if url is None:
                    lost.append(f"{pg.url}#{html.unescape(m.group(1))}")
                    return m.group(3)
                href = f"#{m.group(1)}" if url == pg.url else f"{url}#{m.group(1)}"
                return f'<a href="{href}"{m.group(2)}>{m.group(3)}</a>'
            pg.html = re.sub(r'<a href="#([^"]*)"([^>]*)>(.*?)</a>', one, pg.html, flags=re.S)
    if lost:
        faults.append(f"warning: {len(lost)} links point at no anchor of the pages; they keep only their text")
        faults.extend(f"warning: no anchor for the link {x}" for x in lost)


# ------------------------------------------------------------------ the template
FALLBACK = """<!doctype html>
<html lang="{{lang}}">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{title}}</title><meta name="description" content="{{description}}"><link rel="canonical" href="{{canonical}}">
{{alternates}}
<link rel="stylesheet" href="/katex/katex.css"><link rel="stylesheet" href="/css/math3.css"></head>
<body class="reading"><header><nav aria-label="Breadcrumbs">{{breadcrumbs}}</nav>{{languages}}</header>
<nav class="toc" aria-label="{{toc_label}}">{{toc}}</nav><main id="main" class="prose">
{{body}}
</main>{{pager}}<footer>{{footer}}</footer></body></html>
"""


def fill(layout: str, fields: dict[str, str]) -> str:
    return re.sub(r"\{\{(\w+)\}\}", lambda m: fields.get(m.group(1), ""), layout)


def crumbs(items: list[tuple[str, str]]) -> str:
    out = []
    for i, (text, url) in enumerate(items):
        if i == len(items) - 1:
            out.append(f'<span aria-current="page">{text}</span>')
        else:
            out.append(f'<a href="{url}">{text}</a>')
    return '<ol class="crumbs">' + "".join(f"<li>{x}</li>" for x in out) + "</ol>"


def toc(w: Web, current: Page | None, s, with_head: bool = True) -> str:
    """The contents of the volume: each chapter, and the pages of the chapter of the current page."""
    rows = []
    seen: set[int] = set()
    for pg in w.rows or w.pages:
        if isinstance(pg, tuple):       # a file on the page of the guide: at its own place, a link to its anchor
            x, at = pg
            rows.append(f'<li class="toc-{x.kind}"><a href="{at.url}#{x.ident}">{heading(x)[0]}</a></li>')
            continue
        mark_ = ' aria-current="page"' if pg is current else ""
        if pg.chapter is None:
            rows.append(f'<li class="toc-{pg.kind}"><a href="{pg.url}"{mark_}>{pg.title_html}</a></li>')
            continue
        if pg.chapter.num in seen:
            continue
        seen.add(pg.chapter.num)
        head = next(x for x in w.pages if x.chapter is pg.chapter)
        cmark = ' aria-current="page"' if head is current else ""
        sub = ""
        if current is not None and current.chapter is pg.chapter:
            # a joined page: each section, the first with the mark of the current page
            items = [(u, part, x is current and u == x.url) for x in w.pages
                     if x.chapter is pg.chapter and x is not head for u, part in entries(x)]
            if head.split:              # the notes and the summary, on the opening page, before the exercises
                at = exercises_at(items)
                items[at:at] = [(f"{head.url}#{x.slug}", x, False) for x in head.parts if folded(x)]
            if items:
                sub = "<ol>" + "".join(
                    f'<li><a href="{u}"{" aria-current=\"page\"" if cur else ""}>{heading(part)[0]}</a></li>'
                    for u, part, cur in items) + "</ol>"
        rows.append(f'<li class="toc-chapter"><a href="{head.url}"{cmark}>{head.title_html}</a>{sub}</li>')
    top = f'<p class="toc-head"><a href="{w.url}">{html.escape(w.volume.code)} {html.escape(w.volume.title)}</a></p>'
    return (top if with_head else "") + f'<ol class="toc-list">{"".join(rows)}</ol>'


def total_chapters(v) -> int:
    """The chapters of the plan of a volume: the written ones and those of volume.yaml not written yet."""
    return len(v.chapters) + len(getattr(v, "planned", []))


def pager(prev: Page | tuple | None, nxt: Page | tuple | None, s) -> str:
    def one(x, cls: str, word: str) -> str:
        if x is None:
            return ""
        url, title = (x.url, x.long_html) if isinstance(x, Page) else x
        return f'<a class="{cls}" rel="{"prev" if cls == "prev" else "next"}" href="{url}">' \
               f'<span class="pager-word">{word}</span> <span class="pager-title">{title}</span></a>'
    inner = one(prev, "prev", s("site.previous")) + one(nxt, "next", s("site.next"))
    return f'<nav class="pager" aria-label="{s("site.pager")}">{inner}</nav>' if inner else ""


def inline_tex(text: str) -> str:
    """Plain text with $...$ math (a blurb of the plan) as HTML: the math as <span class="tex"> for KaTeX."""
    parts = re.split(r"(?<!\\)\$([^$\n]+)\$", text)
    return "".join(f'<span class="tex">{html.escape(x)}</span>' if i % 2 else html.escape(x)
                   for i, x in enumerate(parts))


def meta(text: str, n: int = 160) -> str:
    text = re.sub(r"<svg\b.*?</svg>", " ", text, flags=re.S)       # the pictures in the page have no text to give
    text = re.sub(r'<nav class="in-chapter on-page".*?</nav>', " ", text, flags=re.S)    # nor the list of a page
    t = re.sub(r"\s+", " ", plain(text)).strip()
    if len(t) > n:
        t = t[:n].rsplit(" ", 1)[0] + " ..."
    return html.escape(t, quote=True)


# ------------------------------------------------------------------ the whole reader
def commit_of(root: str) -> tuple[str, str]:
    try:
        r = subprocess.run(["git", "-C", root, "log", "-1", "--format=%H %cs"], capture_output=True, text=True,
                           timeout=10)
        sha, date = r.stdout.split()
        return sha, date
    except (OSError, ValueError):
        return "", datetime.date.today().isoformat()


def released(names: list[str]) -> set[str]:
    """The names among these that the latest release of the handbook has: one HEAD request each, 8 at a time. One
    after the other, the 82 files of the English reader took about 100 s of each deploy."""
    def has(n: str) -> bool:
        try:
            req = urllib.request.Request(RELEASE_URL + n, method="HEAD")
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status == 200
        except OSError:
            return False

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        return {n for n, ok in zip(names, pool.map(has, names), strict=True) if ok}


def translation_note(v: Volume, s) -> str:
    """On the page of a translated volume: how much of it is translated, and whether a reviewer has read it."""
    t = getattr(v, "translation", None) or {}
    if not t.get("total"):
        return ""
    done = t["total"] - t.get("missing", 0)
    out = [s("site.translated", done=done, total=t["total"])] if done < t["total"] else []   # else no count
    if t.get("draft"):
        out.append(s("i18n.unreviewed"))
    return f'<p class="i18n-note">{html.escape(" ".join(out))}</p>\n' if out else ""


def word(s, key: str) -> str:
    """The message `key`, or nothing when strings.yaml has none (a shelf or a level outside the plan)."""
    try:
        return s(key)
    except KeyError:
        return ""


def book_card(x: dict, s, extra: str = "", h: int = 3) -> str:
    """A volume on a shelf: its cover, code, title and state, and the links to read it and to download it. The cover
    repeats the title link, so it is out of the order of the keyboard and of a screen reader."""
    links = [f'<a href="{x["first"]}">{html.escape(s("site.read"))}</a>']
    links += [f'<a href="{u}">{html.escape(s(f"site.{ext}"))}</a>' for ext, u in x.get("files", {}).items()]
    return (f'<li class="book">\n<a class="book-cover" href="{x["url"]}" tabindex="-1" aria-hidden="true">'
            f'{x["cover_html"]}</a>\n<div class="book-text">\n'
            f'<p class="book-code">{html.escape(x["code"])}<span>{html.escape(x.get("level_name", ""))}</span></p>\n'
            f'<h{h} class="book-title"><a href="{x["url"]}">{html.escape(x["title"])}</a></h{h}>\n'
            f'<p class="book-status">{html.escape(x["status"])}</p>\n'
            f'<p class="book-links">{" ".join(links)}{extra}</p>\n</div>\n</li>')


def stable_name(v: Volume, ext: str, lang: str = "") -> str:
    """The file name of a volume in a release without the version, so that latest/download/<name> stays valid; a
    translation adds its tag: A1-linear-algebra-vi.pdf."""
    return f"{v.code}-{v.slug}{'-' + lang.lower() if lang else ''}.{ext}"


def alternates(alts: list[Alt] | None, prefix: str, url: str, code: str = "") -> list[tuple[Alt, str]]:
    """The same page in each language of the site that has it: (language, URL)."""
    if not alts or not url.startswith(prefix):
        return []
    rest = url[len(prefix):]
    return [(a, a.prefix + rest) for a in alts if not code or a.codes is None or code in a.codes]


def head_links(pairs: list[tuple[Alt, str]], base: str) -> str:
    """The <link rel="alternate" hreflang> of a page; x-default is the first language (English)."""
    if len(pairs) < 2:
        return ""
    out = [f'<link rel="alternate" hreflang="{a.lang}" href="{base}{u}">' for a, u in pairs]
    out.append(f'<link rel="alternate" hreflang="x-default" href="{base}{pairs[0][1]}">')
    return "\n".join(out)


def switcher(alts: list[Alt] | None, pairs: list[tuple[Alt, str]], lang: str, s) -> str:
    """The links to the other languages, each in its own name: to the same page when it has one, else to the home
    page of the language. No script picks a language for the reader."""
    if not alts or len(alts) < 2:
        return ""
    have = {a.lang: u for a, u in pairs}
    links = [f'<a href="{have.get(a.lang, a.home)}" hreflang="{a.lang}" lang="{a.lang}">{html.escape(a.name)}</a>'
             for a in alts if a.lang != lang]
    return f'<nav class="langs" aria-label="{html.escape(s("site.languages"))}">{" ".join(links)}</nav>'


_ALT_LINK = re.compile(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]*)">\n?')
_ALT_A = re.compile(r'<a href="([^"]*)" hreflang="([^"]+)" lang="\2">')


def page_urls(out: str, prefix: str) -> set[str]:
    """The URL of each page that a reader wrote into `out` (a folder with index.html), for the URL path `prefix`."""
    urls = set()
    for d, _, files in os.walk(out):
        if "index.html" in files:
            rel = os.path.relpath(d, out).replace(os.sep, "/")
            urls.add(prefix if rel == "." else f"{prefix}{rel}/")
    return urls


def fix_alternates(alts: list[Alt], outs: dict[str, str]) -> int:
    """After the readers of all the languages are written (`outs`: the folder of each language by its tag), point
    each link to the same page in another language only to a page that exists. A volume can have a page in one
    language and not in the other, as the appendix Notation of a translation whose symbol tables differ from
    English. The switch of languages then links the home page of that language, and the <link rel="alternate">
    of the missing page goes away (all of them, with x-default, when fewer than two languages are left). Give back
    the number of pages changed."""
    by_lang = {a.lang: a for a in alts}
    have = {a.lang: page_urls(outs[a.lang], a.prefix) for a in alts if a.lang in outs}

    def exists(lang: str, url: str) -> bool:
        a = by_lang.get(lang)
        path = urllib.parse.urlsplit(url).path
        if a is None or lang not in have or not path.startswith(a.prefix):
            return True             # not a page of a reader: not ours to judge
        return path in have[lang]

    changed = 0
    for a in alts:
        if a.lang not in outs:
            continue
        for d, _, files in os.walk(outs[a.lang]):
            if "index.html" not in files:
                continue
            path = os.path.join(d, "index.html")
            text = open(path, encoding="utf-8").read()
            if 'hreflang="' not in text:
                continue
            new = _ALT_A.sub(lambda m: m.group(0) if exists(m.group(2), m.group(1)) else
                             f'<a href="{by_lang[m.group(2)].home}" hreflang="{m.group(2)}" lang="{m.group(2)}">',
                             text)
            links = _ALT_LINK.findall(new)
            ok = {(lang, href): exists(alts[0].lang if lang == "x-default" else lang, href) for lang, href in links}
            if not all(ok.values()):
                own = sum(1 for (lang, _), good in ok.items() if lang != "x-default" and good)
                keep = {k for k, good in ok.items() if good and own >= 2}
                new = _ALT_LINK.sub(lambda m, keep=keep: m.group(0) if (m.group(1), m.group(2)) in keep else "", new)
            if new != text:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(new)
                changed += 1
    return changed


_COVER_NOTE = re.compile(r"<!-- The cover of .*? -->\n?")


def cover_file(svg: str, v: Volume, vurl: str, out: str, prefix: str, shared: tuple[str, str] | None) -> str:
    """Write the picture of the cover of a volume; return its URL. A translated reader links the English picture
    when the two differ only in the note at the top, which names the volume by its title in the language: the
    picture is the same, and the site has one file for it."""
    if shared:
        there = os.path.join(shared[0], v.code.lower(), "cover.svg")
        try:
            with open(there, encoding="utf-8") as f:
                if _COVER_NOTE.sub("", f.read(), 1) == _COVER_NOTE.sub("", svg, 1):
                    return f"{volume_url(shared[1], v)}cover.svg"
        except OSError:
            pass
    folder = os.path.join(out, vurl[len(prefix):])
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "cover.svg"), "w", encoding="utf-8") as f:
        f.write(svg)
    return f"{vurl}cover.svg"


def run(book, out: str, layout: str = "", volumes: str = "all", prefix: str = "/read/", split_mode: str = "auto",
        downloads: str = "auto", base: str = SITE_URL, home: str = "/", alts: list[Alt] | None = None,
        splits: dict[str, dict[int, bool]] | None = None, shared: tuple[str, str] | None = None,
        after: Callable[[str], object] | None = None,
        joins: dict[str, dict[str, bool]] | None = None,
        pieces: dict[str, dict[int, list[list[str]]]] | None = None) -> tuple[list[Web], list[str]]:
    """Write the reader of a book into `out`, for the URL path `prefix`. In a site of several languages, `alts` are
    the languages (each page links the same page in the others), `home` is the home page of this language, and
    `splits` the choice of the English reader for each chapter of each volume (one page or a page for each
    section), `joins` its choice for each group of parts that may share a page (joint()), and `pieces` the sections
    on each page of each chapter (pieces_of()), so that a translated reader has the URLs of English. `shared` is the
    folder and the URL path of the English reader, written before: a figure, a style sheet or a script with the same
    bytes, or a cover with the same picture, links the English file (one copy in the site). `after` gets the folder
    of each volume when its figures are written (if it has figure files) and again when its pages are written.
    The reader also gets sitemap.xml with each of its pages (sitemap())."""
    s = book.s
    faults: list[str] = []
    want = None if volumes == "all" else {c.strip() for c in volumes.split(",")}
    chosen = [v for v in book.volumes if v.chapters and (want is None or v.code in want)]
    book.collect()
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)

    def asset(name: str, text: str) -> str:
        """Write a style sheet or a script of the reader; return its URL. When the English reader (`shared`) has
        a file of the same name and bytes, link that one: the site then has one copy."""
        if shared:
            try:
                with open(os.path.join(shared[0], name), encoding="utf-8") as f:
                    if f.read() == text:
                        return shared[1] + name
            except OSError:
                pass
        if not os.path.exists(os.path.join(out, name)):
            with open(os.path.join(out, name), "w", encoding="utf-8") as f:
                f.write(text)
        return prefix + name

    css_url = asset(codestyle.web_css_name(), codestyle.web_css())   # the style of the code, mhb/codestyle.py
    build_url = asset(BUILD_JS, BUILD_SCRIPT)
    nav_url = asset(NAV_JS, NAV_SCRIPT)

    def shelf_file(codes) -> str:
        """Write covers-<hash>.css with the cloth of these volumes; return its URL."""
        text = covers.shelf_css(codes)
        return asset(f"covers-{hashlib.sha256(text.encode()).hexdigest()[:8]}.css", text)

    # the list of volumes and the home page show the cover of each volume, so they take the cloth of each volume
    # of the series; a page of a volume takes only its own, so that a new volume in the series changes 4 pages
    # and not each page of the site
    shelf_url = shelf_file(list(book.series.volumes))

    def css_link(code: str) -> str:
        return (f'<link rel="stylesheet" href="{css_url}">\n'
                f'<link rel="stylesheet" href="{shelf_file([code]) if code else shelf_url}">\n'
                f'<script src="{build_url}" defer></script>\n'
                f'<script src="{nav_url}" defer></script>\n')
    ready = convert_all(book, chosen)
    webs = []

    def hand_over(w: Web):
        folder = os.path.join(out, w.url[len(prefix):])
        if after and os.path.isdir(folder):
            after(folder)

    for v in chosen:
        webs.append(build_volume(book, v, prefix, split_mode, out, faults, (splits or {}).get(v.code), ready, shared,
                                 (joins or {}).get(v.code), (pieces or {}).get(v.code)))
        hand_over(webs[-1])
    link_all(webs, faults)
    tpl = open(layout, encoding="utf-8").read() if layout and os.path.exists(layout) else FALLBACK
    sha, date = commit_of(book.root)
    tag = book.lang.tag if getattr(book, "lang", None) is not None else ""
    files = [stable_name(w.volume, e, tag) for w in webs for e in ("pdf", "epub")]
    have = set(files) if downloads == "yes" else set() if downloads == "no" else released(files)
    # the commit and the date of the build are not in the page: build.js puts them in the footer from
    # /version.json, so that a page whose text did not change keeps the same bytes from build to build
    repo = f'<a href="{REPO_URL}">math3-handbook</a>'
    built = html.escape(s("site.built", commit="{commit}", date="{date}"))
    footer = f'<span data-built="{built}">{s("site.built_from", repo=repo)}</span>'
    lang = book.s.lang if hasattr(book.s, "lang") else "en"
    blurbs = catalogue.blurbs(book.root) if lang == "en" else {}   # the plan is in English only
    summary = []

    def write(url: str, fields: dict[str, str], code: str = ""):
        rel = url[len(prefix):]
        d = os.path.join(out, rel)
        os.makedirs(d, exist_ok=True)
        pairs = alternates(alts, prefix, url, code)
        page = fill(tpl, {"lang": lang, "footer": footer, "edition": "main", "home": home,
                          "home_label": html.escape(s("site.home_label")),
                          "skip": html.escape(s("site.skip")), "dark": html.escape(s("site.dark")),
                          "breadcrumbs_label": html.escape(s("site.breadcrumbs")),
                          "byline": html.escape(s("site.byline", author=book.series.author)),
                          "licence": html.escape(s("site.licence")), "font": html.escape(s("site.font")),
                          "alternates": head_links(pairs, base), "languages": switcher(alts, pairs, lang, s),
                          "page_class": "", **fields})
        page = page.replace("</head>", css_link(code) + "</head>", 1)
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
            f.write(page)

    for w in webs:
        v = w.volume
        vname = f"{html.escape(v.code)} {html.escape(v.title)}"
        seq: list = [(w.url, vname)] + w.pages
        for i, pg in enumerate(w.pages):
            trail = [(s("site.home"), home), (s("site.read"), prefix), (vname, w.url)]
            if pg.chapter is not None and pg.kind != "chapter":
                head = next(x for x in w.pages if x.chapter is pg.chapter)
                trail.append((head.title_html, head.url))
            trail.append((pg.title_html, pg.url))
            where = (SOURCE_URL.replace("/blob/", "/tree/") if pg.source.endswith("/") else SOURCE_URL) + pg.source
            src = f'<p class="page-src"><a href="{where}">{s("site.page_source")}</a></p>' if pg.source else ""
            note = (f'<p class="i18n-note">{html.escape(s("i18n.unreviewed"))}</p>\n'
                    if any(x.draft for x in pg.parts) else "")
            if any(x.stale for x in pg.parts):
                en = next((u for a, u in alternates(alts, prefix, pg.url, v.code) if a.lang == "en"), "")
                read_en = html.escape(s("site.read_in_english"))
                link = f' <a href="{en}" hreflang="en" lang="en">{read_en}</a>' if en else ""
                note += f'<p class="i18n-note i18n-stale">{html.escape(s("site.page_stale"))}{link}</p>\n'
            write(pg.url, {
                "title": html.escape(f"{pg.long_text}: {v.code} {v.title}"),
                "description": meta(pg.html),
                "canonical": base + pg.url,
                "volume_code": html.escape(v.code), "volume_title": html.escape(v.title),
                "breadcrumbs": crumbs(trail), "toc": toc(w, pg, s), "toc_label": html.escape(s("site.contents")),
                "body": note + pg.html + "\n" + src,
                "pager": pager(seq[i], seq[i + 2] if i + 2 < len(seq) else None, s),
            }, v.code)
        # the page of the volume: the cover, what the volume teaches, its state, the downloads and the contents
        dl = []
        for ext in ("pdf", "epub"):
            name = stable_name(v, ext, tag)
            if name in have:
                dl.append(f'<a class="btn-quiet" href="{RELEASE_URL}{name}">{s(f"site.{ext}")}</a>')
        written = [ch for ch in v.chapters if ch.num in w.titles]
        complete = bool(written) and len(written) == total_chapters(v)
        status = (s("site.status_complete", total=len(written)) if complete
                  else s("site.status_draft", done=len(written), total=total_chapters(v)))
        tr = getattr(v, "translation", None) or {}
        whole = len(written)
        if tr.get("total"):
            # a chapter is translated when all its files are (languages.chapter_whole), as in the books of the language
            whole = sum(1 for ch in written if getattr(ch, "whole", True))
            if whole < len(written):
                status = s("site.status_translated", done=whole, total=len(written))
        level_name = word(s, f"level.{v.level}")
        shelf_label = word(s, f"shelf.{v.shelf}")
        art = cover_file(covers.art_svg(v.code, v.title, getattr(v, "yaml_rel", "") or ""), v, w.url, out, prefix,
                         shared)
        cover = covers.cover_html(v.code, v.title, level_name, art, book.series.title, book.series.author, lang)
        blurb = getattr(v, "description", "") or blurbs.get(v.code, "")
        first = w.pages[0].url if w.pages else w.url
        files_note = ""
        if not dl:
            files_note = f'<p class="vol-note">{html.escape(s("site.no_files"))}</p>\n'
        elif not complete:
            files_note = f'<p class="vol-note">{html.escape(s("site.files_draft"))} {" ".join(dl)}</p>\n'
        if dl and whole < len(written):
            part = s("site.files_partial", done=whole, total=len(written))
            files_note += f'<p class="vol-note">{html.escape(part)}</p>\n'
        actions = f'<a class="btn" href="{first}">{html.escape(s("site.start"))}</a>'
        if dl and complete:
            actions += " " + " ".join(dl)
        body = (f'<div class="vol-head">\n<div class="vol-cover">{cover}</div>\n<div class="vol-info">\n'
                f'<p class="vol-kicker">{html.escape(s("site.shelf_level", shelf=shelf_label, level=level_name))}</p>\n'
                f'<h1><span class="vol-code">{html.escape(v.code)}</span> {html.escape(v.title)}</h1>\n'
                + (f'<p class="vol-blurb">{inline_tex(blurb)}</p>\n' if blurb else "")
                + f'<p class="vol-status">{html.escape(status)}</p>\n{translation_note(v, s)}'
                f'<p class="vol-actions">{actions}</p>\n{files_note}</div>\n</div>\n'
                f'<h2>{s("site.contents")}</h2>\n{toc(w, None, s, with_head=False)}')
        write(w.url, {
            "title": html.escape(f"{v.code} {v.title}"),
            "description": (meta(inline_tex(blurb)) if blurb else html.escape(f"{v.code} {v.title}: {status}.")),
            "canonical": base + w.url, "volume_code": html.escape(v.code), "volume_title": html.escape(v.title),
            "breadcrumbs": crumbs([(s("site.home"), home), (s("site.read"), prefix), (vname, w.url)]),
            "toc": "", "toc_label": html.escape(s("site.contents")), "body": body,
            "pager": pager(None, w.pages[0] if w.pages else None, s), "page_class": "vol-page",
        }, v.code)
        summary.append({
            "code": v.code, "title": v.title, "slug": v.slug, "url": w.url, "chapters": total_chapters(v),
            "complete": complete, "status": status,
            "level": v.level, "level_name": level_name, "shelf": v.shelf, "shelf_name": shelf_label,
            "pages_planned": v.budget, "needs": list(v.prerequisites),
            "cover": art, "cover_html": cover, "blurb": blurb, "first": first,
            "written": [{"num": ch.num, "title": plain(w.titles[ch.num]), "url": f"{w.url}{ch.slug}/",
                         **({"english": True} if getattr(ch, "english", False) else {})} for ch in written],
            "files": {ext: RELEASE_URL + stable_name(v, ext, tag) for ext in ("pdf", "epub")
                      if stable_name(v, ext, tag) in have},
            "figures": len(w.figures), "pages": len(w.pages) + 1,
            **({"translated": [v.translation["total"] - v.translation.get("missing", 0), v.translation["total"]]}
               if getattr(v, "translation", None) and v.translation.get("total") else {}),
        })
        hand_over(w)
    # the volumes that come next: those of the series with no written chapter yet, then the order of writing of the
    # plan, with their titles from volume.yaml or the plan
    plan_ = catalogue.roadmap(book.root)
    started = {x["code"] for x in summary} | {x.code for x in book.volumes if x.chapters}
    upcoming = []
    for code in catalogue.next_volumes(book.root, list(book.series.volumes), started, NEXT + 4):
        x = book.volume(code)
        r = plan_.get(code, {})
        title = (x.title if x is not None else "") or str(r.get("title", ""))
        if not title:
            continue
        level = (x.level if x is not None else "") or str(r.get("level", ""))
        upcoming.append({"code": code, "title": title, "shelf": covers.shelf_of(code), "cloth": covers.cloth(code),
                         "shelf_name": word(s, f"shelf.{covers.shelf_of(code)}"),
                         "level": level, "level_name": word(s, f"level.{level}")})
    upcoming = upcoming[:NEXT]
    # the list of volumes: a shelf of covers
    items = "\n".join(book_card(x, s, h=2) for x in summary)
    write(prefix, {
        "title": html.escape(s("site.read_title")), "description": html.escape(s("site.read_intro")),
        "canonical": base + prefix, "volume_code": "", "volume_title": "",
        "breadcrumbs": crumbs([(s("site.home"), home), (s("site.read"), prefix)]),
        "toc": "", "toc_label": html.escape(s("site.contents")),
        "body": (f'<h1>{s("site.read_title")}</h1>\n<p class="read-intro">{s("site.read_intro")}</p>\n'
                 f'<ul class="books">\n{items}\n</ul>'),
        "pager": "", "page_class": "shelf-page",
    })
    with open(os.path.join(out, "volumes.json"), "w", encoding="utf-8") as f:
        json.dump({"commit": sha, "date": date, "lang": lang, "css": shelf_url, "volumes": summary,
                   "next": upcoming}, f, indent=1, ensure_ascii=False)
    with open(os.path.join(out, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(sitemap([base + prefix] + [base + u for w in webs for u in [w.url] + [pg.url for pg in w.pages]]))
    return webs, faults


def sitemap(urls: list[str]) -> str:
    """The sitemap of a reader: each of its pages once, at its canonical URL (no old URL of a section). It has no
    dates: the build does not know when the text of a page changed."""
    rows = "\n".join(f"  <url><loc>{html.escape(u)}</loc></url>" for u in dict.fromkeys(urls))
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' \
           f"{rows}\n</urlset>\n"
