"""mhb site: build, check and deploy the website of Math 3.0 from a checkout of tamnd/math3.

    mhb site build  [--site DIR] [--check]   assemble DIR/public/ from shell/ and site/, render the math, check
    mhb site check  [--site DIR]             check DIR/public/, and that the computed parts of shell/ are current
    mhb site gen    [--site DIR] [--check]   write the computed figures and tables into the pages of shell/
    mhb site deploy [--site DIR] [--no-build] [--dry-run]
                                             build, check, pack (pack.py) and deploy DIR/public/ with wrangler; with
                                             MHB_SHELVES=1, split it and deploy one site for each shelf (shelves.py)
    mhb site shelves [--site DIR]            split the built DIR/public/ into the main site and DIR/shelves/<letter>/
    mhb site pages  [--site DIR] [--root HANDBOOK] [--out DIR] [--volume all] [--split auto] [--downloads auto]
                    [--lang all|en]          write the web reader of the handbook into DIR/site/read/ (reader.py), and
                                             of each active language into DIR/site/<folder>/read/
    mhb site sync   [--site DIR] [--root HANDBOOK | --ref main] [--lang all|en] [--no-build]
                                             the handbook at a ref, its figures, the readers, site/version.json,
                                             then build --check, with each page marked with the build (stamp.py)

`mhb publish` (mhb/publish.py) runs the same functions: sync() after the fetch of gitsync.py, then deploy().

The site checkout holds only the static sources (shell/ and wrangler.jsonc). The tools are the files of site/ in
this repository (in an installed wheel, mhb/assets/site/): build.sh, deploy.sh, gen.py, check_site.py, tex.mjs (with
texrender.mjs), the package files of KaTeX, pack.py and worker.js. Each one also runs without mhb, with the site
folder as its argument.
Without --site the folder is $MATH3_SITE, else the current folder.

The languages. English is at / and /read/. Each language of i18n/languages.yaml in the state active or released has
its reader under its `url` (/vi/read/ for Vietnamese), with the volumes that have at least one translated file. A
file with no translation is there in English, with a note; a page from a draft says that no reviewer has read it.
The translated pages have the URLs of English below the path of the language (the English reader decides which
chapters are on one page), each page links the same page in the other languages (hreflang, with English as
x-default) and in a list of the languages by their own names, and nothing sends a reader to a language by itself.
The home page of a language is shell/<folder>/index.html of the site; build.sh (with home.py) fills its shelf of
covers from site/<folder>/read/volumes.json, and the row of volumes to come from the English one.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

from .paths import asset


def tool(name: str) -> str:
    return asset("site", name)


def site_dir(arg: str) -> str:
    d = os.path.abspath(arg or os.environ.get("MATH3_SITE") or ".")
    if not os.path.isdir(os.path.join(d, "shell")):
        raise SystemExit(f"mhb: {d} has no shell/ folder; give the checkout of tamnd/math3 with --site")
    return d


def run(cmd: list[str]) -> int:
    env = dict(os.environ, PYTHON=sys.executable)
    return subprocess.run(cmd, env=env).returncode


def build(site: str, check: bool = False, build_id: str = "", root: str = "", move: bool = False) -> int:
    """Assemble public/ with build.sh; with build_id, mark with it the pages that the check after a deploy fetches
    (stamp.py); with check, run check(). With move, build.sh moves the generated pages into public/ (build.sh
    --move): the disk holds one copy of the site."""
    rc = run(["bash", tool("build.sh"), *(["--move"] if move else []), site])
    if rc:
        return rc
    if build_id:
        from . import publish, stamp
        paths = ["/", *publish.reader_paths(site)]
        n = stamp.mark_pages(os.path.join(site, "public"), build_id, paths)
        print(f"marked {n} pages with the build {build_id} ({', '.join(paths)}); the other pages keep their bytes",
              file=sys.stderr)
    return checks(site, root) if check else 0


def check(site: str, root: str = "") -> int:
    return checks(site, root)


def checks(site: str, root: str = "") -> int:
    """The checks of public/: the home page figures are current (gen.py), the links, anchors and text rules
    (check_site.py), and the Content-Security-Policy of _headers allows what each page loads (csp.py)."""
    from . import csp
    if not os.path.isdir(os.path.join(site, "public")):
        raise SystemExit(f"mhb: {site}/public does not exist; run mhb site build first")
    from concurrent.futures import ThreadPoolExecutor
    cache = os.path.join(os.path.dirname(csp.check_cache()), "pages.json")
    with ThreadPoolExecutor(2) as pool:                  # the two scripts run while the CSP check runs here
        a = pool.submit(run, [sys.executable, tool("gen.py"), "--check", site])
        b = pool.submit(run, [sys.executable, tool("check_site.py"), *(["--handbook", root] if root else []),
                              "--cache", cache, os.path.join(site, "public")])
        faults = csp.check_tree(os.path.join(site, "public"), cache=csp.check_cache())
        a, b = a.result(), b.result()
    for f in faults:
        print(f"csp: {f}")
    print(f"CSP: {len(faults)} faults", file=sys.stderr)
    return 1 if a or b or faults else 0


def gen(site: str, check_only: bool = False) -> int:
    return run([sys.executable, tool("gen.py"), *(["--check"] if check_only else []), site])


def pack(site: str) -> int:
    """Put the pages of each chapter of the reader in public/ into one pack (site/pack.py), unless MHB_PACK=0 or the
    wrangler.jsonc of the site names no Worker. deploy.sh does it too, before wrangler."""
    return run([sys.executable, tool("pack.py"), os.path.join(site, "public")])


def unpack(site: str) -> int:
    """Put the pages of the packs in public/ back into their index.html files (site/pack.py --unpack)."""
    return run([sys.executable, tool("pack.py"), "--unpack", os.path.join(site, "public")])


def pack_module():
    """site/pack.py as a module: read() and index() of a pack."""
    return module("pack")


def module(name: str):
    """A script of site/ as a module."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"mhb_site_{name}", tool(f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def deploy(site: str, no_build: bool = False, dry_run: bool = False) -> int:
    """Deploy public/ with wrangler (deploy.sh). With dry_run, wrangler checks the settings and uploads nothing."""
    return run(["bash", tool("deploy.sh"), *(["--no-build"] if no_build else []), *(["--dry-run"] if dry_run else []),
                site])


