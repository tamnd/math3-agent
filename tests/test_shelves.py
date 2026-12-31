"""One site for each shelf (mhb/shelves.py): the split of a small site, its checks and the order of the deploy."""

import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from mhb import publish, shelves, website

MAIN, A, G = "https://math3.tamnd.com", "https://math3-a.tamnd.com", "https://math3-g.tamnd.com"
BUILD = "20261231T000000Z-abc"
CSP = ("default-src 'none'; script-src 'self' https://static.cloudflareinsights.com; style-src 'self'; "
       "img-src 'self' data:; font-src 'self'; connect-src 'self'")


def page(path: str, body: str, lang: str = "en") -> str:
    en = path.removeprefix("/vi")
    other = "" if "/a2/" in path or path in ("/map/", "/404.html") else f'''
<link rel="alternate" hreflang="vi" href="{MAIN}/vi{en}">'''
    return f"""<!doctype html>
<html lang="{lang}"><head>
<link rel="canonical" href="{MAIN}{path}">
<link rel="alternate" hreflang="en" href="{MAIN}{en}">{other}
<meta property="og:url" content="{MAIN}{path}">
<script src="/js/theme.js?v=1"></script>
<link rel="icon" href="/favicon.svg">
<link rel="stylesheet" href="/read/code-0a1b.css">
</head><body>
<a class="wordmark" href="/">Math 3.0</a>
<main id="main">{body}</main>
</body></html>
"""


def small_site(tmp_path: Path) -> Path:
    """A built site with A1, A2 and G10 in English and A1 and G10 in Vietnamese."""
    site = tmp_path / "math3"
    pub = site / "public"
    (site / "wrangler.jsonc").parent.mkdir(parents=True)
    (site / "wrangler.jsonc").write_text("""{
  // the site
  "name": "math3", "main": "public/_worker.js", "compatibility_date": "2026-12-01",
  "routes": [{"pattern": "math3.tamnd.com", "custom_domain": true}],
  "assets": {"directory": "./public", "binding": "ASSETS", "not_found_handling": "none"}
}
""")

    def put(rel: str, text: str):
        (pub / rel).parent.mkdir(parents=True, exist_ok=True)
        (pub / rel).write_text(text)

    covers = "".join(f'<a class="book" href="/read/{v}/"><img src="/read/{v}/cover.svg" alt=""></a>'
                     for v in ("a1", "a2", "g10"))
    put("index.html", page("/", covers + '<a href="/read/">all</a><a href="/map/">map</a>'))
    put("vi/index.html", page("/vi/", '<a href="/vi/read/a1/"><img src="/vi/read/a1/cover.svg" alt=""></a>', "vi"))
    put("map/index.html", page("/map/", '<a href="/read/g10/lie/#def-1.1">Lie</a>'))
    put("read/index.html", page("/read/", covers))
    put("vi/read/index.html", page("/vi/read/", '<a href="/vi/read/g10/">G10</a>', "vi"))
    put("404.html", page("/404.html", '<h1>This page does not exist.</h1><a href="/">home</a><a href="/map/">map</a>')
        .replace("</head>", '<script src="/js/moved.js" defer></script>\n</head>'))
    body = ('<img src="cover.svg" srcset="/read/{v}/cover.svg 1x, /read/{v}/big.svg 2x" alt="">'
            '<a href="/read/a1/sets/">Sets</a><a href="/read/g10/lie/?q=1#def-1.1">Lie</a><a href="/vi/">vi</a>'
            '<p>href="/read/a1/" is text</p><a href="{o}/read/a1/">A1</a>')
    for lang, vols in (("", ("a1", "a2", "g10")), ("vi/", ("a1", "g10"))):
        for v in vols:
            ch = "lie" if v == "g10" else "sets"
            here = f"/{lang}read/{v}/"
            put(f"{here[1:]}index.html", page(here, body.format(v=v, o=MAIN)))
            put(f"{here[1:]}{ch}/index.html", page(f"{here}{ch}/", f'<p id="def-1.1"></p><a href="{here}">up</a>'))
            for svg in ("cover.svg", "big.svg"):
                put(f"{here[1:]}{svg}", "<svg/>")
        put(f"{lang}read/volumes.json", json.dumps({"volumes": [
            {"code": v.upper(), "url": f"/{lang}read/{v}/",
             "written": [{"url": f"/{lang}read/{v}/{'lie' if v == 'g10' else 'sets'}/"}]} for v in vols]}))
        put(f"{lang}read/sitemap.xml", "<urlset>\n" + "".join(
            f"<url><loc>{MAIN}/{lang}read/{p}</loc></url>\n" for p in ("", *(f"{v}/" for v in vols))) + "</urlset>\n")
    put("read/code-0a1b.css", '@font-face { src: url("/fonts/x.woff2") }')
    put("fonts/x.woff2", "font")
    put("js/theme.js", "1")
    put("js/moved.js", 'fetch("/read/moved.json")')
    put("favicon.svg", "<svg/>")
    put("robots.txt", f"User-agent: *\n\nSitemap: {MAIN}/sitemap.xml\nSitemap: {MAIN}/read/sitemap.xml\n"
                      f"Sitemap: {MAIN}/vi/read/sitemap.xml\n")
    put("sitemap.xml", f"<urlset><url><loc>{MAIN}/</loc></url></urlset>\n")
    put("version.json", json.dumps({"build": BUILD}))
    put("_headers", f"/*\n  Content-Security-Policy: {CSP}\n")
    put("_worker.js", "code")
    put(".assetsignore", "_worker.js\n")
    put("read/moved.json", json.dumps({"a1/sets/": {"unions": "#sec-unions"}, "g10/lie/": {"old": "#sec-old"}}))
    put("_redirects", "# made by mhb/reader.py\n/read/a1/guide/ /read/a1/#guide 301\n"
                      "/vi/read/g10/guide/ /vi/read/g10/#guide 301\n"
                      "/read/:code/:chapter/summary/ /read/:code/:chapter/#summary 301\n"
                      "/read/:code/:chapter/notes/ /read/:code/:chapter/#notes 301\n")
    return site


