"""Tests of the incremental release: a run builds only the books whose inputs changed, and the summary of mhb publish
says what it built and what it reused.

    uv run pytest tests/test_incremental.py
"""

from __future__ import annotations

import json
import os
import time

import pytest

from mhb import epub, figs, latex, publish, reader, release

SETS = "content/Y1-counting/01-small-numbers/01-sets.md"


@pytest.fixture
def builds(monkeypatch):
    """Fake pandoc and tectonic for the books: prepare() gives the Markdown as the source, and each run of tectonic
    (compile_pdf) writes main.pdf, each run of pandoc for the EPUB writes main.epub; the runs of tectonic are
    counted."""
    from mhb import fonts
    made: list[str] = []

    def fake_prepare(book, v, md, outdir, version, date, log=None):
        os.makedirs(outdir, exist_ok=True)
        return {"pandoc_s": 0}, {"tex/body.tex": md, "cover": b"png"}

    def fake_pdf(book, v, outdir, seed=""):
        open(os.path.join(outdir, "main.pdf"), "w").write(f"{v.code} {open(os.path.join(outdir, 'version')).read()}")
        made.append(v.code)
        return {"ok": True, "pages": 3}

    def fake_epub_prepare(book, v, md, outdir, version, date, cover=None):
        open(os.path.join(outdir, "version"), "w").write(version)
        return {"epub/epub.md": md}

    def fake_epub(book, v, outdir):
        open(os.path.join(outdir, "main.epub"), "w").write(f"{v.code}")
        return {"epub_ok": True}

    monkeypatch.setattr(latex, "prepare", fake_prepare)
    monkeypatch.setattr(latex, "compile_pdf", fake_pdf)
    monkeypatch.setattr(epub, "prepare", fake_epub_prepare)
    monkeypatch.setattr(epub, "compile_epub", fake_epub)
    monkeypatch.setattr(latex, "pdf_pages", lambda path: 3)
    monkeypatch.setattr(fonts, "ensure_fonts", lambda: None)
    return made


def release_run(root: str, version: str) -> tuple[list[dict], str]:
    from mhb.book import Book
    book = Book(root)
    book.collect()
    out = os.path.join(root, ".cache", "release", version)
    rows, _ = release.build_files(book, [v for v in book.volumes if v.chapters], version, out)
    return rows, publish.cache_line(rows, [])


def test_a_release_with_no_change_reuses_all_the_books(handbook, builds):
    root = handbook()
    rows, line = release_run(root, "0.1.0")
    assert sorted(builds) == ["Y1", "Y2"] and not any(r["cached"] for r in rows)
    assert line.startswith("books: 2 rebuilt, 0 reused;")
    builds.clear()
    rows, line = release_run(root, "0.1.1")         # only the version is new: no book is built again
    assert builds == [] and all(r["cached"] for r in rows)
    assert line.startswith("books: 0 rebuilt, 2 reused;")
    # the files of the new release have its name, and the book in them is the one that was built before
    pdf = os.path.join(root, ".cache", "release", "0.1.1", f"{rows[0]['name']}.pdf")
    assert os.path.exists(pdf) and open(pdf).read() == f"{rows[0]['code']} 0.1.0"


def test_a_release_after_a_change_of_one_chapter_builds_one_book(handbook, builds):
    root = handbook()
    release_run(root, "0.1.0")
    builds.clear()
    with open(os.path.join(root, SETS), "a", encoding="utf-8") as f:
        f.write("\nOne more line.\n")
    rows, line = release_run(root, "0.1.1")
    assert builds == ["Y1"]
    assert {r["code"]: r["cached"] for r in rows} == {"Y1": False, "Y2": True}
    assert line.startswith("books: 1 rebuilt, 1 reused;")