def split(site: str) -> int:
    """Split public/ into the main site and the site of each shelf (shelves.py), in a process of its own, so that
    squeeze.py keeps the pages compressed on the disk of a Mac while it writes them."""
    return run([sys.executable, tool("squeeze.py"), "--during", site, "--",
                sys.executable, "-m", "mhb.shelves", "split", site])


def deploy_shelves(site: str, dry_run: bool = False) -> int:
    """`mhb site deploy` with MHB_SHELVES=1: split public/ when it is not split, check, and deploy each site."""
    from . import publish, shelves
    os.environ["MHB_PACK"] = "0"                          # a page in a pack needs Worker code
    if not shelves.load(site)[0] and (rc := split(site)):
        return rc
    faults = (shelves.check(site, int(os.environ.get("MHB_ASSET_MAX") or publish.ASSET_MAX))
              or shelves.deploy(site, dry_run))
    for f in faults:
        print(f"mhb: {f}", file=sys.stderr)
    return 1 if faults else 0


HANDBOOK = "https://github.com/tamnd/math3-handbook"


def handbook(arg: str, ref: str) -> str:
    """The handbook: the folder given, else a clone of tamnd/math3-handbook at the ref in ~/.cache/mhb/handbook."""
    if arg:
        return os.path.abspath(arg)
    from . import gitsync
    d = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "mhb", "handbook")
    # The clone belongs to mhb, and `mhb figs` redraws the pictures in it, so a checkout drops what changed.
    try:
        gitsync.fetch_clean(HANDBOOK, d, ref)
    except gitsync.GitError as e:
        raise SystemExit(f"mhb: {e}") from e
    return d


