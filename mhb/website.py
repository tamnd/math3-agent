"""mhb site: build, check and deploy the website of Math 3.0 from a checkout of tamnd/math3.

    mhb site build  [--site DIR] [--check]   assemble DIR/public/ from shell/ and site/, render the math, check
    mhb site check  [--site DIR]             check DIR/public/ as it is, and that shell/index.html is current
    mhb site gen    [--site DIR] [--check]   write the computed figures of the home page into shell/index.html
    mhb site deploy [--site DIR] [--no-build] build, check and deploy DIR/public/ with wrangler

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


def cmd_site(args) -> int:
    site = site_dir(args.site)
    if args.action == "build":
        return build(site, args.check)
    if args.action == "check":
        return check(site)
    if args.action == "gen":
        return gen(site, args.check)
    return deploy(site, args.no_build)