def test_a_change_of_mhb_with_the_same_sources_builds_no_book(handbook, builds, monkeypatch):
    """A new mhb changes the input key of every volume (the modules that make the books are in it), so the build
    writes the sources again; they are the same, so the output key finds the books and tectonic does not run."""
    from mhb import __main__ as cli
    root = handbook()
    release_run(root, "0.1.0")
    builds.clear()
    cli.book_builder_hash.cache_clear()
    monkeypatch.setattr(cli, "book_builder_hash", lambda: "a new mhb")
    rows, line = release_run(root, "0.1.1")
    assert builds == [] and line.startswith("books: 0 rebuilt, 2 reused;")
    assert release_run(root, "0.1.2")[1].startswith("books: 0 rebuilt, 2 reused;")    # and the input key is linked


def test_a_change_of_the_templates_builds_every_book(handbook, builds, monkeypatch):
    from mhb import __main__ as cli
    from mhb import bookstore
    root = handbook()
    release_run(root, "0.1.0")
    builds.clear()
    cli.book_builder_hash.cache_clear()
    monkeypatch.setattr(cli, "book_builder_hash", lambda: "a new math3.sty")
    monkeypatch.setattr(bookstore, "assets_hash", lambda: "a new math3.sty")
    release_run(root, "0.1.1")
    assert sorted(builds) == ["Y1", "Y2"]


def test_a_change_of_the_source_builds_again(handbook, builds, monkeypatch):
    """The other way round: the same Markdown, but pandoc gives another body.tex (a new fix in prepare())."""
    from mhb import __main__ as cli
    root = handbook()
    release_run(root, "0.1.0")
    builds.clear()
    cli.book_builder_hash.cache_clear()
    monkeypatch.setattr(cli, "book_builder_hash", lambda: "a new latex.py")
    inner = latex.prepare

    def other(book, v, md, *a, **k):
        info, parts = inner(book, v, md, *a, **k)
        return info, {**parts, "tex/body.tex": parts["tex/body.tex"] + ("%" if v.code == "Y1" else "")}

    monkeypatch.setattr(latex, "prepare", other)
    release_run(root, "0.1.1")
    assert builds == ["Y1"]


def test_one_failed_book_does_not_stop_the_others(handbook, builds, monkeypatch, capsys):
    """A volume whose build fails (tectonic, or an exception in mhb) is reported; the others are built and kept."""
    from mhb import bookstore
    from mhb.__main__ import main
    inner = latex.compile_pdf

    def broken(book, v, outdir, seed=""):
        if v.code == "Y1":
            raise RuntimeError("a bug in the build of Y1")
        return inner(book, v, outdir, seed)

    monkeypatch.setattr(latex, "compile_pdf", broken)
    root = handbook()
    out = os.path.join(root, "out")
    assert main(["build", "--root", root, "--version", "0.1.0", "--out", out, "--jobs", "2"]) == 1
    err = capsys.readouterr().err
    assert builds == ["Y2"] and "a bug in the build of Y1" in err
    assert "1 built, 0 from the store, 1 failed: Y1" in err
    assert "a bug in the build of Y1" in open(os.path.join(out, "Y1", "build.log")).read()
    report = json.load(open(os.path.join(out, "report.json")))
    assert report["Y1"]["ok"] is False and report["Y2"]["ok"] is True
    assert len([d for d in os.listdir(bookstore.root()) if d not in ("keys", "aux")]) == 1   # Y2 only
    builds.clear()
    monkeypatch.setattr(latex, "compile_pdf", inner)
    assert main(["build", "--root", root, "--version", "0.1.0", "--out", out]) == 0
    assert builds == ["Y1"]