@pytest.fixture
def split_site(tmp_path, monkeypatch):
    for k in ("MHB_SHELVES", "MHB_SHELVES_REDIRECT", "MHB_ASSET_MAX", "MHB_ASSET_WARN"):
        monkeypatch.delenv(k, raising=False)
    site = small_site(tmp_path)
    data, shelf_sites = shelves.split(str(site))
    return site, data, shelf_sites


def text(site: Path, rel: str) -> str:
    return (site / rel).read_text()


def test_the_pages_of_the_volumes_move_to_the_site_of_their_shelf(split_site):
    site, data, sites = split_site
    a, g = site / "shelves" / "a" / "public", site / "shelves" / "g" / "public"
    assert [s.letter for s in sites] == ["a", "g"] and data["languages"] == ["vi"]
    assert (a / "read/a1/index.html").exists() and (a / "vi/read/a1/sets/index.html").exists()
    assert (g / "read/g10/lie/index.html").exists() and not (g / "read/a1").exists()
    assert not (site / "public/read/a1").exists() and not (site / "public/vi/read/g10").exists()
    for rel in ("index.html", "read/index.html", "vi/index.html", "map/index.html", "read/volumes.json"):
        assert (site / "public" / rel).exists()
    # every file that a page of the shelf loads, and what those files load; nothing of the main site besides
    have = set(shelves.files_below(str(a)))
    assert {"js/theme.js", "js/moved.js", "favicon.svg", "read/code-0a1b.css", "fonts/x.woff2", "404.html",
            "version.json", "_headers", "robots.txt"} <= have
    assert not have & {"_worker.js", ".assetsignore", "index.html", "map/index.html", "read/volumes.json"}
    assert data["pages_before"] == 16 and data["pages"] == 6
    assert [s.pages for s in sites] == [6, 4]
    assert shelves.check(str(site), 19500) == []


