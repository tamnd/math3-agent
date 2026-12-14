"""mhb site: build, check and deploy the website of Math 3.0 from a checkout of tamnd/math3.

    mhb site build  [--site DIR] [--check]   assemble DIR/public/ from shell/ and site/, render the math, check
    mhb site check  [--site DIR]             check DIR/public/ as it is, and that shell/index.html is current
    mhb site gen    [--site DIR] [--check]   write the computed figures of the home page into shell/index.html
    mhb site deploy [--site DIR] [--no-build] [--dry-run]
                                             build, check and deploy DIR/public/ with wrangler
    mhb site pages  [--site DIR] [--root HANDBOOK] [--out DIR] [--volume all] [--split auto] [--downloads auto]
                                             write the web reader of the handbook into DIR/site/read/ (reader.py)
    mhb site sync   [--site DIR] [--root HANDBOOK | --ref main] [--no-build]
                                             the handbook at a ref, its figures, the reader, site/version.json,
                                             then build --check, with each page marked with the build (stamp.py)

`mhb publish` (mhb/publish.py) runs the same functions: sync() after the fetch of gitsync.py, then deploy().

The site checkout holds only the static sources (shell/ and wrangler.jsonc). The tools are the files of site/ in
this repository (in an installed wheel, mhb/assets/site/): build.sh, deploy.sh, gen.py, check_site.py, tex.mjs and
the package files of KaTeX. Each one also runs without mhb, with the site folder as its argument. Without --site
the folder is $MATH3_SITE, else the current folder.
"""

from __future__ import annotations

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


def build(site: str, check: bool = False, build_id: str = "") -> int:
    """Assemble public/ with build.sh; with build_id, mark each page with it (stamp.py); with check, run check()."""
    rc = run(["bash", tool("build.sh"), site])
    if rc:
        return rc
    if build_id:
        from . import stamp
        n = stamp.mark_pages(os.path.join(site, "public"), build_id)
        print(f"marked {n} pages with the build {build_id}", file=sys.stderr)
    return checks(site) if check else 0


def check(site: str) -> int:
    return checks(site)


def checks(site: str) -> int:
    """The checks of public/: the home page figures are current (gen.py), the links, anchors and text rules
    (check_site.py), and the Content-Security-Policy of _headers allows what each page loads (csp.py)."""
    from . import csp
    if not os.path.isdir(os.path.join(site, "public")):
        raise SystemExit(f"mhb: {site}/public does not exist; run mhb site build first")
    a = run([sys.executable, tool("gen.py"), "--check", site])
    b = run([sys.executable, tool("check_site.py"), os.path.join(site, "public")])
    faults = csp.check_tree(os.path.join(site, "public"))
    for f in faults:
        print(f"csp: {f}")
    print(f"CSP: {len(faults)} faults", file=sys.stderr)
    return 1 if a or b or faults else 0


def gen(site: str, check_only: bool = False) -> int:
    return run([sys.executable, tool("gen.py"), *(["--check"] if check_only else []), site])


def deploy(site: str, no_build: bool = False, dry_run: bool = False) -> int:
    """Deploy public/ with wrangler (deploy.sh). With dry_run, wrangler checks the settings and uploads nothing."""
    return run(["bash", tool("deploy.sh"), *(["--no-build"] if no_build else []), *(["--dry-run"] if dry_run else []),
                site])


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


def pages(args, site: str) -> int:
    from .__main__ import find_root
    root = handbook(args.root, args.ref) if args.cmd_action == "sync" else find_root(args.root)
    return write_pages(root, site, volume=getattr(args, "volume", "all"), split=getattr(args, "split", "auto"),
                       downloads=getattr(args, "downloads", "auto"), out=getattr(args, "out", ""),
                       layout=getattr(args, "layout", ""), draw=args.cmd_action == "sync")


