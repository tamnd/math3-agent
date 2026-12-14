"""Tests of `mhb release` that need neither GitHub nor a TeX build: the stable names, the states and the notes.

    uv run pytest tests/test_release.py
"""

from __future__ import annotations

from types import SimpleNamespace

from mhb.__main__ import main
from mhb.release import notes, stable_name, status


def vol(written: int, planned: int):
    return SimpleNamespace(code="S11", slug="expressions-and-equations", title="Expressions and Equations",
                           chapters=[object()] * written, planned=["x"] * planned)


def test_stable_name_has_no_version():
    assert stable_name(vol(12, 0)) == "S11-expressions-and-equations"


def test_status():
    assert status(vol(12, 0)) == "complete"
    assert status(vol(8, 3)) == "draft, 8 of 11 chapters"


def test_notes_link_each_file():
    rows = [{"code": "S11", "title": "Expressions and Equations", "name": "S11-expressions-and-equations",
             "state": "complete", "pages": 236, "figures": 158, "exercises": 233, "pdf": "a.pdf", "epub": "a.epub"}]
    text = notes("v0.1.0", "2abe01c6a2ca0000", "0.1.3", rows, "tamnd/math3-handbook")
    assert "releases/download/v0.1.0/S11-expressions-and-equations.pdf" in text
    assert "releases/download/v0.1.0/S11-expressions-and-equations.epub" in text
    assert "| S11 Expressions and Equations | complete | 236 | 158 | 233 |" in text
    assert "Built from 2abe01c6a2ca with mhb 0.1.3." in text
    assert "—" not in text and "–" not in text


def test_release_needs_a_tag():
    assert main(["release"]) == 2


def test_notes_give_the_state_of_each_language():
    rows = [{"code": "Z0", "title": "Even and Odd", "name": "Z0-even-and-odd", "state": "complete", "pdf": "a.pdf"}]
    whole = {"current": 0, "stale": 0, "draft": 19, "missing": 0, "behind": 0, "total": 19, "faults": 0}
    part = {"current": 0, "stale": 1, "draft": 5, "missing": 13, "behind": 2, "total": 19, "faults": 0}
    langs = [{"tag": "vi", "name": "Tiếng Việt", "state": "active",
              "rows": [{"code": "Z0", "title": "Chẵn và lẻ", "name": "Z0-even-and-odd-vi", "translation": whole,
                        "pdf": "b.pdf", "epub": "b.epub"},
                       {"code": "Z1", "title": "Z1", "name": "Z1-x-vi", "translation": part}]},
             {"tag": "ja", "name": "日本語", "state": "planned", "rows": []}]
    text = notes("v0.2.0", "2abe01c6a2ca0000", "0.2.0", rows, "tamnd/math3-handbook", langs)
    assert "Tiếng Việt (vi): active." in text
    assert ("| Z0 Chẵn và lẻ | draft, not reviewed | 19 of 19 | "
            "[PDF](https://github.com/tamnd/math3-handbook/releases/download/v0.2.0/Z0-even-and-odd-vi.pdf)") in text
    assert "| Z1 Z1 | not included: 13 missing, 1 stale, 2 behind the English text | 6 of 19 |  |" in text
    assert "日本語 (ja): planned, not in this release." in text
    assert "—" not in text and "–" not in text


def test_a_release_with_a_whole_translation(tmp_path, monkeypatch):
    """A dry run on a copy of the test handbook where Vietnamese is active and Z0 is whole in it: the release adds
    Z0-even-and-odd-vi.pdf and .epub. Needs pandoc and tectonic."""
    import os
    import shutil
    import subprocess

    import pytest
    if shutil.which("pandoc") is None or shutil.which("tectonic") is None:
        pytest.skip("needs pandoc and tectonic")
    from mhb import languages
    from mhb.book import Book
    from mhb.content import source_hash
    root = str(tmp_path / "h")
    shutil.copytree(os.path.join(os.path.dirname(__file__), "..", "testdata", "handbook"), root)
    vi = languages.language("vi", root)
    for rel in languages.sources(Book(root).volume("Z0")):
        p = os.path.join(root, languages.translated(vi, rel))
        if os.path.exists(p):
            continue
        en = open(os.path.join(root, rel), encoding="utf-8").read()
        meta = f"source: {rel}\nsource_hash: {source_hash(en)}\ntranslator: t\nreviewed_by: \"\"\n"
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if rel.endswith(".yaml"):
            text = meta + en
        else:
            head, body = en.split("---\n", 2)[1:]
            text = "---\n" + head + meta + "---\n" + body
        open(p, "w", encoding="utf-8").write(text)
    own = open(languages.path(), encoding="utf-8").read()
    os.makedirs(os.path.join(root, "i18n"), exist_ok=True)
    open(os.path.join(root, "i18n", "languages.yaml"), "w", encoding="utf-8").write(
        own.replace("state: planned", "state: active", 1))
    assert languages.language("vi", root).state == "active"
    for args in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
        subprocess.run(["git", "-C", root, *args], check=True)
    assert main(["release", "v9.9.9", "--root", root, "--volume", "Z0", "--dry-run"]) == 0
    out = os.path.join(root, ".cache", "release", "9.9.9")
    names = set(os.listdir(out))
    assert {"Z0-even-and-odd.pdf", "Z0-even-and-odd-vi.pdf", "Z0-even-and-odd-vi.epub"} <= names
    text = open(os.path.join(out, "NOTES.md"), encoding="utf-8").read()
    assert "| Z0 Chẵn và lẻ | draft, not reviewed | 19 of 19 |" in text