def test_in_a_publish_run_a_book_that_passes_replaces_the_old_book_of_its_volume(handbook, builds, monkeypatch,
                                                                                capsys):
    """With $MHB_REPLACE_SINCE (mhb publish), the new book of a volume removes its book of before, which the run did
    not use, as soon as it passes; a book that fails removes nothing, so the old one stays for the next run."""
    import zipfile

    from mhb import __main__ as cli
    from mhb import bookstore
    from mhb.__main__ import main

    def zipped(book, v, outdir):
        with zipfile.ZipFile(os.path.join(outdir, "main.epub"), "w") as z:
            z.writestr("EPUB/content.opf", f"<dc:identifier>urn:math3:{v.code}-x:0.1</dc:identifier>"
                                           "<dc:language>en</dc:language>")
        return {"epub_ok": True}

    def keys() -> dict[str, str]:
        return {k: bookstore.book_name(k) for k in os.listdir(bookstore.root()) if k not in ("keys", "aux")}

    monkeypatch.setattr(epub, "compile_epub", zipped)
    root = handbook()
    out = os.path.join(root, "out")
    assert main(["build", "--root", root, "--version", "0.1.0", "--out", out]) == 0
    first = keys()
    assert sorted(first.values()) == ["Y1-x:en", "Y2-x:en"]
    for k in first:
        os.utime(bookstore.entry(k), (time.time() - 3600, time.time() - 3600))
    monkeypatch.setenv("MHB_REPLACE_SINCE", str(time.time() - 60))
    cli.book_builder_hash.cache_clear()
    monkeypatch.setattr(cli, "book_builder_hash", lambda: "a new latex.py")
    inner, fine = latex.prepare, latex.compile_pdf

    def other(book, v, md, *a, **k):
        info, parts = inner(book, v, md, *a, **k)
        return info, {**parts, "tex/body.tex": parts["tex/body.tex"] + "%"}

    def y1_fails(book, v, outdir, seed=""):
        return {"ok": False} if v.code == "Y1" else fine(book, v, outdir, seed)

    monkeypatch.setattr(latex, "prepare", other)
    monkeypatch.setattr(latex, "compile_pdf", y1_fails)
    capsys.readouterr()
    assert main(["build", "--root", root, "--version", "0.1.1", "--out", out]) == 1
    now = keys()
    assert sorted(now.values()) == ["Y1-x:en", "Y2-x:en"] and [k for k in now if k in first] == \
        [k for k in first if first[k] == "Y1-x:en"]
    assert "the older books of 1 volume removed from the store" in capsys.readouterr().err
    monkeypatch.setattr(latex, "compile_pdf", fine)
    assert main(["build", "--root", root, "--version", "0.1.1", "--out", out]) == 0
    assert sorted(keys().values()) == ["Y1-x:en", "Y2-x:en"] and not set(keys()) & set(first)


def test_a_failed_tectonic_keeps_nothing_in_the_store(handbook, builds, monkeypatch):
    from mhb.__main__ import main
    monkeypatch.setattr(latex, "compile_pdf", lambda book, v, outdir, seed="": builds.append(v.code) or {"ok": False,
                        "error": "! Undefined control sequence."})
    root = handbook()
    out = os.path.join(root, "out")
    assert main(["build", "--root", root, "--version", "0.1.0", "--out", out]) == 1
    assert main(["build", "--root", root, "--version", "0.1.0", "--out", out]) == 1
    assert sorted(builds) == ["Y1", "Y1", "Y2", "Y2"]


def test_a_letter_that_no_font_has_fails_the_build(handbook, builds, monkeypatch, capsys):
    """A letter that no font of the chain has shows as a gap in the PDF: the build of the volume fails with a named
    fault, and the book is not kept in the store, so the next build reports it again."""
    from mhb.__main__ import main
    inner = latex.prepare

    def gap(book, v, md, outdir, version, date, log=None):
        info, parts = inner(book, v, md, outdir, version, date, log)
        return ({**info, "missing_glyphs": {"\U0010fffd": 2}} if v.code == "Y1" else info), parts

    monkeypatch.setattr(latex, "prepare", gap)
    root = handbook()
    with open(os.path.join(root, SETS), "a", encoding="utf-8") as f:
        f.write("\nA sign: \U0010fffd.\n")
    line = open(os.path.join(root, SETS), encoding="utf-8").read().splitlines().index("A sign: \U0010fffd.") + 1
    out = os.path.join(root, "out")
    for _ in range(2):
        assert main(["build", "--root", root, "--version", "0.1.0", "--out", out]) == 1
        err = capsys.readouterr().err
        assert "fault: missing glyphs, no font of mhb/fonts.py CHAIN has \U0010fffd (U+10FFFD, 2 times)" in err
        assert f"  \U0010fffd (U+10FFFD) {SETS}:{line}\n" in err
        assert "1 failed: Y1" in err
    assert sorted(builds) == ["Y1", "Y1", "Y2"]