def test_links_cross_the_hosts_and_stay_short_inside_one(split_site):
    site, _, _ = split_site
    p = text(site, "shelves/a/public/read/a1/index.html")
    assert f'<a class="wordmark" href="{MAIN}/">' in p and f'<a href="{MAIN}/vi/">vi</a>' in p
    assert '<a href="/read/a1/sets/">Sets</a>' in p
    assert f'<a href="{G}/read/g10/lie/?q=1#def-1.1">Lie</a>' in p
    assert 'srcset="/read/a1/cover.svg 1x, /read/a1/big.svg 2x"' in p and 'src="cover.svg"' in p
    assert '<p>href="/read/a1/" is text</p>' in p
    assert '<script src="/js/theme.js?v=1">' in p and '<link rel="stylesheet" href="/read/code-0a1b.css">' in p
    assert f'<link rel="canonical" href="{A}/read/a1/">' in p and f'content="{A}/read/a1/"' in p
    assert f'hreflang="vi" href="{A}/vi/read/a1/"' in p
    home = text(site, "public/index.html")
    assert f'<a class="book" href="{G}/read/g10/"><img src="/books/read/g10/cover.svg"' in home
    assert '<a href="/read/">all</a>' in home and f'<link rel="canonical" href="{MAIN}/">' in home
    assert (site / "public/books/read/g10/cover.svg").exists()
    assert (site / "public/books/vi/read/a1/cover.svg").exists()
    lost = text(site, "shelves/a/public/404.html")
    assert f'<a href="{MAIN}/">home</a>' in lost and f'<a href="{MAIN}/map/">map</a>' in lost


def test_the_settings_of_each_host(split_site):
    site, _, _ = split_site
    cfg = json.loads(text(site, "shelves/g/wrangler.jsonc"))
    assert cfg["name"] == "math3-g" and "main" not in cfg
    assert cfg["routes"] == [{"pattern": "math3-g.tamnd.com", "custom_domain": True}]
    assert cfg["assets"] == {"directory": "./public", "not_found_handling": "404-page"}
    robots = text(site, "shelves/a/public/robots.txt").splitlines()
    assert robots[-2:] == [f"Sitemap: {A}/read/sitemap.xml", f"Sitemap: {A}/vi/read/sitemap.xml"]
    assert re.findall("<loc>(.*?)</loc>", text(site, "shelves/a/public/read/sitemap.xml")) == [
        f"{A}/read/a1/", f"{A}/read/a2/"]
    assert re.findall("<loc>(.*?)</loc>", text(site, "public/read/sitemap.xml")) == [f"{MAIN}/read/"]
    assert json.loads(text(site, "shelves/g/public/read/moved.json")) == {"g10/lie/": {"old": "#sec-old"}}
    assert not (site / "public/read/moved.json").exists()


def test_the_redirects_of_the_main_site(split_site):
    site, _, _ = split_site
    rules = shelves.parse_rules(text(site, "public/_redirects"))
    assert ("/read/a1", f"{A}/read/a1/", 302) in rules and ("/vi/read/g10", f"{G}/vi/read/g10/", 302) in rules
    assert rules[-4:] == [("/read/a:n/*", f"{A}/read/a:n/:splat", 302), ("/read/g:n/*", f"{G}/read/g:n/:splat", 302),
                          ("/vi/read/a:n/*", f"{A}/vi/read/a:n/:splat", 302),
                          ("/vi/read/g:n/*", f"{G}/vi/read/g:n/:splat", 302)]
    taken = shelves.rules_regex(rules)
    for path in ("/read/a1/sets/", "/read/g10/lie/x", "/vi/read/a1/"):
        assert taken.fullmatch(path)
    for path in ("/", "/read/", "/read/code-0a1b.css", "/read/sitemap.xml", "/vi/read/", "/books/read/a1/cover.svg"):
        assert not taken.fullmatch(path)