def site_languages(root: str, which: str = "all") -> list:
    """The languages of the site besides English: those in the state active or released, unless `which` is en."""
    from . import languages

    if which == "en":
        return []
    out = [x for x in languages.load(root)[1:] if x.state in ("active", "released")]
    if which != "all":
        want = {t.strip().lower() for t in which.split(",")}
        out = [x for x in out if x.tag.lower() in want or x.folder in want]
    return out


def pages(args, site: str) -> int:
    from .__main__ import find_root
    root = handbook(args.root, args.ref) if args.cmd_action == "sync" else find_root(args.root)
    return write_pages(root, site, volume=getattr(args, "volume", "all"), split=getattr(args, "split", "auto"),
                       downloads=getattr(args, "downloads", "auto"), out=getattr(args, "out", ""),
                       layout=getattr(args, "layout", ""), draw=args.cmd_action == "sync",
                       lang=getattr(args, "lang", "all"))


def sync(site: str, root: str, volume: str = "all", split: str = "auto", downloads: str = "auto",
         build_site: bool = True, data: dict | None = None, lang: str = "all", move: bool = False) -> int:
    """The steps of `mhb site sync` after the fetch, which `mhb publish` runs too: the figures and the reader of
    the handbook in `root`, site/version.json, then the build of public/ with the pages marked, and its checks."""
    from . import stamp
    rc = write_pages(root, site, volume=volume, split=split, downloads=downloads, draw=True, lang=lang)
    if rc or not build_site:
        return rc
    data = data or stamp.info(_head(root), _head(site))
    stamp.write_version(site, data)
    return build(site, check=True, build_id=data["build"], root=root, move=move)