def test_a_box_past_the_margin_is_a_warning_also_from_the_store(handbook, builds, monkeypatch, capsys):
    """A line past the right margin, an Overfull \\hbox of 5 pt or more in the log of TeX, is a warning in the log of
    the build with its source line, and goes into report.json; the build passes. The boxes are kept with the book in
    the store, so a release that takes the book from there names them again: v0.1.74 had formulas up to 60 pt past
    the margin, and its log said nothing (math3-agent#149)."""
    from mhb.__main__ import main
    inner = latex.compile_pdf
    text = "A set has members, and this line of text runs past the margin."

    def wide(book, v, outdir, seed=""):
        info = inner(book, v, outdir, seed)
        if v.code == "Y1":
            open(os.path.join(outdir, "body.tex"), "w").write("\\section{Sets}\\label{sec-sets}\n" + text + "\n")
            open(os.path.join(outdir, "main.log"), "w").write(
                "Overfull \\hbox (52.1pt too wide) in paragraph at lines 2--2\n"
                "Overfull \\hbox (3.0pt too wide) in paragraph at lines 2--2\n")
        return info

    monkeypatch.setattr(latex, "compile_pdf", wide)
    root = handbook()
    with open(os.path.join(root, SETS), "a", encoding="utf-8") as f:
        f.write("\n" + text + "\n")
    line = open(os.path.join(root, SETS), encoding="utf-8").read().splitlines().index(text) + 1
    out = os.path.join(root, "out")
    for version in ("0.1.0", "0.1.1"):
        assert main(["build", "--root", root, "--version", version, "--out", out]) == 0
        err = capsys.readouterr().err
        assert "warning: 1 box past the right margin of the PDF by 5 pt or more, up to 52.1 pt" in err
        assert f"  52.1 pt text: {SETS}:{line}\n" in err
        assert "mhb build: boxes past the right margin by 5 pt or more in 1 volume: Y1 (1, up to 52.1 pt)" in err
        report = json.load(open(os.path.join(out, "report.json")))
        assert report["Y1"]["overfull"] == [{"pt": 52.1, "kind": "text", "at": f"{SETS}:{line}"}]
        assert "overfull" not in report["Y2"]           # no log of TeX: no list, and no warning
    assert sorted(builds) == ["Y1", "Y2"]                # the second build took both books from the store


def test_the_cache_line_counts_the_figures_and_the_pages(monkeypatch):
    monkeypatch.setattr(figs, "COUNTS", {"drawn": 12, "reused": 1460, "failed": 0})
    monkeypatch.setattr(reader, "PANDOC_RUNS", {"run": 2, "reused": 40})
    rows = [{"code": "S1", "pdf": "a", "cached": False}, {"code": "S2", "pdf": "b", "cached": True}]
    langs = [{"rows": [{"code": "S1", "pdf": "c", "cached": True}, {"code": "S2"}]}]
    assert publish.cache_line(rows, langs) == ("books: 1 rebuilt, 2 reused; figures: 12 drawn, 1460 reused; "
                                               "pages: 2 converted, 40 reused")


def test_the_pandoc_store_converts_a_text_once(monkeypatch):
    import shutil
    if not shutil.which("pandoc"):
        pytest.skip("pandoc is not installed")
    monkeypatch.setattr(reader, "PANDOC_RUNS", {"run": 0, "reused": 0})
    a = reader.pandoc("Some *text*.\n")
    b = reader.pandoc("Some *text*.\n")
    assert a == b and "<em>text</em>" in a and reader.PANDOC_RUNS == {"run": 1, "reused": 1}


def test_a_new_clone_takes_the_books_from_the_shared_store(handbook, builds, tmp_path):
    """The books are kept outside the clone (books_store()), so a fresh clone of the same commit builds nothing."""
    import shutil
    root = handbook()
    release_run(root, "0.1.0")
    builds.clear()
    other = str(tmp_path / "other")
    shutil.copytree(root, other, ignore=shutil.ignore_patterns(".cache"))
    rows, line = release_run(other, "0.1.1")
    assert builds == [] and line.startswith("books: 0 rebuilt, 2 reused;")


