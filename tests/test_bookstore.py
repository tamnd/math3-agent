"""Tests of the store of built books (mhb/bookstore.py): the keys that decide when a book is built again, and the
prune.

    uv run pytest tests/test_bookstore.py
"""

from __future__ import annotations

import os
import time

from mhb import bookstore, figs

PDF = (b"%PDF-1.5\n1 0 obj\n<< /Type /Catalog >>\nendobj\n2 0 obj\n<< /Producer (xdvipdfmx) "
       b"/CreationDate (D:20261215132045-00'00') >>\nendobj\ntrailer\n<< /Size 3 /Root 1 0 R /Info 2 0 R "
       b"/ID [<ab><ab>] >>\nstartxref\n9\n%%EOF\n")


def drawn(path, data: bytes, sha: str) -> str:
    open(path, "wb").write(data)
    figs.pdf_info(str(path), figs.Record("y1-dots", "figures/y1.py", "dots", ["a", "b"], sha))
    return str(path)


def test_a_figure_counts_without_its_dates_and_its_record(tmp_path):
    a = drawn(tmp_path / "a.pdf", PDF, "1" * 64)
    b = drawn(tmp_path / "b.pdf", PDF.replace(b"132045", b"170000").replace(b"<ab><ab>", b"<cd><cd>"), "2" * 64)
    assert open(a, "rb").read() != open(b, "rb").read()
    assert bookstore.figure_bytes(a) == bookstore.figure_bytes(b)
    figs.pdf_info(b, figs.Record("y1-dots", "figures/y1.py", "dots", ["c"], "3" * 64))     # a second record
    assert bookstore.figure_bytes(a) == bookstore.figure_bytes(b)
    c = drawn(tmp_path / "c.pdf", PDF.replace(b"Catalog", b"Catalog /Lang (vi)"), "1" * 64)
    assert bookstore.figure_bytes(a) != bookstore.figure_bytes(c)


def test_a_book_reads_only_the_figures_of_its_language(tmp_path):
    for f in ("x.pdf", "x.vi.pdf", "x.fr.pdf", "x.hash", "y.svg"):
        (tmp_path / f).write_text(f)
    names = lambda lang: [os.path.basename(f) for f in bookstore.figures(str(tmp_path), lang)]   # noqa: E731
    assert names(None) == ["x.pdf", "y.svg"]
    assert names("vi") == ["x.pdf", "x.vi.pdf", "y.svg"]


def test_the_output_key_leaves_out_the_clone_and_takes_the_sources(tmp_path):
    parts = {"tex/body.tex": f"\\includegraphics{{{tmp_path}/a/.cache/figs/Y1/x.pdf}}", "cover": b"png"}
    k = bookstore.output_key(parts, [], str(tmp_path / "a"), {"pdf", "epub"})
    moved = {"tex/body.tex": f"\\includegraphics{{{tmp_path}/b/.cache/figs/Y1/x.pdf}}", "cover": b"png"}
    assert bookstore.output_key(moved, [], str(tmp_path / "b"), {"pdf", "epub"}) == k
    assert bookstore.output_key({**parts, "cover": b"png2"}, [], str(tmp_path / "a"), {"pdf", "epub"}) != k
    assert bookstore.output_key(parts, [], str(tmp_path / "a"), {"pdf"}) != k
    assert bookstore.output_key(parts, [], str(tmp_path / "a"), {"pdf", "epub", "tex"}) == k


def test_a_key_links_to_a_book(tmp_path):
    f = tmp_path / "main.pdf"
    f.write_text("pdf")
    assert bookstore.lookup("a" * 20) == ""
    bookstore.put("b" * 32, [str(f)])
    bookstore.link("a" * 20, "b" * 32)
    assert bookstore.lookup("a" * 20) == "b" * 32
    assert bookstore.complete("b" * 32, {"pdf"}) and not bookstore.complete("b" * 32, {"pdf", "epub"})
    assert not [d for d in os.listdir(bookstore.root()) if d.startswith(".new-")]


def entry(key: str, size: int, age_h: float) -> str:
    d = bookstore.entry(key)
    os.makedirs(d)
    open(os.path.join(d, "main.pdf"), "wb").write(b"x" * size)
    t = time.time() - age_h * 3600
    os.utime(d, (t, t))
    return d


def test_the_prune_removes_the_books_that_no_recent_run_used():
    now = time.time()
    old, last, this = entry("a" * 32, 100, 50), entry("b" * 32, 10, 5), entry("c" * 32, 1, 0)
    bookstore.link("1" * 20, "a" * 32)
    bookstore.link("2" * 20, "b" * 32)
    half = os.path.join(bookstore.root(), ".new-abc")
    os.makedirs(half)
    os.utime(half, (now - 30 * 3600, now - 30 * 3600))
    freed = bookstore.prune(before=now - 24 * 3600, keep_after=now - 60, cap_mb=1000)
    assert freed == 100
    assert not os.path.exists(old) and os.path.exists(last) and os.path.exists(this) and not os.path.exists(half)
    assert bookstore.lookup("1" * 20) == "" and bookstore.lookup("2" * 20) == "b" * 32


def test_the_prune_keeps_the_store_under_its_cap_but_never_the_books_of_this_run():
    now = time.time()
    a, b, c = entry("a" * 32, 600_000, 3), entry("b" * 32, 600_000, 2), entry("c" * 32, 600_000, 0)
    bookstore.prune(before=now - 24 * 3600, keep_after=now - 60, cap_mb=1)
    assert not os.path.exists(a) and not os.path.exists(b) and os.path.exists(c)    # c is over the cap alone
    d = entry("d" * 32, 600_000, 1)
    bookstore.prune(before=now - 24 * 3600, keep_after=now - 2 * 3600, cap_mb=1)
    assert os.path.exists(c) and os.path.exists(d)


def test_the_aux_files_stay_through_the_prune():
    seed = os.path.join(bookstore.root(), "aux", "Y1")
    os.makedirs(seed)
    open(os.path.join(seed, "main.aux"), "w").write("x")
    os.utime(seed, (0, 0))
    bookstore.prune(before=time.time(), keep_after=time.time(), cap_mb=0)
    assert os.path.exists(os.path.join(seed, "main.aux"))


def test_the_fonts_are_found_in_the_tectonic_cache_of_xdg_cache_home(tmp_path, monkeypatch):
    """tectonic on Linux keeps its bundle under $XDG_CACHE_HOME/tectonic. On server1 on 2026-12-16 mhb looked only in
    ~/.cache, found no fallback font, and wrapped no ∎ in \\mhbfb; when another job filled ~/.cache, the same books
    had other sources, and every book was built again."""
    from mhb import fonts
    data = tmp_path / "xdg" / "tectonic" / "bundles" / "data" / "abc"
    data.mkdir(parents=True)
    (data / "FreeSerif.otf").write_bytes(b"font")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg"))
    monkeypatch.delenv("TECTONIC_CACHE_DIR", raising=False)
    assert os.path.samefile(fonts._find("FreeSerif.otf"), data / "FreeSerif.otf")
    monkeypatch.setenv("TECTONIC_CACHE_DIR", str(tmp_path / "tc"))
    assert os.path.samefile(fonts._find("FreeSerif.otf"), data / "FreeSerif.otf")    # also in the folders after it
    assert fonts._find("UnBatang.ttf") is None
