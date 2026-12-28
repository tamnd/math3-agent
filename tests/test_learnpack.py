"""Tests of `mhb pack` (mhb/learnpack.py): the text of the handbook as one file for learn3.

    uv run pytest tests/test_learnpack.py
"""

from __future__ import annotations

import json
import os
import shutil
import zipfile

import pytest

from mhb import learnpack, md
from mhb.__main__ import main

ROOT = os.path.join(os.path.dirname(__file__), "..", "testdata", "handbook")
pandoc = pytest.mark.skipif(not shutil.which("pandoc"), reason="needs pandoc")


class Pack:
    def __init__(self, path):
        with zipfile.ZipFile(path) as z:
            self.files = {n: z.read(n) for n in z.namelist()}

    def json(self, name: str):
        return json.loads(self.files[name + ".json"])

    def text(self, name: str) -> str:
        return self.files[name + ".html"].decode()

    def items(self) -> dict:
        return {i["label"]: i for i in self.json("items")}

    def sections(self) -> dict:
        return {s["path"]: s for v in self.json("volumes") for c in v["chapters"] for s in c["sections"]}


def pack(root, *more: str, edition: str = "1") -> Pack:
    assert main(["pack", "--root", str(root), "--edition", edition, "--jobs", "1", *more]) == 0
    return Pack(os.path.join(str(root), "build", f"math-{edition}.pack"))


@pytest.fixture(scope="module")
def z0(tmp_path_factory):
    if not shutil.which("pandoc"):
        pytest.skip("needs pandoc")
    root = str(tmp_path_factory.mktemp("pack") / "handbook")
    shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns("build", ".cache"))
    return pack(root)


# ------------------------------------------------------------------ the test volume Z0
def test_the_tables_of_z0(z0):
    p = z0.json("pack")
    assert p["format"] == 1 and p["edition"] == "1" and p["languages"] == ["en", "vi"]
    assert p["license"]["url"].startswith("https://creativecommons.org/")
    assert p["kinds"]["theorem"] == {"is": "statement", "name": {"en": "Theorem", "vi": "Định lý"}}
    assert p["kinds"]["exercise"]["is"] == p["kinds"]["check"]["is"] == "exercise"
    assert p["kinds"]["proof"]["is"] == p["kinds"]["parents"]["is"] == "box"
    assert "figure" not in p["kinds"] and "equation" not in p["kinds"]
    n = p["counts"]
    assert n["sections"] == len(z0.sections()) and n["items"] == len(z0.items())
    assert n["figures"] == sum(f.startswith("figures/") for f in z0.files)
    assert z0.json("shelves") == [{"code": "Z", "title": {"en": "Z"}, "volumes": ["Z0"]}]


def test_the_chapters_and_sections(z0):
    front, one, two, back = z0.json("volumes")[0]["chapters"]
    assert [front["number"], one["number"], two["number"], back["number"]] == ["", "1", "2", ""]
    assert front["title"] == {"en": "Before you start", "vi": "Trước khi bắt đầu"}
    assert one["title"] == {"en": "Parity", "vi": "Tính chẵn lẻ"}
    assert set(two["title"]) == {"en"}
    rows = [(s["path"], s["kind"], s.get("number", "")) for s in one["sections"]]
    assert rows[:3] == [("Z0/01-parity", "opening", ""), ("Z0/01-parity/01-even-and-odd", "section", "1.1"),
                        ("Z0/01-parity/02-sums", "section", "1.2")]
    assert [k for _, k, _ in rows[3:]] == ["notes", "summary", "exercises", "works"]
    assert back["sections"][0]["number"] == "A"


def test_a_translated_file_is_a_section_in_its_language(z0):
    """An English file in the translated book is not in the pack: learn3 shows the English text itself."""
    s = z0.sections()
    assert s["Z0/01-parity/01-even-and-odd"]["state"] == {"vi": "draft"}
    assert "state" not in s["Z0/01-parity/02-sums"]
    assert "sections/vi/Z0/01-parity/01-even-and-odd.html" in z0.files
    assert "sections/vi/Z0/01-parity/02-sums.html" not in z0.files
    assert z0.items()["def:even"]["title"]["vi"] == "Số chẵn và số lẻ"
    assert set(z0.items()["def:square"]["title"]) == {"en"}


