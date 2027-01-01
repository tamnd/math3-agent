"""Tests of mhb site: the tools are in the package, the folder of the site is checked, and gen runs on a site.

    uv run pytest tests/test_website.py
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys

import pytest

from mhb import website
from mhb.__main__ import main


def test_the_tools_are_there():
    for name in ("build.sh", "deploy.sh", "publish.sh", "gen.py", "check_site.py", "tex.mjs", "texrender.mjs",
                 "texcheck.mjs", "package.json", "package-lock.json", "moved.js"):
        assert os.path.isfile(website.tool(name)), name


def test_a_folder_without_shell_is_refused(tmp_path):
    with pytest.raises(SystemExit, match="no shell/ folder"):
        main(["site", "check", "--site", str(tmp_path)])
    assert main(["site", "nothing"]) == 2


def test_gen_writes_the_marked_parts(tmp_path, capsys):
    shell = tmp_path / "shell"
    shell.mkdir()
    (shell / "about").mkdir()
    (shell / "map").mkdir()
    (shell / "layout").mkdir()

    def marked(*names):
        return "".join(f"<!-- gen:{n} -->old<!-- /gen:{n} -->\n" for n in names)
    # the parts may be on any page of the shell; a template of the builder is left alone
    (shell / "about" / "index.html").write_text(marked("linear-map", "linear-map-readout", "riemann"))
    (shell / "map" / "index.html").write_text(marked("shelf-map"))
    (shell / "layout" / "page.html").write_text(marked("riemann-readout"))
    assert main(["site", "gen", "--site", str(tmp_path)]) == 1          # riemann-readout is on no page
    assert main(["site", "gen", "--check", "--site", str(tmp_path)]) == 1
    (shell / "index.html").write_text(marked("riemann-readout"))
    assert main(["site", "gen", "--check", "--site", str(tmp_path)]) == 1
    assert main(["site", "gen", "--site", str(tmp_path)]) == 0
    assert main(["site", "gen", "--check", "--site", str(tmp_path)]) == 0
    for page in ("index.html", "about/index.html", "map/index.html"):
        assert "-->old<!--" not in (shell / page).read_text()
    assert "-->old<!--" in (shell / "layout" / "page.html").read_text()


def test_publish_runs_from_a_copy(tmp_path):
    """site/publish.sh runs mhb from a copy of the committed files, so a checkout that moves to another release
    during a publish does not mix two versions (the handbook deploy of 2026-12-15 stopped with "no message
    'site.download'": the Python of 0.2.8 read the strings.yaml of 0.2.9). The copy is gone at the end."""
    import shutil
    import subprocess
    repo = os.path.dirname(os.path.dirname(website.tool("publish.sh")))
    if not (shutil.which("uv") and shutil.which("git") and os.path.isdir(os.path.join(repo, ".git"))):
        pytest.skip("needs uv and a git checkout")
    env = {**os.environ, "TMPDIR": str(tmp_path)}
    r = subprocess.run(["bash", website.tool("publish.sh"), "--help"], capture_output=True, text=True, env=env)
    assert r.returncode == 0 and "usage: mhb publish" in r.stdout
    assert f"copied to {tmp_path}/mhb-publish." in r.stderr
    assert not [n for n in os.listdir(tmp_path) if n.startswith("mhb-publish.")]


def test_the_check_of_the_site_reads_the_ids_of_its_own_pages_only(tmp_path):
    """A fragment of a link to another site is not an id of the page that has the link."""
    page = ('<!doctype html><html lang="en"><head><title>T</title></head><body><main id="top">'
            '<a href="https://example.org/#/g/game">a game</a> <a href="#top">top</a> {}</main></body></html>')
    (tmp_path / "index.html").write_text(page.format(""), encoding="utf-8")
    run = [sys.executable, website.tool("check_site.py"), str(tmp_path)]
    out = subprocess.run(run, capture_output=True, text=True)
    assert out.returncode == 0, out.stdout
    (tmp_path / "index.html").write_text(page.format('<a href="#nothing">no</a>'), encoding="utf-8")
    out = subprocess.run(run, capture_output=True, text=True)
    assert out.returncode == 1 and "the link #nothing names no id of its page" in out.stdout


def test_the_check_of_the_site_refuses_style_attributes_and_leaves_the_words_of_the_reader_to_mhb_check(tmp_path):
    """A style attribute outside KaTeX is a fault, also one that only sets a colour (the covers and the spines take
    their colours from classes). The banned words are faults on the pages of the site, but not on the pages of the
    reader: their text is the text of the handbook, which `mhb check` checks. v0.1.9 stopped after the build of all
    the books on 132 style attributes and on "alone" in two titles of pitfalls."""
    page = ('<!doctype html><html lang="en"><head><title>T</title></head><body><main>{}</main></body></html>')
    run = [sys.executable, website.tool("check_site.py"), str(tmp_path)]

    def check(rel: str, body: str) -> subprocess.CompletedProcess:
        for f in tmp_path.rglob("*.html"):
            f.unlink()
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(page.format(body), encoding="utf-8")
        return subprocess.run(run, capture_output=True, text=True)

    assert check("index.html", '<span class="cover shelf-S cloth-S1">S1</span>').returncode == 0
    out = check("index.html", '<span class="cover" style="--cloth:#873222">S1</span>')
    assert out.returncode == 1 and "style attribute on <span>" in out.stdout
    out = check("read/s1/index.html", '<li class="spine" style="--cloth:#0A403D">A1</li>')
    assert out.returncode == 1 and "style attribute on <li>" in out.stdout
    pitfall = "<p>Pitfall (Each one alone is not both together)</p>"
    out = check("index.html", pitfall)
    assert out.returncode == 1 and "banned word 'alone'" in out.stdout
    assert check("read/s2/coins/index.html", pitfall).returncode == 0
    assert check("vi/read/s2/coins/index.html", pitfall).returncode == 0
    assert check("vi/index.html", pitfall).returncode == 1


def test_the_check_of_the_site_reads_the_banned_list_of_mhb_check(tmp_path):
    """One banned list: the check of the site takes the words of W002, from style/banned.yaml of the handbook when
    it has one (--handbook or $MHB_ROOT), else from the list of mhb. A word that only one of the two checks knew was
    first seen at the release."""
    from mhb import prose
    hb = tmp_path / "hb"
    (hb / "style").mkdir(parents=True)
    (hb / "style" / "banned.yaml").write_text(
        "entries:\n  - {phrase: frobnicate, group: test}\n  - {phrase: deep, group: hype, context: as praise}\n",
        encoding="utf-8")
    pub = tmp_path / "public"
    pub.mkdir()
    page = '<!doctype html><html lang="en"><head><title>T</title></head><body><main>{}</main></body></html>'
    (pub / "index.html").write_text(page.format("<p>We frobnicate the deep sums alone.</p>"), encoding="utf-8")
    run = [sys.executable, website.tool("check_site.py")]
    out = subprocess.run([*run, "--handbook", str(hb), str(pub)], capture_output=True, text=True)
    assert out.returncode == 1 and "banned word 'frobnicate'" in out.stdout
    assert "'deep'" not in out.stdout and "'alone'" not in out.stdout     # W006 is left to the second reading
    out = subprocess.run([*run, str(pub)], capture_output=True, text=True, env={**os.environ, "MHB_ROOT": ""})
    assert out.returncode == 1 and "banned word 'alone'" in out.stdout and "frobnicate" not in out.stdout
    md = "# T\n\nWe frobnicate the sums.\n\n::: pitfall pit:x (Each one alone is not both)\nText.\n:::\n"
    words = prose.load_words(str(hb))
    assert [f.code for f in prose.check(md, words)].count("W002") == 1
    assert "W002" in [f.code for f in prose.check(md, prose.load_words(""))]


def test_each_link_to_a_style_sheet_or_a_script_carries_the_hash_of_its_file(tmp_path):
    """The build gives each link to a .css or .js file the hash of the file (fingerprint.py), in place of the ?v=7
    that was set by hand, so that a browser fetches a changed file at once. The check of the site refuses a link
    without the hash, as one that a later change of the file left behind."""
    pub = tmp_path / "public"
    (pub / "css").mkdir(parents=True)
    (pub / "js").mkdir()
    (pub / "read").mkdir()
    (pub / "css" / "math3.css").write_text("body { color: #111; }\n", encoding="utf-8")
    (pub / "js" / "theme.js").write_text("// theme\n", encoding="utf-8")
    (pub / "read" / "covers-5eff3f95.css").write_text(".cloth-A1 { --cloth: #123456; }\n", encoding="utf-8")
    head = ('<link rel="stylesheet" href="/css/math3.css?v=7">'
            '<link rel="stylesheet" href="../read/covers-5eff3f95.css">'
            '<script src="/js/theme.js" defer></script><link rel="stylesheet" href="https://example.org/x.css">')
    page = f'<!doctype html><html lang="en"><head><title>T</title>{head}</head><body><main>Text</main></body></html>'
    (pub / "about").mkdir()
    (pub / "about" / "index.html").write_text(page, encoding="utf-8")
    check = [sys.executable, website.tool("check_site.py"), str(pub)]
    out = subprocess.run(check, capture_output=True, text=True)
    assert out.returncode == 1 and "the link /css/math3.css?v=7 does not carry the hash" in out.stdout
    assert "/js/theme.js does not carry" in out.stdout and "covers" not in out.stdout
    fp = [sys.executable, website.tool("fingerprint.py"), str(pub)]
    assert subprocess.run(fp, capture_output=True, text=True).returncode == 0
    html = (pub / "about" / "index.html").read_text(encoding="utf-8")

    h = hashlib.sha256((pub / "css" / "math3.css").read_bytes()).hexdigest()[:10]
    assert f'href="/css/math3.css?v={h}"' in html and "?v=7\"" not in html
    assert 'href="../read/covers-5eff3f95.css"' in html and 'href="https://example.org/x.css"' in html
    assert 'src="/js/theme.js?v=' in html
    assert subprocess.run(check, capture_output=True, text=True).returncode == 0
    (pub / "css" / "math3.css").write_text("body { color: #222; }\n", encoding="utf-8")
    out = subprocess.run(check, capture_output=True, text=True)
    assert out.returncode == 1 and f"/css/math3.css?v={h} does not carry the hash" in out.stdout
    subprocess.run(fp, check=True, capture_output=True)
    assert f"math3.css?v={h}" not in (pub / "about" / "index.html").read_text(encoding="utf-8")


def test_the_check_of_the_site_reads_again_only_the_pages_that_changed(tmp_path):
    """With --cache, a page whose bytes are the same as at the last check is not parsed again. The mark of the build
    (stamp.py) and the hashes in the links (fingerprint.py) do not make a page new, but a link that does not carry
    the hash of its file is a fault on each run."""
    pub = tmp_path / "public"
    (pub / "css").mkdir(parents=True)
    (pub / "css" / "math3.css").write_text("body { color: #111; }\n", encoding="utf-8")
    page = ('<!doctype html><html lang="en"><head><meta name="math3-build" content="{b}"><title>T</title>'
            '<link rel="stylesheet" href="/css/math3.css"></head><body><main id="top">{t}</main></body></html>')
    (pub / "index.html").write_text(page.format(b="1", t="One"), encoding="utf-8")
    (pub / "two.html").write_text(page.format(b="1", t='<a href="/#top">top</a>'), encoding="utf-8")
    fp = [sys.executable, website.tool("fingerprint.py"), str(pub)]
    check = [sys.executable, website.tool("check_site.py"), "--cache", str(tmp_path / "c" / "pages.json"), str(pub)]
    subprocess.run(fp, check=True, capture_output=True)
    out = subprocess.run(check, capture_output=True, text=True)
    assert out.returncode == 0 and "(2 read, 0 unchanged" in out.stdout, out.stdout
    for name in ("index.html", "two.html"):                         # a new build: only the mark changes
        f = pub / name
        f.write_text(f.read_text(encoding="utf-8").replace('content="1"', 'content="2"'), encoding="utf-8")
    out = subprocess.run(check, capture_output=True, text=True)
    assert out.returncode == 0 and "(0 read, 2 unchanged" in out.stdout, out.stdout
    (pub / "css" / "math3.css").write_text("body { color: #222; }\n", encoding="utf-8")
    out = subprocess.run(check, capture_output=True, text=True)    # the old hash is still found
    assert out.returncode == 1 and out.stdout.count("does not carry the hash") == 2, out.stdout
    subprocess.run(fp, check=True, capture_output=True)
    out = subprocess.run(check, capture_output=True, text=True)
    assert out.returncode == 0 and "(0 read, 2 unchanged" in out.stdout, out.stdout
    (pub / "index.html").write_text(page.format(b="2", t="One").replace("top", "up"), encoding="utf-8")
    subprocess.run(fp, check=True, capture_output=True)
    out = subprocess.run(check, capture_output=True, text=True)    # the id that two.html names is gone
    assert out.returncode == 1 and "two.html: the link /#top names no id of its page" in out.stdout
    assert "(1 read, 1 unchanged" in out.stdout


def test_the_check_of_the_site_reads_the_pages_in_processes(tmp_path):
    """A site of 250 pages with --jobs 3 gives the same faults, in the same order, as with --jobs 1, and its cache
    serves the next run."""
    pub = tmp_path / "public"
    page = ('<!doctype html><html lang="en"><head><title>T</title></head><body><main id="top">{t}</main>'
            '</body></html>')
    for i in range(250):
        (pub / f"p{i:03}").mkdir(parents=True)
        t = f'<a href="/p{(i + 1) % 250:03}/#top">next</a>'
        t += " a \u2014 dash" if i % 50 == 7 else ""
        t += ' <a href="/gone/">gone</a>' if i == 120 else ""
        t += ' <a href="/p000/#nope">x</a>' if i == 199 else ""
        (pub / f"p{i:03}" / "index.html").write_text(page.format(t=t), encoding="utf-8")
    one = subprocess.run([sys.executable, website.tool("check_site.py"), "--jobs", "1", str(pub)],
                         capture_output=True, text=True)
    cache = ["--cache", str(tmp_path / "c" / "pages.json")]
    three = subprocess.run([sys.executable, website.tool("check_site.py"), "--jobs", "3", *cache, str(pub)],
                           capture_output=True, text=True)
    assert one.returncode == three.returncode == 1 and one.stdout == three.stdout, (one.stdout, three.stdout)
    assert one.stdout.count("em dash in the text") == 5 and "p120/index.html: broken link /gone/" in one.stdout
    assert "p199/index.html: the link /p000/#nope names no id of its page" in one.stdout
    assert "(250 read, 0 unchanged" in one.stdout
    again = subprocess.run([sys.executable, website.tool("check_site.py"), "--jobs", "3", *cache, str(pub)],
                           capture_output=True, text=True)
    assert "(0 read, 250 unchanged" in again.stdout and again.stdout.count("\n") == one.stdout.count("\n")


def test_the_processes_of_the_check_of_the_site(monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("check_site_jobs", website.tool("check_site.py"))
    c = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(c)
    monkeypatch.setenv("MHB_JOBS", "5")
    monkeypatch.setenv("MHB_SITE_CHECK_JOBS", "3")
    assert c.jobs("2") == 2 and c.jobs() == 3
    monkeypatch.setenv("MHB_SITE_CHECK_JOBS", "")
    assert c.jobs() == 5
    monkeypatch.delenv("MHB_JOBS")
    assert c.jobs() == max(1, (os.cpu_count() or 1) - 2)


def test_the_csp_check_keeps_what_each_page_loads(tmp_path):
    """csp.check_tree with a cache parses only the pages that changed, and still judges each page by _headers."""
    from mhb import csp
    pub = tmp_path / "public"
    pub.mkdir()
    (pub / "_headers").write_text("/*\n  Content-Security-Policy: default-src 'self'\n", encoding="utf-8")
    page = '<!doctype html><html><head><meta name="math3-build" content="{}"></head><body>{}</body></html>'
    (pub / "index.html").write_text(page.format("1", '<img src="/a.png">'), encoding="utf-8")
    cache = str(tmp_path / "csp.json")
    assert csp.check_tree(str(pub), cache=cache) == []
    (pub / "index.html").write_text(page.format("2", '<img src="/a.png">'), encoding="utf-8")
    assert csp.check_tree(str(pub), cache=cache) == []
    (pub / "index.html").write_text(page.format("2", '<img src="https://example.org/a.png">'), encoding="utf-8")
    assert csp.check_tree(str(pub), cache=cache) != []
    (pub / "_headers").write_text("/*\n  Content-Security-Policy: default-src 'self' https://example.org\n",
                                  encoding="utf-8")
    assert csp.check_tree(str(pub), cache=cache) == []


NOT_FOUND = """<!doctype html>
<html lang="en">
<head>
<title>Page not found</title>
</head>
<body>
<main id="main"><h1>This page does not exist.</h1><p><a href="/">Go to the first page</a></p>
</main>
</body>
</html>
"""


def _build(tmp_path, *opts, not_found: str = NOT_FOUND, code: int = 0):
    """Run build.sh on a small site, with a node that does nothing (no KaTeX)."""
    site = tmp_path / "math3"
    (site / "shell").mkdir(parents=True)
    (site / "shell" / "index.html").write_text("<p>the shell</p>\n")
    (site / "shell" / "404.html").write_text(not_found)
    (site / "shell" / "robots.txt").write_text("User-agent: *\n\nSitemap: https://example.org/sitemap.xml\n")
    gen = site / "site"
    (gen / "read" / "a1").mkdir(parents=True)
    (gen / "read" / "a1" / "index.html").write_text("<p>a chapter</p>\n")
    (gen / "read" / "sitemap.xml").write_text("<urlset/>\n")
    (gen / "vi" / "read").mkdir(parents=True)
    (gen / "vi" / "read" / "sitemap.xml").write_text("<urlset/>\n")
    (gen / "index.html").write_text("<p>generated</p>\n")       # a file of the shell wins
    (gen / ".gitkeep").write_text("")
    node = tmp_path / "node"
    (node / "node_modules" / "katex").mkdir(parents=True)
    for f in ("package.json", "package-lock.json"):
        (node / f).write_bytes(open(website.tool(f), "rb").read())
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "node").write_text("#!/bin/sh\nexit 0\n")
    (bin_ / "node").chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}", "MHB_NODE_DIR": str(node),
           "PYTHON": sys.executable}
    r = subprocess.run(["bash", website.tool("build.sh"), *opts, str(site)], env=env, capture_output=True, text=True)
    assert r.returncode == code, r.stderr
    return r.stderr if code else site


