"""Tests of the loader of the content format: series.yaml, volume.yaml, chapter.yaml and the folders.

    uv run pytest
"""

from __future__ import annotations

import os

from mhb import content
from mhb.book import out_name


def test_the_sample_loads(handbook):
    book = content.load(handbook())
    assert list(book.diags) == []
    assert (book.series.title, book.series.author) == ("Math 3.0", "Duc-Tam Nguyen")
    y1, y2 = book.volumes
    assert (y1.code, y1.slug, y1.level, y1.budget, y1.shelf) == ("Y1", "counting", "elementary", 20, "Y")
    assert y2.prerequisites == ["Y1"]
    ch = y1.chapters[0]
    assert (ch.num, ch.folder, ch.title, ch.label) == (1, "01-small-numbers", "Small numbers", "sec:small-numbers")
    assert [f.slug for f in ch.sections] == ["sets", "pairs"]
    assert ch.figures == ["y1-dots"] and ch.solutions is not None and ch.notes is not None
    assert ch.sections[0].line0 == 4


def test_the_file_name_of_a_volume(handbook):
    book = content.load(handbook())
    assert out_name(book.volumes[0], "0.1.0") == "Y1-counting-0.1.0"


def test_entries_outside_the_format(handbook):
    root = handbook({
        "content/Y1-counting/notes.txt": "a stray file",
        "content/Y1-counting/01-small-numbers/draft.md": "---\ntitle: Draft\n---\n",
        "content/Y9-other/volume.yaml": "code: Y9\n",
    })
    got = {(d.code, d.path) for d in content.load(root).diags}
    assert ("S001", "content/Y1-counting/notes.txt") in got
    assert ("S001", "content/Y1-counting/01-small-numbers/draft.md") in got
    assert ("S001", "content/Y9-other") in got


def test_yaml_faults(handbook):
    root = handbook({
        "content/Y1-counting/volume.yaml": "code: Y1\nslug: counting\ntitle: Counting\nlevel: kindergarten\n"
                                           "budget: twenty\nchapters: [01-small-numbers]\n",
        "content/Y1-counting/01-small-numbers/02-pairs.md": "No front matter.\n",
        "content/Y2-adding/01-sums/chapter.yaml": "title: [Sums\n",
    })
    got = [(d.code, d.path, d.line) for d in content.load(root).diags]
    assert ("S003", "content/Y1-counting/volume.yaml", 4) in got        # level
    assert ("S003", "content/Y1-counting/volume.yaml", 5) in got        # budget
    assert ("S003", "content/Y1-counting/01-small-numbers/02-pairs.md", 1) in got
    assert any(c == "S003" and p == "content/Y2-adding/01-sums/chapter.yaml" for c, p, _ in got)


def test_undergraduate_volumes_need_a_year(handbook):
    root = handbook({"content/Y2-adding/volume.yaml": "code: Y2\nslug: adding\ntitle: Adding\n"
                                                      "level: undergraduate\nbudget: 20\nchapters: [01-sums]\n"})
    msgs = [d.msg for d in content.load(root).diags]
    assert msgs == ["`year` must be 1 to 4 at the undergraduate level"]


def test_volumes_and_chapters_not_written_yet(handbook):
    # a volume of series.yaml with no folder is not started, and a chapter of volume.yaml with no folder is not
    # written yet: neither is a fault, and the written chapters keep their numbers
    y1 = ("code: Y1\nslug: counting\ntitle: Counting\nlevel: elementary\nbudget: 20\nprerequisites: []\n"
          "chapters:\n  - 01-before\n  - 01-small-numbers\n")
    root = handbook({"content/series.yaml": "title: Math 3.0\nauthor: A\nvolumes: [Y1, Y2, Y3]\n",
                     "content/Y1-counting/volume.yaml": y1})
    book = content.load(root)
    assert [(d.code, d.msg) for d in book.diags] == []
    assert book.volume("Y3") is None
    vol = book.volume("Y1")
    assert vol.planned == ["01-before"] and [c.num for c in vol.chapters] == [2]


def test_the_hash_of_a_source():
    assert content.source_hash("abc") == "ba7816bf"
    assert os.path.sep not in content.anchor("A, B/C") and content.anchor("Rank and nullity") == "rank-and-nullity"