def sync(site: str, root: str, volume: str = "all", split: str = "auto", downloads: str = "auto",
         build_site: bool = True, data: dict | None = None) -> int:
    """The steps of `mhb site sync` after the fetch, which `mhb publish` runs too: the figures and the reader of
    the handbook in `root`, site/version.json, then the build of public/ with the pages marked, and its checks."""
    from . import stamp
    rc = write_pages(root, site, volume=volume, split=split, downloads=downloads, draw=True)
    if rc or not build_site:
        return rc
    data = data or stamp.info(_head(root), _head(site))
    stamp.write_version(site, data)
    return build(site, check=True, build_id=data["build"])


def _head(folder: str) -> str:
    r = subprocess.run(["git", "-C", folder, "rev-parse", "HEAD"], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def write_pages(root: str, site: str, volume: str = "all", split: str = "auto", downloads: str = "auto",
                out: str = "", layout: str = "", draw: bool = False) -> int:
    """Write the web reader of the handbook in `root` into <site>/site/read/ (or `out`). With draw, first draw the
    figures of all volumes (the cache keeps those that did not change)."""
    from . import reader
    from .book import Book
    if not os.path.isdir(os.path.join(root, "content")):
        raise SystemExit(f"mhb: {root} has no content/ folder; give the handbook with --root")
    if draw:
        from . import figs
        drawn, failed = figs.run(root, "all")
        print(f"{drawn} figures drawn, {len(failed)} failed", file=sys.stderr)
    out = os.path.abspath(out) if out else os.path.join(site, "site", "read")
    layout = layout or os.path.join(site, "shell", "layout", "page.html")
    book = Book(root)
    try:
        webs, faults = reader.run(book, out, layout, volumes=volume, split_mode=split, downloads=downloads)
    except reader.Fault as e:
        print(f"mhb: {e}", file=sys.stderr)
        return 1
    for w in webs:
        print(f"{w.volume.code} {w.volume.title}: {len(w.pages) + 1} pages, {len(w.figures)} figures, {w.url}",
              file=sys.stderr)
    if not webs:
        print("no volume has a written chapter; the reader lists none", file=sys.stderr)
    for f in faults:
        print(f, file=sys.stderr)
    bad = [f for f in faults if not f.startswith("warning:")]
    return 1 if bad else 0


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
    g.add_argument("--check", action="store_true", help="fail when shell/index.html is not current")
    d = acts.add_parser("deploy", help="build, check and deploy with wrangler")
    d.add_argument("--site", **site)
    d.add_argument("--no-build", action="store_true", help="deploy public/ as it is")
    d.add_argument("--dry-run", action="store_true", help="let wrangler check the settings, and upload nothing")
    p = acts.add_parser("pages", parents=[common], help="write the web reader of the handbook into site/read/")
    p.add_argument("--site", **site)
    p.add_argument("--out", default="", help="the output folder (default <site>/site/read)")
    p.add_argument("--layout", default="", help="the page template (default <site>/shell/layout/page.html)")
    p.add_argument("--volume", default="all")
    p.add_argument("--split", choices=("auto", "section", "chapter"), default="auto",
                   help="a page for each section, for each chapter, or by the length of the sections")
    p.add_argument("--downloads", choices=("auto", "yes", "no"), default="auto",
                   help="link the PDF and EPUB of the latest release: when it has them, always, or never")
    y = acts.add_parser("sync", parents=[common], help="the handbook at a ref, its figures and the reader, then build")
    y.add_argument("--site", **site)
    y.add_argument("--ref", default="main", help="the branch, tag or commit of math3-handbook (default main)")
    y.add_argument("--volume", default="all")
    y.add_argument("--split", choices=("auto", "section", "chapter"), default="auto")
    y.add_argument("--downloads", choices=("auto", "yes", "no"), default="auto")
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
                    build_site=not args.no_build)
    if args.action == "build":
        return build(site, args.check)
    if args.action == "check":
        return check(site)
    if args.action == "gen":
        return gen(site, args.check)
    if not args.no_build and (rc := build(site, check=True)):
        return rc
    return deploy(site, no_build=True, dry_run=args.dry_run)