def test_the_redirects_of_a_shelf(split_site):
    site, _, _ = split_site
    rules = shelves.parse_rules(text(site, "shelves/a/public/_redirects"))
    assert ("/", f"{MAIN}/", 302) in rules and ("/vi", f"{MAIN}/vi/", 302) in rules
    assert ("/read/", f"{MAIN}/read/", 302) in rules and ("/map", f"{MAIN}/map/", 302) in rules
    assert ("/read/a1/guide/", "/read/a1/#guide", 301) in rules                 # as it was in public/_redirects
    # from moved.json, in each language
    assert ("/read/a1/sets/unions/", "/read/a1/sets/#sec-unions", 301) in rules
    assert ("/vi/read/a1/sets/unions/", "/vi/read/a1/sets/#sec-unions", 301) in rules
    assert rules[-1] == ("/read/:code/:chapter/notes/", "/read/:code/:chapter/#notes", 301)
    assert not any("/g10/" in r[0] for r in rules)


def test_the_status_of_the_redirects_is_a_setting(tmp_path, monkeypatch):
    monkeypatch.setenv("MHB_SHELVES_REDIRECT", "301")
    site = small_site(tmp_path)
    shelves.split(str(site))
    assert {s for _, _, s in shelves.parse_rules(text(site, "public/_redirects"))} == {301}
    monkeypatch.setenv("MHB_SHELVES_REDIRECT", "200")
    with pytest.raises(shelves.Fault, match="MHB_SHELVES_REDIRECT is 200"):
        shelves.redirect_status()


def test_the_pages_that_the_check_after_a_deploy_fetches_are_marked(split_site):
    site, _, sites = split_site
    assert sites[0].marks == ["/read/a1/", "/read/a1/sets/", "/vi/read/a1/"]
    for s in sites:
        for path in s.marks:
            assert f'content="{BUILD}"' in (Path(s.public) / path.strip("/") / "index.html").read_text()
    assert BUILD not in text(site, "shelves/a/public/read/a2/index.html")


@pytest.mark.parametrize("change, fault", [
    # a page of the main site whose name begins with the letter of a shelf: the rule /read/a:n/* takes it
    (lambda pub: (pub / "read/a-list").mkdir() or (pub / "read/a-list/index.html").write_text(page("/read/", "")),
     f"{MAIN}/read/a-list/: a rule of _redirects takes the address of this file"),
    (lambda pub: (pub / "_headers").write_text("/*\n  Content-Security-Policy: default-src 'none'\n"),
     "the CSP blocks"),
    (lambda pub: (pub / "read/a1/sets/pack.txt").write_text("x"), "are in packs"),
    (lambda pub: (pub / "version.json").unlink(), "has no version.json"),
])
def test_a_fault_stops_the_split(tmp_path, change, fault):
    site = small_site(tmp_path)
    change(site / "public")
    with pytest.raises(shelves.Fault) as e:
        shelves.split(str(site))
    assert fault in str(e.value)
    assert shelves.load(str(site)) == ({}, []) and shelves.check(str(site))


def test_a_link_that_had_no_page_before_the_split_is_told_and_is_no_fault(tmp_path, capsys):
    site = small_site(tmp_path)
    (site / "public/map/index.html").write_text(page("/map/", '<a href="/read/a9/">A9</a>'))
    shelves.split(str(site))
    assert f"1 links had no page before the split either, for example {MAIN}/map/: a link to {A}/read/a9/" in \
        capsys.readouterr().err


def test_a_picture_of_a_volume_of_another_shelf_gets_a_copy(tmp_path):
    """The policy lets a page load files of its own host only."""
    site = small_site(tmp_path)
    (site / "public/read/a2/index.html").write_text(page("/read/a2/", '<img src="/read/g10/cover.svg" alt="">'))
    shelves.split(str(site))
    assert 'src="/read/g10/cover.svg"' in text(site, "shelves/a/public/read/a2/index.html")
    assert (site / "shelves/a/public/read/g10/cover.svg").exists()
    assert (site / "shelves/g/public/read/g10/cover.svg").exists()


