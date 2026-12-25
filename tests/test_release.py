"""Tests of `mhb release` that need neither GitHub nor a TeX build: the stable names, the states and the notes.

    uv run pytest tests/test_release.py
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from mhb import release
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
    whole = {"current": 0, "stale": 0, "draft": 19, "missing": 0, "behind": 0, "total": 19, "faults": 0,
             "chapters": [2, 2]}
    none = {"current": 0, "stale": 1, "draft": 5, "missing": 13, "behind": 2, "total": 19, "faults": 0,
            "chapters": [0, 2]}
    part = {"current": 0, "stale": 1, "draft": 9, "missing": 8, "behind": 1, "total": 19, "faults": 0,
            "chapters": [1, 2]}
    bad = dict(whole, faults=3)
    langs = [{"tag": "vi", "name": "Tiếng Việt", "state": "active",
              "rows": [{"code": "Z0", "title": "Chẵn và lẻ", "name": "Z0-even-and-odd-vi", "translation": whole,
                        "pdf": "b.pdf", "epub": "b.epub"},
                       {"code": "Z1", "title": "Z1", "name": "Z1-x-vi", "translation": none},
                       {"code": "Z2", "title": "Z2", "name": "Z2-x-vi", "translation": part, "pdf": "c.pdf"},
                       {"code": "Z3", "title": "Z3", "name": "Z3-x-vi", "translation": bad}]},
             {"tag": "ja", "name": "日本語", "state": "planned", "rows": []}]
    text = notes("v0.2.0", "2abe01c6a2ca0000", "0.2.0", rows, "tamnd/math3-handbook", langs)
    assert "Tiếng Việt (vi): active." in text
    assert ("| Z0 Chẵn và lẻ | draft, not reviewed | 19 of 19 | "
            "[PDF](https://github.com/tamnd/math3-handbook/releases/download/v0.2.0/Z0-even-and-odd-vi.pdf)") in text
    assert "| Z1 Z1 | not included: no whole chapter yet | 6 of 19 |  |" in text
    assert ("| Z2 Z2 | draft, not reviewed; 1 of 2 chapters in Tiếng Việt; the rest in English; 1 stale; "
            "1 behind the English text | 10 of 19 | [PDF](") in text
    assert "| Z3 Z3 | not included: 3 faults of mhb check --lang | 19 of 19 |" in text
    assert "A volume is in a language when at least one of its chapters is whole in it" in text
    assert "日本語 (ja): planned, not in this release." in text
    assert "—" not in text and "–" not in text


def _translations(root: str, tmp_path, monkeypatch) -> tuple[dict, list]:
    """release.translations() on the test handbook with Vietnamese active; the build is a fake that writes empty
    files. Gives the row of Z0 and the volumes that the build got."""
    import os

    import mhb.__main__ as cli
    from mhb import languages, release
    from mhb.book import Book

    own = open(languages.path(), encoding="utf-8").read()
    open(os.path.join(root, "i18n", "languages.yaml"), "w", encoding="utf-8").write(
        own.replace("state: planned", "state: active", 1))
    built = []

    def fake_main(argv):
        d = argv[argv.index("--out") + 1]
        built.append(argv[argv.index("--volume") + 1])
        os.makedirs(d, exist_ok=True)
        report = {}
        for code in built[-1].split(","):
            report[code] = {ext: os.path.join(d, f"{code}.{ext}") for ext in ("pdf", "epub")}
            for p in report[code].values():
                open(p, "w").write("book")
        json.dump(report, open(os.path.join(d, "report.json"), "w"))
        return 0
    monkeypatch.setattr(cli, "main", fake_main)
    vols = [v for v in Book(root).volumes if v.chapters]
    got = release.translations(root, vols, str(tmp_path / "out"), "9.9.9", [], only={"vi"})
    row = next(r for r in got[0]["rows"] if r["code"] == "Z0")
    return row, built


@pytest.fixture
def hb(tmp_path):
    import os
    import shutil
    root = str(tmp_path / "h")
    shutil.copytree(os.path.join(os.path.dirname(__file__), "..", "testdata", "handbook"), root)
    return root


def test_a_volume_with_no_whole_chapter_is_not_in_the_language(hb, tmp_path, monkeypatch):
    """Z0 has a part of its first chapter in Vietnamese: no chapter is whole, so no Vietnamese book."""
    row, built = _translations(hb, tmp_path, monkeypatch)
    assert row["translation"]["chapters"] == [0, 2] and built == [] and "pdf" not in row
    assert release.lang_state(row["translation"], "Tiếng Việt") == "not included: no whole chapter yet"


def test_a_volume_with_one_whole_chapter_of_two(hb, tmp_path, monkeypatch):
    """The first chapter of Z0 is whole in Vietnamese: the book of the language has it, and the second chapter in
    English with the note "not translated yet"."""
    from conftest import translate
    assert translate(hb, "/01-parity/")
    row, built = _translations(hb, tmp_path, monkeypatch)
    assert row["translation"]["chapters"] == [1, 2] and built == ["Z0"]
    assert row["pdf"].endswith("Z0-even-and-odd-vi.pdf")
    assert release.lang_state(row["translation"], "Tiếng Việt") == (
        "draft, not reviewed; 1 of 2 chapters in Tiếng Việt; the rest in English")


def test_a_whole_volume_in_the_language(hb, tmp_path, monkeypatch):
    from conftest import translate
    translate(hb)
    row, built = _translations(hb, tmp_path, monkeypatch)
    assert row["translation"]["chapters"] == [2, 2] and row["translation"]["missing"] == 0 and built == ["Z0"]
    assert release.lang_state(row["translation"], "Tiếng Việt") == "draft, not reviewed"


def test_a_stale_page_stays_in_the_book(hb, tmp_path, monkeypatch):
    """A reviewed page whose English file changed since is stale: the website shows that translation, so the book does
    too, and the notes count it."""
    import os

    from conftest import translate
    translate(hb)
    rel = "i18n/vi/Z0-even-and-odd/02-odd-sums/01-squares.md"
    p = os.path.join(hb, rel)
    text = open(p, encoding="utf-8").read()
    assert 'reviewed_by: ""' in text
    open(p, "w", encoding="utf-8").write(text.replace('reviewed_by: ""', "reviewed_by: R").replace(
        "source_hash: ", "source_hash: 0", 1))
    row, built = _translations(hb, tmp_path, monkeypatch)
    t = row["translation"]
    assert t["stale"] == 1 and t["chapters"] == [2, 2] and built == ["Z0"] and "pdf" in row
    assert release.lang_state(t, "Tiếng Việt") == "draft, not reviewed; 1 stale"


def test_a_release_with_a_whole_translation(tmp_path, monkeypatch):
    """A dry run on a copy of the test handbook where Vietnamese is active and Z0 is whole in it: the release adds
    Z0-even-and-odd-vi.pdf and .epub. Needs pandoc and tectonic."""
    import os
    import shutil
    import subprocess

    import pytest
    if shutil.which("pandoc") is None or shutil.which("tectonic") is None:
        pytest.skip("needs pandoc and tectonic")
    from conftest import translate

    from mhb import languages
    root = str(tmp_path / "h")
    shutil.copytree(os.path.join(os.path.dirname(__file__), "..", "testdata", "handbook"), root)
    translate(root)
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