def test_a_figure_drawn_again_builds_no_book_again(handbook, builds):
    """tectonic writes the date in each PDF it makes, so a figure drawn again (after a new record, or in a new
    clone) has other bytes. The key reads the figures without the date and without their records (.hash), and the
    English book does not read the pictures of another language."""
    root = handbook()
    release_run(root, "0.1.0")
    figdir = os.path.join(root, ".cache", "figs", "Y1")
    os.makedirs(figdir, exist_ok=True)
    pdf = b"%PDF-1.5 <</Creator (tectonic) /CreationDate (D:20261215132045-00'00') >> /ID [(ab) (ab)] body"
    open(os.path.join(figdir, "y1-dots.pdf"), "wb").write(pdf)
    release_run(root, "0.1.1")
    builds.clear()
    open(os.path.join(figdir, "y1-dots.pdf"), "wb").write(pdf.replace(b"132045", b"150000").replace(b"ab", b"cd"))
    open(os.path.join(figdir, "y1-dots.hash"), "w").write("a new record\n")
    open(os.path.join(figdir, "y1-dots.vi.pdf"), "wb").write(b"%PDF-1.5 a picture with Vietnamese labels")
    rows, line = release_run(root, "0.1.2")
    assert builds == [] and line.startswith("books: 0 rebuilt, 2 reused;")
    open(os.path.join(figdir, "y1-dots.pdf"), "wb").write(pdf.replace(b"body", b"another drawing"))
    rows, line = release_run(root, "0.1.3")
    assert builds == ["Y1"]


def test_the_books_build_at_the_same_time(handbook, builds, monkeypatch):
    """With --jobs, the books that changed build in parallel; the report keeps the order of the volumes."""
    import threading

    from mhb.__main__ import main
    seen: set[int] = set()
    inner = latex.compile_pdf

    def slow(*a, **k):
        seen.add(threading.get_ident())
        time.sleep(0.2)
        return inner(*a, **k)

    monkeypatch.setattr(latex, "compile_pdf", slow)
    root = handbook()
    out = os.path.join(root, "out")
    assert main(["build", "--root", root, "--version", "0.1.0", "--out", out, "--jobs", "2"]) == 0
    assert sorted(builds) == ["Y1", "Y2"] and len(seen) == 2
    assert list(json.load(open(os.path.join(out, "report.json")))) == ["Y1", "Y2"]


def test_tectonic_starts_from_the_aux_files_of_the_last_build(tmp_path, monkeypatch):
    """latex.run_tex with a seed: a second build of a volume whose aux files do not change takes one pass."""
    import subprocess as sp
    calls: list[str] = []

    def fake(cmd, cwd, **k):
        calls.append(cwd)
        aux = os.path.join(cwd, "main.aux")
        n = open(aux).read().count("x") if os.path.exists(aux) else 0
        open(aux, "w").write("x" * min(n + 1, 3))          # stable after three passes from nothing
        open(os.path.join(cwd, "main.pdf"), "w").write("pdf")
        return sp.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(latex.subprocess, "run", fake)
    seed = str(tmp_path / "seed")
    for i, want in ((1, 4), (2, 1)):
        d = tmp_path / f"b{i}"
        d.mkdir()
        calls.clear()
        _, passes, _ = latex.run_tex(str(d), seed=seed)
        assert passes == want
    assert open(os.path.join(seed, "main.aux")).read() == "xxx"