def test_a_split_site_is_not_split_again(split_site):
    with pytest.raises(shelves.Fault, match="build the site again first"):
        shelves.split(str(split_site[0]))


def test_nothing_is_deployed_when_a_shelf_has_no_settings_or_a_page_is_lost_or_a_site_is_too_large(split_site):
    site, _, _ = split_site
    assert any("the site math3-a has" in f and "over the most" in f for f in shelves.check(str(site), 5))
    (site / "shelves/a/public/read/a2/index.html").unlink()
    assert shelves.check(str(site)) == ["the site had 16 pages before the split and has 15 after it"]
    (site / "shelves/a/public/read/a2/index.html").write_text("x")
    (site / "shelves/g/wrangler.jsonc").unlink()
    assert shelves.check(str(site)) == ["shelf G has no site settings (shelves/g/wrangler.jsonc)"]
    cfg = json.loads(text(site, "shelves/a/wrangler.jsonc"))
    (site / "shelves/g/wrangler.jsonc").write_text(json.dumps(cfg))           # the settings of another shelf
    assert shelves.check(str(site)) == ["shelf G has no site settings (shelves/g/wrangler.jsonc)"]


def answer(status=200, body="", **headers):
    return SimpleNamespace(status=status, headers=headers, body=body, error="")


def test_the_shelves_go_first_and_a_failed_one_keeps_the_main_site(split_site, monkeypatch):
    site, _, _ = split_site
    calls, bad = [], set()

    def deploy(folder, no_build=False, dry_run=False):
        calls.append(os.path.basename(folder))
        return 1 if calls[-1] in bad else 0
    monkeypatch.setattr(website, "deploy", deploy)
    monkeypatch.setattr(shelves, "wait_live", lambda origin, build, tries, wait: "")
    assert shelves.deploy(str(site)) == [] and calls == ["a", "g", "math3"]
    calls.clear()
    bad.add("g")
    assert shelves.deploy(str(site)) == ["wrangler failed for math3-g.tamnd.com; the main site keeps its version"]
    assert calls == ["a", "g"]
    bad.clear()
    calls.clear()
    assert shelves.deploy(str(site), before_main=lambda s: ["x"]) == ["x; the main site keeps its version"]
    assert calls == ["a", "g"]
    monkeypatch.setattr(shelves, "wait_live", lambda origin, build, tries, wait: "no name yet")
    assert "no name yet" in shelves.deploy(str(site))[0] and "math3" not in calls
    assert shelves.deploy(str(site), dry_run=True) == []            # a dry run waits for no host


def test_a_new_host_gets_time_for_its_name_and_certificate():
    waits, answers = [], [answer(0), answer(200, json.dumps({"build": "old"})), answer(200, json.dumps({"build": "b"}))]
    assert shelves.wait_live(A, "b", tries=5, wait=7, get=lambda url: answers.pop(0), sleep=waits.append) == ""
    assert waits == [7, 7]
    assert "status 0" in shelves.wait_live(A, "b", tries=2, wait=0, get=lambda url: answer(0), sleep=waits.append)


def server(site: Path, status: int = 302):
    """The hosts of a split site, as Cloudflare serves them: the rules first, then the files, then 404.html."""
    folders = {MAIN: site / "public", A: site / "shelves/a/public", G: site / "shelves/g/public"}

    def get(url, method="GET", follow=True):
        origin, path = re.match(r"(https://[^/]+)([^?]*)", url).groups()
        pub = folders[origin]
        rules = shelves.parse_rules((pub / "_redirects").read_text())
        for src, dst, code in sorted(rules, key=lambda r: shelves.dynamic(r[0])):
            m = re.fullmatch(re.sub(r"\*|:([a-z]+)", lambda x: f"(?P<{x[1] or 'splat'}>{'[^/]+' if x[1] else '.*'})",
                                    src), path)
            if m:
                return answer(code, location=re.sub(r":(n|splat|code|chapter)\b", lambda x, m=m: m[x[1]], dst))
        f = pub / path.lstrip("/")
        f = f / "index.html" if path.endswith("/") else f
        ok = f.is_file()
        return answer(200 if ok else 404, (f if ok else pub / "404.html").read_text(),
                      **{"content-security-policy": CSP})
    return get


