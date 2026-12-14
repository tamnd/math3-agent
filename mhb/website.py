"""mhb site: build, check and deploy the website of Math 3.0 from a checkout of tamnd/math3.

    mhb site build  [--site DIR] [--check]   assemble DIR/public/ from shell/ and site/, render the math, check
    mhb site check  [--site DIR]             check DIR/public/ as it is, and that shell/index.html is current
    mhb site gen    [--site DIR] [--check]   write the computed figures of the home page into shell/index.html
    mhb site deploy [--site DIR] [--no-build] build, check and deploy DIR/public/ with wrangler
    mhb site pages  [--site DIR] [--root HANDBOOK] [--out DIR] [--volume all] [--split auto] [--downloads auto]
                                             write the web reader of the handbook into DIR/site/read/ (reader.py)
    mhb site sync   [--site DIR] [--root HANDBOOK | --ref main] [--no-build]
                                             the handbook at a ref, its figures, the reader, then build --check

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


def build(site: str, check: bool = False) -> int:
    return run(["bash", tool("build.sh"), *(["--check"] if check else []), site])


def check(site: str) -> int:
    if not os.path.isdir(os.path.join(site, "public")):
        raise SystemExit(f"mhb: {site}/public does not exist; run mhb site build first")
    a = run([sys.executable, tool("gen.py"), "--check", site])
    b = run([sys.executable, tool("check_site.py"), os.path.join(site, "public")])
    return 1 if a or b else 0


def gen(site: str, check_only: bool = False) -> int:
    return run([sys.executable, tool("gen.py"), *(["--check"] if check_only else []), site])


def deploy(site: str, no_build: bool = False) -> int:
    return run(["bash", tool("deploy.sh"), *(["--no-build"] if no_build else []), site])


HANDBOOK = "https://github.com/tamnd/math3-handbook"


def handbook(arg: str, ref: str) -> str:
    """The handbook: the folder given, else a clone of tamnd/math3-handbook at the ref in ~/.cache/mhb/handbook."""
    if arg:
        return os.path.abspath(arg)
    d = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "mhb", "handbook")
    if not os.path.isdir(os.path.join(d, ".git")):
        subprocess.run(["git", "clone", "-q", HANDBOOK, d], check=True)
    subprocess.run(["git", "-C", d, "fetch", "-q", "--tags", "origin", ref], check=True)
    # The clone belongs to mhb, and `mhb figs` redraws the pictures in it, so a checkout drops what changed.
    subprocess.run(["git", "-C", d, "checkout", "-q", "--force", "--detach", "FETCH_HEAD"], check=True)
    subprocess.run(["git", "-C", d, "clean", "-q", "-d", "--force"], check=True)
    sha = subprocess.run(["git", "-C", d, "log", "-1", "--format=%h %cs %s"], capture_output=True, text=True).stdout
    print(f"handbook at {ref}: {sha.strip()}", file=sys.stderr)
    return d


def pages(args, site: str) -> int:
    from . import reader
    from .__main__ import find_root
    from .book import Book
    root = handbook(args.root, args.ref) if args.cmd_action == "sync" else find_root(args.root)
    if not os.path.isdir(os.path.join(root, "content")):
        raise SystemExit(f"mhb: {root} has no content/ folder; give the handbook with --root")
    if args.cmd_action == "sync":
        from . import figs
        drawn, failed = figs.run(root, "all")
        print(f"{drawn} figures drawn, {len(failed)} failed", file=sys.stderr)
    out = os.path.abspath(args.out) if getattr(args, "out", "") else os.path.join(site, "site", "read")
    layout = getattr(args, "layout", "") or os.path.join(site, "shell", "layout", "page.html")
    book = Book(root)
    try:
        webs, faults = reader.run(book, out, layout, volumes=getattr(args, "volume", "all"),
                                  split_mode=getattr(args, "split", "auto"),
                                  downloads=getattr(args, "downloads", "auto"))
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
        rc = pages(args, site)
        if rc or args.no_build:
            return rc
        return build(site, check=True)
    if args.action == "build":
        return build(site, args.check)
    if args.action == "check":
        return check(site)
    if args.action == "gen":
        return gen(site, args.check)
    return deploy(site, args.no_build)