def _head(folder: str) -> str:
    r = subprocess.run(["git", "-C", folder, "rev-parse", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def write_pages(root: str, site: str, volume: str = "all", split: str = "auto", downloads: str = "auto",
                out: str = "", layout: str = "", draw: bool = False, lang: str = "all") -> int:
    """Write the web reader of the handbook in `root` into <site>/site/read/ (or `out`), and the reader of each other
    language of the site into <site>/site/<folder>/read/. With draw, first draw the figures of all volumes, in English
    and with the labels of each language (the cache keeps those that did not change)."""
    from . import languages, reader
    from .book import Book
    if not os.path.isdir(os.path.join(root, "content")):
        raise SystemExit(f"mhb: {root} has no content/ folder; give the handbook with --root")
    langs = site_languages(root, lang)
    lang_failed = draw_figures(root, langs) if draw else []
    out = os.path.abspath(out) if out else os.path.join(site, "site", "read")
    layout = layout or os.path.join(site, "shell", "layout", "page.html")
    want = None if volume == "all" else {c.strip() for c in volume.split(",")}
    book = Book(root)
    others = []
    for x in langs:
        tb = Book(root, x.tag)
        codes = {v.code for v in tb.volumes if v.chapters and (want is None or v.code in want)
                 and v.translation.get("total", 0) > v.translation.get("missing", 0)}
        if codes:
            others.append((x, tb, codes))
    english = languages.load(root)[0]
    alts = [reader.Alt(english.tag, english.name, "/read/", "/")] + [
        reader.Alt(x.tag, x.name, f"{x.url}read/", x.url, codes) for x, _, codes in others]
    squeeze = module("squeeze").squeeze                  # on a Mac: the pages take a quarter of the space
    kw = {"split_mode": split, "downloads": downloads, "alts": alts if others else None, "after": squeeze}
    bad = False
    try:
        webs, faults = reader.run(book, out, layout, volumes=volume, **kw)
        bad = report(webs, faults) or bad
        moved = [m for w in webs for m in w.moved]
        splits = {w.volume.code: w.splits for w in webs}
        joins = {w.volume.code: w.joined for w in webs}
        pieces = {w.volume.code: w.pieces for w in webs}
        relocated = [m for w in webs for m in w.relocated]
        relocated_all = list(relocated)          # English first, then each language, each in the order of the volumes
        outs = {english.tag: out}
        for x, tb, codes in others:
            lout = os.path.join(os.path.dirname(out), x.url.strip("/"), "read")
            webs, faults = reader.run(tb, lout, layout, volumes=",".join(sorted(codes)), prefix=f"{x.url}read/",
                                      home=x.url, splits=splits, shared=(out, "/read/"), joins=joins,
                                      pieces=pieces, **kw)
            bad = report(webs, faults, x.tag) or bad
            moved += [m for w in webs for m in w.moved]
            relocated_all += [m for w in webs for m in w.relocated]
            outs[x.tag] = lout
        # the old pages of the notes and the summary of a chapter go to their place on the chapter page, those of
        # the parts on a joined page (reader.joint()) to theirs on it, and those of as many sections on the page of
        # another section as fit to their anchors; build.sh copies <site>/site/_redirects into public/
        with open(os.path.join(os.path.dirname(out), "_redirects"), "w", encoding="utf-8") as f:
            f.write(reader.redirects(["/read/"] + [f"{x.url}read/" for x, _, _ in others], moved, relocated_all))
        ruled = len(reader.section_rules(moved, relocated_all))
        print(f"_redirects: {len(moved)} static rules for the parts on a joined page and {ruled} for the sections on "
              f"the page of another section (at most {reader.STATIC_RULES}, {reader.SPARE_RULES} kept free)",
              file=sys.stderr)
        # the map of the 404 page of the site (site/moved.js) for each old URL of a section on the page of another
        # section, at /read/moved.json (the URLs of each language are those of English)
        if relocated:
            with open(os.path.join(out, "moved.json"), "w", encoding="utf-8") as f:
                json.dump(reader.moved_map(relocated), f, sort_keys=True, separators=(",", ":"))
                f.write("\n")
        print(f"moved.json: {len(relocated)} sections on the page of another section (MHB_JOIN_KB); "
              f"{len(relocated_all) - ruled} old URLs of all languages have no rule in _redirects and go through the "
              "404 page", file=sys.stderr)
        if others:
            n = reader.fix_alternates(alts, outs)
            if n:
                print(f"{n} pages link the home page of a language that has no such page", file=sys.stderr)
    except reader.Fault as e:
        print(f"mhb: {e}", file=sys.stderr)
        return 1
    if lang_failed:
        print(f"mhb: {len(lang_failed)} pictures with the labels of a language failed to draw, so their pages show "
              f"the committed picture or the English one: {', '.join(lang_failed)}", file=sys.stderr)
    return 1 if bad or lang_failed else 0


def draw_figures(root: str, langs) -> list[str]:
    """Draw the figures of all volumes, in English and with the labels of each language of `langs` (the cache keeps
    those that did not change). Give back the pictures of a language that failed, as "vi: Z0/z0-pairs": the page of
    such a figure shows an older picture or the English one, so the pages are not deployed. A failed English
    picture keeps the committed one beside its program, as before."""
    from . import figs, pool
    drawn, failed = figs.run(root, "all", jobs=pool.fig_jobs())
    print(f"{drawn} figures drawn, {len(failed)} failed", file=sys.stderr)
    bad = []
    for x in langs:
        drawn, failed = figs.run(root, "all", jobs=pool.fig_jobs(), lang=x.tag)
        print(f"{drawn} figures drawn with the labels of {x.tag}, {len(failed)} failed", file=sys.stderr)
        bad += [f"{x.tag}: {f}" for f in failed]
    return bad


def report(webs, faults, tag: str = "") -> bool:
    """Print what the reader wrote; give back True when it has faults (warnings are not faults)."""
    who = f"{tag}: " if tag else ""
    for w in webs:
        how = [f"{len(w.inline)} in the page"] if w.inline else []
        how += [f"{len(w.shared)} the same as in English, linked there"] if w.shared else []
        how_text = f" ({', '.join(how)})" if how else ""
        print(f"{who}{w.volume.code} {w.volume.title}: {len(w.pages) + 1} pages, {len(w.figures)} figures{how_text}, "
              f"{w.url}", file=sys.stderr)
    if not webs:
        print(f"{who}no volume has a written chapter; the reader lists none", file=sys.stderr)
    for f in faults:
        print(f"{who}{f}", file=sys.stderr)
    return any(not f.startswith("warning:") for f in faults)


def add_parser(sub, common) -> None:
    s = sub.add_parser("site", parents=[common], help="build, check and deploy the website (tamnd/math3)")
    acts = s.add_subparsers(dest="action", required=True)
    site = {"default": "", "help": "the checkout of tamnd/math3 (default: $MATH3_SITE, else the current folder)"}
    b = acts.add_parser("build", help="assemble public/, render the math with KaTeX")
    b.add_argument("--site", **site)
    b.add_argument("--check", action="store_true", help="then check the output")
    c = acts.add_parser("check", help="check public/ as it is")
    c.add_argument("--site", **site)
    g = acts.add_parser("gen", help="write the computed figures of the home page")
    g.add_argument("--site", **site)
    g.add_argument("--check", action="store_true", help="fail when a computed part of shell/ is not current")
    d = acts.add_parser("deploy", help="build, check and deploy with wrangler")
    d.add_argument("--site", **site)
    d.add_argument("--no-build", action="store_true", help="deploy public/ as it is")
    d.add_argument("--dry-run", action="store_true", help="let wrangler check the settings, and upload nothing")
    h = acts.add_parser("shelves", help="split the built public/ into the main site and one site for each shelf")
    h.add_argument("--site", **site)
    p = acts.add_parser("pages", parents=[common], help="write the web reader of the handbook into site/read/")
    p.add_argument("--site", **site)
    p.add_argument("--out", default="", help="the output folder (default <site>/site/read)")
    p.add_argument("--layout", default="", help="the page template (default <site>/shell/layout/page.html)")
    p.add_argument("--volume", default="all")
    p.add_argument("--split", choices=("auto", "section", "chapter"), default="auto",
                   help="a page for each section, for each chapter, or by the length of the sections")
    p.add_argument("--downloads", choices=("auto", "yes", "no"), default="auto",
                   help="link the PDF and EPUB of the latest release: when it has them, always, or never")
    p.add_argument("--lang", default="all",
                   help="all: English and each active language (default); en: English only; or a list of tags")
    y = acts.add_parser("sync", parents=[common], help="the handbook at a ref, its figures and the reader, then build")
    y.add_argument("--site", **site)
    y.add_argument("--ref", default="main", help="the branch, tag or commit of math3-handbook (default main)")
    y.add_argument("--volume", default="all")
    y.add_argument("--split", choices=("auto", "section", "chapter"), default="auto")
    y.add_argument("--downloads", choices=("auto", "yes", "no"), default="auto")
    y.add_argument("--lang", default="all",
                   help="all: English and each active language (default); en: English only; or a list of tags")
    y.add_argument("--no-build", action="store_true", help="write the pages only")


def cmd_site(args) -> int:
    site = site_dir(args.site)
    args.root = getattr(args, "root", "")
    args.cmd_action = args.action
    if args.action == "pages":
        return pages(args, site)
    if args.action == "sync":
        root = handbook(args.root, args.ref)
        return sync(site, root, volume=args.volume, split=args.split, downloads=args.downloads,
                    build_site=not args.no_build, lang=args.lang)
    if args.action == "build":
        return build(site, args.check, root=args.root)
    if args.action == "check":
        return check(site, args.root)
    if args.action == "gen":
        return gen(site, args.check)
    if args.action == "shelves":
        return split(site)
    if not args.no_build and (rc := build(site, check=True, root=args.root)):
        return rc
    from . import shelves
    if shelves.on():
        return deploy_shelves(site, args.dry_run)
    return deploy(site, no_build=True, dry_run=args.dry_run)