def test_verify_reads_each_host(split_site):
    site, data, sites = split_site
    get = server(site)
    for s in sites:
        found = shelves.verify(s, data, tries=1, wait=0, get=get)
        # each old address of a section has a rule here, so the check takes the one without the slash
        assert found == []
    assert shelves.verify_redirects(MAIN, sites, 302, tries=1, get=get) == []
    assert "not 301 to" in shelves.verify_redirects(MAIN, sites, 301, tries=1, get=get)[0]


def ship(tmp_path, monkeypatch, site, **env):
    calls = []
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("MHB_PACK", "1")
    monkeypatch.setattr(website, "split", lambda d: shelves.main(["split", d]))
    monkeypatch.setattr(website, "deploy", lambda d, no_build, dry_run: calls.append(os.path.basename(d)) or 0)
    monkeypatch.setattr(shelves, "wait_live", lambda *a: "")
    monkeypatch.setattr(shelves, "verify", lambda s, data: calls.append("verify " + s.letter) or [])
    monkeypatch.setattr(shelves, "verify_redirects", lambda *a: [])
    monkeypatch.setattr(publish, "verify", lambda base, build, pages, *a, **k: calls.append(pages) or [])
    monkeypatch.setattr(publish, "worker_requests", lambda *a: 0)
    run = publish.Run("r", str(tmp_path), str(tmp_path / "log"), False)
    args = SimpleNamespace(dry_run=False, no_verify=False, url=MAIN, release="", repo="r")
    ctx = {"build": BUILD, "files": [], "tag": "v1"}
    try:
        publish.ship_step(args, run, str(site), ctx, ["/read/", "/read/a1/"])
    except publish.Stop as e:
        return calls, run, e
    return calls, run, None


def test_publish_splits_the_site_when_the_switch_is_on(tmp_path, monkeypatch):
    calls, run, stop = ship(tmp_path, monkeypatch, small_site(tmp_path), MHB_SHELVES="1")
    assert stop is None
    assert calls == ["a", "g", "verify a", "verify g", "math3", ["/read/"]]
    assert run.data["pack"] == "off: MHB_SHELVES=1" and os.environ["MHB_PACK"] == "0"
    assert set(run.data["sites"]) == {"math3", "math3-a", "math3-g"}
    assert run.data["assets"] == max(run.data["sites"].values())


def test_publish_deploys_no_site_when_one_is_over_the_limit(tmp_path, monkeypatch):
    calls, run, stop = ship(tmp_path, monkeypatch, small_site(tmp_path), MHB_SHELVES="1", MHB_ASSET_MAX="20")
    assert calls == [] and stop.code == publish.DEPLOY and "nothing deployed: the site math3" in str(stop)


@pytest.mark.parametrize("off", ["", "0"])
def test_without_the_switch_the_site_stays_one(tmp_path, monkeypatch, off):
    site = small_site(tmp_path)
    before = {f: (site / "public" / f).read_bytes() for f in shelves.files_below(str(site / "public"))}
    monkeypatch.setattr(website, "pack", lambda d: 0)
    calls, run, stop = ship(tmp_path, monkeypatch, site, MHB_SHELVES=off)
    assert stop is None and calls == ["math3", ["/read/", "/read/a1/"]]
    assert "sites" not in run.data and run.data["pack"] == "on" and not (site / "shelves").exists()
    assert before == {f: (site / "public" / f).read_bytes() for f in before}
