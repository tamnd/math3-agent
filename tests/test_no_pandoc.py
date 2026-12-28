"""With no pandoc on PATH, `mhb check` has no dry run of the web reader (P001). It says so in one line, also for a
result from the store of checks, and with MHB_PANDOC=need (mhb release, scripts/volcheck.sh) it is a fault. On
2026-12-28 server4 had no pandoc, and the per-volume checks there passed with no P001 and no word about it."""
from __future__ import annotations

import shutil

import pytest

from mhb import check as chk
from mhb.book import Book
from mhb.check import check

LINE = "P001 skipped: no pandoc on PATH"


@pytest.fixture
def no_pandoc(monkeypatch, tmp_path):
    """A computer with no pandoc that asks for the dry run of the reader (no --no-web, no MHB_NO_WEB)."""
    from mhb import texcheck
    real = shutil.which
    monkeypatch.setattr(shutil, "which", lambda name, *a, **k: None if name == "pandoc" else real(name, *a, **k))
    monkeypatch.delenv("MHB_NO_WEB", raising=False)
    monkeypatch.setenv("MHB_WEB_DIR", str(tmp_path / "web-store"))
    monkeypatch.setattr(texcheck, "katex_dir", lambda: None)
    monkeypatch.setattr(chk, "_said_pandoc", False)


def _p001(book: Book, web: bool = True) -> list:
    return [(d.level, d.path, d.msg) for d in check(book, None, web_pages=web) if d.code == "P001"]


def test_with_no_pandoc_the_check_says_that_p001_did_not_run(handbook, no_pandoc, monkeypatch, capsys):
    root = handbook()
    assert _p001(Book(root)) == []
    assert capsys.readouterr().err.count(LINE) == 1
    # the same files again: the result comes from the store, and it says it too
    monkeypatch.setattr(chk, "_said_pandoc", False)
    assert _p001(Book(root)) == []
    err = capsys.readouterr().err
    assert "nothing that the check reads changed" in err and err.count(LINE) == 1
    # --no-web and MHB_NO_WEB=1 mean it: no line
    monkeypatch.setattr(chk, "_said_pandoc", False)
    assert _p001(Book(root), web=False) == []
    monkeypatch.setenv("MHB_NO_WEB", "1")
    assert _p001(Book(root)) == []
    assert LINE not in capsys.readouterr().err


def test_with_mhb_pandoc_need_no_pandoc_is_a_fault(handbook, no_pandoc, monkeypatch, capsys):
    root = handbook()
    assert _p001(Book(root)) == []      # a pass in the store, from a check that did not need pandoc
    monkeypatch.setenv("MHB_PANDOC", "need")
    first = Book(root).volumes[0].yaml_rel
    found = _p001(Book(root))
    assert [(level, path) for level, path, _ in found] == [("fault", first)]
    assert "no pandoc on PATH" in found[0][2]
    # with --no-web there is no dry run to need
    assert _p001(Book(root), web=False) == []


def test_the_fault_of_a_translation_is_at_its_translated_folder(handbook, no_pandoc, monkeypatch):
    root = handbook()
    monkeypatch.setenv("MHB_PANDOC", "need")
    book = Book(root, "vi")
    first = book.volumes[0].yaml_rel.removeprefix("content/")
    assert [(level, path) for level, path, _ in _p001(book)] == [("fault", f"i18n/vi/{first}")]


def test_the_key_of_a_check_holds_the_fault_of_no_pandoc(handbook, no_pandoc, monkeypatch):
    """With no pandoc, MHB_PANDOC=need changes the result of a check with the dry run, and so its key; with --no-web
    it changes nothing."""
    root = handbook()
    plain = chk.check_key(Book(root), None, True)
    plain_no_web = chk.check_key(Book(root), None, False)
    monkeypatch.setenv("MHB_PANDOC", "need")
    assert chk.check_key(Book(root), None, True) != plain
    assert chk.check_key(Book(root), None, False) == plain_no_web


def test_a_release_needs_pandoc(monkeypatch):
    """mhb release checks with MHB_PANDOC=need and MHB_KATEX=need, and gives back the values it found."""
    from mhb import release
    seen = {}

    def fake(book, codes):
        import os
        seen.update(katex=os.environ.get("MHB_KATEX"), pandoc=os.environ.get("MHB_PANDOC"))
        return chk.Diags()

    monkeypatch.setattr(chk, "check", fake)
    monkeypatch.setenv("MHB_PANDOC", "")
    release.faults(None)
    assert seen == {"katex": "need", "pandoc": "need"}
    import os
    assert os.environ["MHB_PANDOC"] == "" and "MHB_KATEX" not in os.environ


def test_volcheck_does_not_start_with_no_pandoc(tmp_path):
    """scripts/volcheck.sh with no pandoc on PATH: rc=3 and its RESULT line, before a slot, a fetch or a checkout."""
    import os
    import subprocess
    script = os.path.join(os.path.dirname(__file__), "..", "scripts", "volcheck.sh")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    for tool in ("mkdir", "date"):
        os.symlink(shutil.which(tool), bin_ / tool)
    env = {"PATH": str(bin_), "MATH3_ROOT": str(tmp_path / "m3"), "HOME": str(tmp_path)}
    r = subprocess.run([shutil.which("bash"), script, "main", "C9", "en"], env=env, capture_output=True, text=True,
                       timeout=60)
    assert r.returncode == 3, r.stderr
    line = (tmp_path / "m3" / "chk" / "logs" / "results.txt").read_text()
    assert line.startswith("RESULT main - C9 en rc=3 ") and "no pandoc on PATH, not started" in line
    assert not (tmp_path / "m3" / "chk" / "hb.git").exists()
    env["MHB_PANDOC"] = "no"        # a host that means it: the script goes on (to the disk test, with no df)
    r = subprocess.run([shutil.which("bash"), script, "main", "C9", "en"], env=env, capture_output=True, text=True,
                       timeout=60)
    assert r.returncode != 3