def test_a_label_is_an_id_and_an_address(z0):
    text = z0.text("sections/en/Z0/01-parity/02-sums")
    assert '<div data-kind="theorem" id="thm:odd-add-odd">' in text
    assert '<l3-math display id="eq:odd-add-odd" data-number="1.1">' in text and r"\tag" not in text
    assert '<a href="def:even">Definition 1.1</a>' in text
    assert '<a href="concept:odd-number">odd numbers</a>' in text
    assert '<a href="/Z0/01-parity/works#ref-euclid">' in text
    assert '<p id="ref-euclid">' in z0.text("sections/en/Z0/01-parity/works")
    assert "<h1" not in text and "class=\"tex" not in text and "<!--" not in text


def test_what_an_item_uses(z0):
    items = z0.items()
    assert items["thm:odd-add-odd"]["uses"] == ["concept:odd-number", "concept:even-number", "def:even"]
    assert items["cor:odd-count"]["uses"] == ["eq:odd-add-odd", "lem:even-add"]
    assert items["exr:even-sum"]["answers"] == ["hint", "solution"] and items["exr:even-sum"]["compute"] is True
    assert items["exr:cubes"]["level"] == 4


def test_the_answers_are_files_of_their_own(z0):
    """The page of learn3 shows a solution only after the reader asks for it, so no section has its text."""
    answer = z0.text("answers/en/exr/even-times.solution")
    assert "jn" in answer
    assert not any(answer.strip() in t.decode() for n, t in z0.files.items() if n.startswith("sections/"))


def test_an_algorithm_has_its_head_and_its_lines(z0):
    text = z0.text("sections/en/Z0/01-parity/01-even-and-odd")
    at = text.index('<div data-kind="algorithm" id="alg:parity">')
    assert '<span class="head">Algorithm 1.4' in text[at:at + 120]
    assert '<div class="line" data-depth="1" data-number="3">' in text
    assert '<span class="note">' in text and "▷" not in text


def test_the_lean_statements(z0):
    rows = {d["label"]: d for d in z0.json("lean")}
    assert rows["thm:odd-sum"]["name"] == "Math3.Z0.sum_odd" and rows["thm:odd-sum"]["state"] == "complete"
    assert all("Math3." not in t.decode() for n, t in z0.files.items() if n.startswith("sections/"))


def test_figures_have_the_name_of_their_content(z0):
    names = [n for n in z0.files if n.startswith("figures/")]
    assert len(names) == 3          # one of them has the Vietnamese labels
    for n in names:
        assert f'src="{n}"' in "".join(t.decode() for f, t in z0.files.items() if f.endswith(".html"))
        assert b"<!--" not in z0.files[n] and b"<metadata" not in z0.files[n]


# ------------------------------------------------------------------ the command
@pandoc
def test_the_same_commit_gives_the_same_bytes(handbook):
    root = handbook()
    pack(root)
    path = os.path.join(root, "build", "math-1.pack")
    one = open(path, "rb").read()
    pack(root)
    assert open(path, "rb").read() == one
    assert os.listdir(os.path.join(root, "build")) == ["math-1.pack"]


@pandoc
def test_a_pack_of_one_volume_has_no_links_out_of_it(handbook):
    root = handbook()
    text = pack(root).text("sections/en/Y2/01-sums/01-two-sets")
    assert '<a href="thm:three">Y1, Theorem 1.2</a>' in text
    p = pack(root, "--volume", "Y2")
    text = p.text("sections/en/Y2/01-sums/01-two-sets")
    assert "Y1, Theorem 1.2" in text and "<a" not in text
    assert "uses" not in p.items()["thm:sum"]
    assert p.json("concepts") == [{"id": "set", "term": {"en": "set"}, "forms": {"en": ["sets"]}, "home": ""}]


@pandoc
@pytest.mark.parametrize("spec", ["thm:one", "{of=thm:one}", "of=thm:one", "(Proof of @thm:one)"])
def test_a_proof_that_names_its_statement_is_no_item(handbook, spec):
    root = handbook({"content/Y2-adding/01-sums/01-two-sets.md": f"""
        ---
        title: Late proofs
        ---

        ::: definition def:late (Late)
        A proof is late when another statement stands before it.
        :::

        ::: theorem thm:one (One)
        One is one.
        :::

        ::: theorem thm:two (Two)
        Two is two.
        :::

        ::: proof {spec}
        See @def:late.
        :::
    """})
    items = pack(root).items()
    assert items["thm:one"]["kind"] == "theorem" and items["thm:one"]["title"] == {"en": "One"}
    assert items["thm:one"]["uses"] == ["def:late"] and "uses" not in items["thm:two"]


@pandoc
def test_the_concepts_of_an_exercise(handbook):
    root = handbook({"content/Y1-counting/01-small-numbers/exercises.md": """
        ---
        title: Exercises
        ---

        ::: exercise exr:to-three {level=1 concepts=set}
        Count to three.
        :::

        ::: exercise exr:million {level=4}
        Count to a million.
        :::
    """})
    items = pack(root).items()
    assert items["exr:to-three"]["concepts"] == ["set"] and items["exr:to-three"]["uses"] == ["concept:set"]
    assert "concepts" not in items["exr:million"]