def test_a_release_prunes_what_the_last_two_releases_did_not_use(tmp_path, monkeypatch):
    state = tmp_path / "state"
    builds = state / "handbook" / ".cache" / "build"
    store = tmp_path / "pandoc"
    monkeypatch.setenv("MHB_PANDOC_DIR", str(store))
    monkeypatch.setenv("MHB_WEB_DIR", str(tmp_path / "web"))
    old, kept = builds / "Y1-old", builds / "Y1-kept"
    for d in (old, kept, store / "ab"):
        d.mkdir(parents=True)
    (old / "main.pdf").write_text("x" * 100)
    (kept / "main.pdf").write_text("y")
    (store / "ab" / "old.html").write_text("z" * 10)
    now = time.time()
    os.utime(old, (now - 3 * 3600, now - 3 * 3600))
    os.utime(store / "ab" / "old.html", (now - 3 * 3600, now - 3 * 3600))
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now - 3600))
    with open(state / "history.jsonl", "w") as f:
        f.write(json.dumps({"run": "20200101-000000", "exit": 0, "release": "v0.1.0"}) + "\n")
        f.write(json.dumps({"run": stamp, "exit": 0, "release": "v0.1.1"}) + "\n")
        f.write(json.dumps({"run": "29990101-000000", "exit": 0, "dry_run": True, "release": "v0.1.2"}) + "\n")
    freed = publish.prune_caches(str(state), time.strftime("%Y%m%d-%H%M%S"))
    assert freed == 110 and not old.exists() and kept.exists()
    assert not (store / "ab" / "old.html").exists()


def test_the_book_key_leaves_out_the_version(handbook):
    from mhb.__main__ import volume_key
    from mhb.book import Book
    root = handbook()
    book = Book(root)
    book.collect()
    v = book.volumes[0]
    md = book.markdown(v)[0]
    assert volume_key(book, v, md, {"pdf"}) == volume_key(Book(root), v, md, {"pdf"})
    assert volume_key(book, v, md, {"pdf"}) != volume_key(book, v, md + "x", {"pdf"})
    assert volume_key(book, v, md, {"pdf"}) != volume_key(book, v, md, {"pdf", "epub"})


def test_a_new_volume_in_the_edition_changes_no_other_key(handbook):
    """content/series.yaml lists the volumes of the edition; no book prints that list, so a new volume there does not
    build the other books again. Its title does go into every book."""
    from mhb.__main__ import volume_key
    from mhb.book import Book
    root = handbook()
    p = os.path.join(root, "content", "series.yaml")

    def key():
        book = Book(root)
        book.collect()
        v = book.volume("Y1")
        return volume_key(book, v, book.markdown(v)[0], {"pdf"})

    k = key()
    text = open(p).read()
    assert "volumes:" in text
    open(p, "w").write(text.replace("volumes: [", "volumes: [Y9, "))
    assert key() == k
    open(p, "w").write(text.replace("title: ", "title: New ", 1))
    assert key() != k


def test_the_priority_of_the_tools_is_not_in_the_key_of_the_books(tmp_path, monkeypatch):
    """MHB_NICE (latex.nice) sets the priority of pandoc and tectonic, not the books: a new nice() gives the same
    input key of each volume, and book_builder_hash reads the nice() of mhb 0.2.46 in its place. Another change of
    latex.py gives a new key."""
    import shutil

    from mhb import __main__ as cli
    from mhb.paths import HERE
    assert len(cli._NICE.findall(open(os.path.join(HERE, "latex.py"), encoding="utf-8").read())) == 1
    assert cli._NICE_AS_HASHED in cli._builder_bytes(os.path.join(HERE, "latex.py")).decode("utf-8")

    def key(edit) -> str:
        here = tmp_path / f"mhb{len(list(tmp_path.iterdir()))}"
        shutil.copytree(HERE, here, ignore=shutil.ignore_patterns("__pycache__", "assets"))
        p = here / "latex.py"
        p.write_text(edit(p.read_text(encoding="utf-8")), encoding="utf-8")
        monkeypatch.setattr(cli, "HERE", str(here))
        cli.book_builder_hash.cache_clear()
        try:
            return cli.book_builder_hash()
        finally:
            cli.book_builder_hash.cache_clear()

    same = key(lambda t: t)
    new_nice = key(lambda t: cli._NICE.sub(lambda _: 'def nice() -> list[str]:\n    return ["nice", "-n", "3"]\n\n\n',
                                           t, count=1))
    other = key(lambda t: t + "\n# a change that a book can see\n")
    assert new_nice == same != other