def test_the_404_page_gets_the_script_of_the_old_urls_and_the_map(tmp_path):
    """The script of the old URLs of sections (moved.js) is a file of the site, linked in the head of 404.html with
    the hash of the file, and the page links the map of the site for a browser without JavaScript."""
    site = _build(tmp_path)
    page = (site / "public" / "404.html").read_text()
    js = (site / "public" / "js" / "moved.js").read_text()
    assert js == open(website.tool("moved.js"), encoding="utf-8").read()
    assert re.search(r'<script src="/js/moved\.js\?v=[0-9a-f]{10}" defer></script>\n</head>', page)
    assert page.index('<a href="/map/">') < page.index("</main>")
    assert "/read/moved.json" in js and "location.replace" in js


def test_robots_txt_names_the_sitemap_of_each_reader(tmp_path):
    site = _build(tmp_path)
    lines = (site / "public" / "robots.txt").read_text().splitlines()
    assert lines[-3:] == ["Sitemap: https://example.org/sitemap.xml", "Sitemap: https://example.org/read/sitemap.xml",
                          "Sitemap: https://example.org/vi/read/sitemap.xml"]


def test_the_build_stops_when_404_html_has_no_place_for_the_script(tmp_path):
    err = _build(tmp_path, not_found="<html><body>lost</body></html>\n", code=1)
    assert "404.html needs one </head> and one </main>" in err