def test_check_finds_an_unknown_concept_of_an_exercise(handbook, capsys):
    root = handbook({"content/Y1-counting/01-small-numbers/exercises.md": """
        ---
        title: Exercises
        ---

        ::: exercise exr:to-three {level=1 concepts=set,sett}
        Count to three.
        :::
    """})
    main(["check", "--root", root, "--no-web"])
    out = capsys.readouterr().out
    assert "concepts=sett names no concept of the registry" in out and "concepts=set " not in out


@pandoc
def test_an_edition_must_keep_the_old_names_or_say_the_new_ones(handbook, capsys):
    root = handbook()
    pack(root)
    old = os.path.join(root, "build", "math-1.pack")
    path = os.path.join(root, "content/Y1-counting/01-small-numbers/exercises.md")
    text = open(path, encoding="utf-8").read()
    open(path, "w", encoding="utf-8").write(text.replace("exr:million", "exr:to-a-million"))
    args = ["pack", "--root", root, "--jobs", "1", "--after"]
    capsys.readouterr()
    assert main([*args, old, "--edition", "2"]) == 1
    assert "labels: exr:million is in math-1.pack and not in this pack" in capsys.readouterr().out
    assert not os.path.exists(os.path.join(root, "build", "math-2.pack"))

    # an old name may lead to a name that is old too: the pack has the last one
    names = os.path.join(root, "redirects.yaml")
    open(names, "w").write("labels:\n  exr:big: exr:million\n  exr:million: exr:to-a-million\n")
    assert main([*args, old, "--edition", "2"]) == 0
    two = os.path.join(root, "build", "math-2.pack")
    assert Pack(two).json("redirects") == {"labels": {"exr:big": "exr:to-a-million", "exr:million": "exr:to-a-million"}}

    # the next edition must keep the old names of the one before too
    open(names, "w").write("labels:\n  exr:million: exr:to-a-million\n")
    capsys.readouterr()
    assert main([*args, two, "--edition", "3"]) == 1
    assert "labels: exr:big is in math-2.pack" in capsys.readouterr().out


@pandoc
@pytest.mark.parametrize("line, words", [
    ("exr:million: exr:to-three", "exr:million of labels is a name of this pack"),
    ("exr:old: exr:nowhere", "exr:old of labels leads to exr:nowhere, which the pack does not have"),
])
def test_a_bad_redirect_is_a_fault(handbook, capsys, line, words):
    root = handbook({"redirects.yaml": f"labels:\n  {line}\n"})
    assert main(["pack", "--root", root, "--edition", "1", "--jobs", "1"]) == 1
    assert words in capsys.readouterr().out


def test_an_edition_has_digits_and_points(handbook):
    with pytest.raises(SystemExit, match="must have only digits and points"):
        main(["pack", "--root", handbook(), "--edition", "v1"])


# ------------------------------------------------------------------ the parts
@pytest.mark.parametrize("text, want", [
    ("Even *and* odd", "Even and odd"),
    ("The set $\\{a_1, a_2\\}$ of `x_1`", "The set $\\{a_1, a_2\\}$ of x_1"),
    ("Euler's \"big\" sum", "Euler’s “big” sum"),
    ("Pages 1--3...", "Pages 1–3…"),
    ("[Theorem 1](thm:x) and \\*", "Theorem 1 and *"),
    ("snake_case_name", "snake_case_name"),
])
def test_a_title_is_plain_text(text, want):
    assert learnpack.plain(text) == want


def fragment(path: str = "Y1/01-a/01-b") -> learnpack.Fragment:
    here = "content/Y1-counting/01-a/01-b.md"
    labels = {"eq:one": md.Label("Y1", "equation", "1.1", "eq-one", here, 1),
              "sec:part": md.Label("Y1", "section", "", "sec-part", here, 1),
              "thm:far": md.Label("Y9", "theorem", "1.1", "thm-far", "content/Y9-far/01-a/01-b.md", 1),
              "def:res": md.Label("Y1", "definition", "1.2", "def-res", "content/Y1-counting/01-a/7-resolutions.md", 1),
              "exr:in": md.Label("Y1", "exercise", "1.1", "exr-in", "content/Y1-counting/01-a/solutions.md", 1)}
    links = learnpack.Links(labels, {x.anchor: k for k, x in labels.items()}, {"sec:b": path}, {"Y1"}, {"set"})
    works = {"hopf1942": ("Hopf 1942", "ref-1-hopf1942"), "moser1962": ("Moser 1962", "")}
    return learnpack.Fragment(links, path, lambda name: None, "Y1/01-a/works", cite=lambda k: works.get(k, ("", "")))