def test_the_build_copies_the_generated_pages(tmp_path):
    site = _build(tmp_path)
    assert (site / "public" / "read" / "a1" / "index.html").read_text() == "<p>a chapter</p>\n"
    assert (site / "site" / "read" / "a1" / "index.html").exists()
    assert "the shell" in (site / "public" / "index.html").read_text()


def test_the_build_of_a_publish_moves_the_generated_pages(tmp_path):
    """build.sh --move (mhb publish): one copy of the site on the disk. A page of the shell still wins, and the
    generated file that it replaces stays where it was."""
    site = _build(tmp_path, "--move")
    assert (site / "public" / "read" / "a1" / "index.html").read_text() == "<p>a chapter</p>\n"
    assert not (site / "site" / "read" / "a1" / "index.html").exists()
    assert "the shell" in (site / "public" / "index.html").read_text()
    assert (site / "site" / "index.html").exists()
    assert not (site / "public" / ".gitkeep").exists()


def test_the_check_keeps_the_dashes_of_old_texts(tmp_path):
    """The page of an old work has the dashes of its author, in each language. Other pages may have none."""
    page = '<!doctype html><html lang="en"><head><title>A</title></head><body><main>a \u2014 b</main></body></html>'
    for name in ("classics/read/x/orig/01", "vi/classics/read/x/orig/01", "classics"):
        (tmp_path / name).mkdir(parents=True, exist_ok=True)
        (tmp_path / name / "index.html").write_text(page, encoding="utf-8")
    run = subprocess.run([sys.executable, website.tool("check_site.py"), str(tmp_path)], capture_output=True, text=True)
    assert run.returncode == 1
    assert run.stdout.splitlines()[:1] == ["classics/index.html: em dash in the text"] and "1 faults" in run.stdout