@pytest.mark.parametrize("text, want", [
    # the number of an equation leaves the formula, and the anchor before it becomes its id
    ('<p>So<span id="eq-one"></span></p>\n<div class="tex-d">x &lt; 1 \\tag{1.1}</div>',
     '<p>So</p>\n<l3-math display id="eq:one" data-number="1.1">x &lt; 1</l3-math>\n'),
    ('<p><span id="eq-one"></span></p><div class="tex-d">x\\tag{$\\ast$}</div>',
     '<l3-math display id="eq:one" data-number="*">x</l3-math>\n'),
    ('<div class="cont"><p>and so on</p></div>', '<p class="cont">and so on</p>\n'),
    ('<div class="cont">and so on</div>', '<p class="cont">and so on</p>\n'),
    # headings start at the second level, and no level is left out
    ('<h2>A</h2><h4>B</h4><h3>C</h3>', '<h2>A</h2><h3>B</h3><h2>C</h2>\n'),
    ('<a href="concept:set">a <a href="thm:far">set</a></a>', '<a href="concept:set">a set</a>\n'),
    ('<a href="thm:far">Y9, Theorem 1.1</a>', 'Y9, Theorem 1.1\n'),
    ('<a href="exr:in">it</a>', 'it\n'),
    # only solutions.md of a chapter is no section
    ('<a href="def:res">it</a>', '<a href="def:res">it</a>\n'),
    # a label in a solution has no number
    ('<div class="tex-d">x\\tag{?}</div>', '<l3-math display>x</l3-math>\n'),
    # a citation that pandoc read, and a mark of the index that the converter did not
    ('<p>by <span class="citation" data-cites="hopf1942">@hopf1942</span></p>',
     '<p>by <a href="/Y1/01-a/works#ref-1-hopf1942">Hopf 1942</a></p>\n'),
    ('<p><span class="citation" data-cites="moser1962">[@moser1962]</span></p>', '<p>[Moser 1962]</p>\n'),
    ('<p><span class="idx">over F[x]</span></p>', '<p>over F[x]</p>\n'),
    ('<a href="sec:part">there</a>', '<a href="/Y1/01-a/01-b#sec-part">there</a>\n'),
    ('<a href="#ref-x">X 1900</a>', '<a href="/Y1/01-a/works#ref-x">X 1900</a>\n'),
    ('<pre class="sourceCode python"><code><span class="kw">if</span> a &lt; b:</code></pre>',
     '<pre data-lang="python"><code>if a &lt; b:\n</code></pre>\n'),
    ('<table><colgroup><col></colgroup><tbody><tr><td class="al-r">1</td></tr></tbody></table>',
     '<table><tbody><tr><td class="right">1</td></tr></tbody></table>\n'),
    ('<div class="stmt example" id="example-1-2"><p>x</p></div>', '<div data-kind="example"><p>x</p></div>\n'),
])
def test_the_html_of_the_format(text, want):
    fr = fragment()
    assert fr.convert(text, False) == want
    assert fr.faults == []


@pytest.mark.parametrize("text, words", [
    ("<marquee>x</marquee>", "<marquee> is not a tag of the format"),
    ('<div class="wild">x</div>', "the class wild of a <div> is not known"),
    ('<a href="#nowhere">x</a>', "the link #nowhere leads to nothing"),
    ('<span class="citation">@nobody1900</span>', "the work nobody1900 is not in refs/"),
    ('<p id="a">x</p><h2 id="b">x</h2><h2 id="b">x</h2>', "the id b is there two times"),
    ('<div class="tex-d">x\\tag{one hundred and one}</div>', "a formula needs one number of letters and digits"),
    ('<figure><img data-fig="y1-x"></figure>', "the figure y1-x has no picture"),
])
def test_what_the_format_does_not_have_is_a_fault(text, words):
    fr = fragment()
    fr.convert(text, False)
    assert any(words in f for f in fr.faults), fr.faults


def test_the_picture_has_no_comment_and_no_data_of_its_program():
    svg = '<?xml version="1.0"?>\n' \
          '<!DOCTYPE svg PUBLIC "a" "b">\n<svg><metadata id="m3-figure">\n<x/></metadata><!-- mhb --><g/></svg>'
    assert learnpack.svg_clean(svg) == '<?xml version="1.0"?>\n<svg><g/></svg>'
