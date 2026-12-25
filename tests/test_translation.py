"""Tests of a translated book: the Vietnamese files of Z0 in testdata/handbook/i18n/vi, the fallback to English for a
file with no translation, the checks of `mhb check --lang vi` (I001, I002, I004, I005), the copyright notes and the
Vietnamese order of the index.

    uv run pytest tests/test_translation.py
"""

from __future__ import annotations

import os
import shutil
import unicodedata
import zipfile

import pytest

from mhb import index, languages, latex
from mhb.__main__ import main
from mhb.book import Book, out_name
from mhb.check import check
from mhb.content import source_hash

ROOT = os.path.join(os.path.dirname(__file__), "..", "testdata", "handbook")
VI = "i18n/vi/Z0-even-and-odd"
HOME = f"{VI}/01-parity/01-even-and-odd.md"


@pytest.fixture
def copy(tmp_path):
    """A copy of the test handbook that a test may change."""
    root = str(tmp_path / "handbook")
    shutil.copytree(ROOT, root)
    return root


def edit(root: str, rel: str, old: str, new: str) -> None:
    p = os.path.join(root, rel)
    text = open(p, encoding="utf-8").read()
    assert old in text, old
    with open(p, "w", encoding="utf-8") as f:
        f.write(text.replace(old, new, 1))


def faults(root: str) -> list[tuple[str, str]]:
    d = check(Book(root, "vi"))
    return [(x.code, x.path) for x in d if x.level == "fault"]


def warnings(root: str) -> list[tuple[str, str]]:
    d = check(Book(root, "vi"))
    return [(x.code, x.path) for x in d if x.level == "warning"]


def test_the_translation_of_z0_checks_clean():
    d = check(Book(ROOT, "vi"))
    assert [x for x in d if x.level in ("fault", "warning")] == []


def test_a_translated_book_falls_back_to_english():
    book = Book(ROOT, "vi")
    v = book.volume("Z0")
    assert v.lang == "vi" and v.title == "Chẵn và lẻ"
    assert v.chapters[0].title == "Tính chẵn lẻ"
    assert v.chapters[1].title == "Sums of odd numbers"                      # no chapter.yaml in Vietnamese
    home = v.chapters[0].sections[0]
    assert home.rel == HOME and home.source == "content/Z0-even-and-odd/01-parity/01-even-and-odd.md"
    assert not home.fallback
    sums = v.chapters[0].sections[1]
    assert sums.fallback and sums.rel.startswith("content/")
    assert v.translation["draft"] == 6 and v.translation["missing"] == 13 and v.translation["total"] == 19
    assert out_name(v, "1.0.0") == "Z0-even-and-odd-1.0.0-vi"
    assert out_name(Book(ROOT).volume("Z0"), "1.0.0") == "Z0-even-and-odd-1.0.0"
    md = book.markdown(v)[0]
    assert md.count("Chưa dịch") == 10      # 12 English Markdown files, but the solutions go to the appendix
    assert "số chẵn" in md and "an số chẵn" not in md
    assert "an even number" in md                                 # a concept in an English file keeps its English term


def test_the_copyright_page_of_a_draft_translation():
    book = Book(ROOT, "vi")
    lines = latex.copyright_text(book, book.volume("Z0"), "1.0.0", "2026-12-15")
    assert "Bản dịch này là bản nháp. Người duyệt chưa đọc lại bản dịch." in lines
    assert any("13 trong 19 tệp" in ln for ln in lines)
    english = Book(ROOT)
    assert not any("dịch" in ln or "translat" in ln for ln in latex.copyright_text(
        english, english.volume("Z0"), "1.0.0", "2026-12-15"))


def test_i001_a_changed_structure(copy):
    edit(copy, HOME, "::: pitfall pit:zero-even", "::: pitfall pit:zero")
    assert ("I001", HOME) in faults(copy)


def test_i001_says_when_english_changed(copy):
    en = "content/Z0-even-and-odd/01-parity/01-even-and-odd.md"
    edit(copy, en, "::: pitfall pit:zero-even", "::: pitfall pit:zero")
    d = [x for x in check(Book(copy, "vi")) if x.code == "I001" and x.path == HOME]
    assert d and "the English file changed since the translation (source_hash 2fbb6f33, now " in d[0].hint
    assert f"git log -p {en}" in d[0].hint


def test_i001_is_a_warning_when_english_changed(copy, capsys):
    en = "content/Z0-even-and-odd/01-parity/01-even-and-odd.md"
    edit(copy, en, "::: pitfall pit:zero-even", "::: pitfall pit:zero")
    # an English fix does not break the check of the language: the file is behind, and a release leaves it out
    assert ("I001", HOME) in warnings(copy) and ("I001", HOME) not in faults(copy)
    assert main(["check", "--root", copy, "--lang", "vi", "--no-web"]) == 0
    err = capsys.readouterr().err
    assert "0 faults" in err and "; 1 file behind English (Z0 1)" in err
    # a wrong source stays a fault
    edit(copy, HOME, "source: content/Z0-even-and-odd/01-parity/01-even-and-odd.md",
         "source: content/Z0-even-and-odd/01-parity/02-sums.md")
    assert ("I001", HOME) in faults(copy)


def test_i001_a_kept_key_of_a_chapter_yaml_behind_english(copy):
    en, rel = "content/Z0-even-and-odd/01-parity/chapter.yaml", f"{VI}/01-parity/chapter.yaml"
    edit(copy, en, "budget: 10", "budget: 12")
    assert ("I001", rel) in warnings(copy) and ("I001", rel) not in faults(copy)


def test_i001_a_dropped_block(copy):
    edit(copy, HOME, "::: note {for=parents}\nHãy đưa cho con một nắm cúc áo và bảo con xếp thành cặp. Hãy nói về "
         "chiếc cúc còn thừa, hoặc về lý do không có chiếc nào thừa.\n:::\n", "")
    assert ("I001", HOME) in faults(copy)


def test_i001_a_changed_attribute(copy):
    edit(copy, HOME, "::: note {for=parents}", "::: note {for=teachers}")
    assert ("I001", HOME) in faults(copy)


def test_i001_a_lost_reference(copy):
    edit(copy, HOME, "theo @thm:even-or-odd[(b)]", "theo định lý trên")
    assert ("I001", HOME) in faults(copy)


def test_i001_the_front_matter(copy):
    edit(copy, HOME, "source: content/Z0-even-and-odd/01-parity/01-even-and-odd.md",
         "source: content/Z0-even-and-odd/01-parity/02-sums.md")
    assert ("I001", HOME) in faults(copy)


def test_a_translated_volume_may_have_a_description(copy):
    rel = f"{VI}/volume.yaml"
    edit(copy, rel, 'reviewed_by: ""\n', 'reviewed_by: ""\ndescription: >\n  Cuốn sách nói về số chẵn\n  và số lẻ.\n')
    assert ("I001", rel) not in faults(copy)
    assert Book(copy, "vi").volume("Z0").description == "Cuốn sách nói về số chẵn và số lẻ."
    assert Book(copy).volume("Z0").description == ""


def test_i001_a_description_in_a_chapter_yaml(copy):
    rel = f"{VI}/01-parity/chapter.yaml"
    with open(os.path.join(copy, rel), "a", encoding="utf-8") as f:
        f.write("description: Chương này.\n")
    assert ("I001", rel) in faults(copy)


def test_an_english_description_is_not_on_a_translated_page(copy):
    edit(copy, "content/Z0-even-and-odd/volume.yaml", "budget: 24\n", "budget: 24\ndescription: About parity.\n")
    assert Book(copy).volume("Z0").description == "About parity."
    assert Book(copy, "vi").volume("Z0").description == ""


def test_i001_a_file_with_no_english_file(copy):
    rel = f"{VI}/01-parity/03-more.md"
    with open(os.path.join(copy, rel), "w", encoding="utf-8") as f:
        f.write("---\ntitle: Thêm\n---\n\nThêm.\n")
    assert ("I001", rel) in faults(copy)


def test_i001_changed_display_math(copy):
    rel = f"{VI}/01-parity/02-sums.md"
    en = open(os.path.join(copy, "content/Z0-even-and-odd/01-parity/02-sums.md"), encoding="utf-8").read()
    body = en.split("---\n", 2)[2]
    assert "$$" in body
    head = (f"---\ntitle: Tổng\nsource: content/Z0-even-and-odd/01-parity/02-sums.md\n"
            f"source_hash: {source_hash(en)}\ntranslator: t\nreviewed_by: \"\"\n---\n")
    with open(os.path.join(copy, rel), "w", encoding="utf-8") as f:
        f.write(head + body)
    assert ("I001", rel) not in faults(copy)
    i = body.index("$$")
    j = body.index("$$", i + 2)
    with open(os.path.join(copy, rel), "w", encoding="utf-8") as f:
        f.write(head + body[:j] + " + 0" + body[j:])
    assert ("I001", rel) in faults(copy)


def test_i005_a_text_not_in_nfc(copy):
    edit(copy, HOME, "Chia $n$", unicodedata.normalize("NFD", "Chia đều $n$"))
    assert ("I005", HOME) in faults(copy)


def test_i004_a_banned_word(copy):
    with open(os.path.join(copy, "i18n/vi/banned.yaml"), "w", encoding="utf-8") as f:
        f.write("- đồng xu\n")
    assert ("I004", HOME) in faults(copy)


def test_i002_a_bold_term_that_is_not_the_term_of_the_registry(copy):
    edit(copy, HOME, "**số lẻ**", "**số không chẵn**")
    assert ("I002", HOME) in warnings(copy)


def test_s007_curly_quotes_in_the_attributes_of_a_translation(copy):
    edit(copy, HOME, "**số lẻ**", "**số lẻ** [lẻ]{.idx sub=“của một số”}")
    assert [(x.code, x.path, x.line) for x in check(Book(copy, "vi")) if x.code == "S007"] == [("S007", HOME, 9)]


def test_i002_a_home_with_no_bold_term(copy):
    edit(copy, HOME, "**số lẻ**", "số lẻ")
    d = check(Book(copy, "vi"))
    assert [x.msg for x in d if x.code == "I002" and x.path == HOME] == [
        "the home of the concept odd-number has no bold term **số lẻ**"]


def test_i002_a_long_term_or_a_form_of_the_registry_at_its_home(copy):
    """A bold term of more than 6 words is not a term of the index, and a form of the language is a name of the
    concept: neither gives I002."""
    long = "số tự nhiên không chia hết cho hai"
    edit(copy, "concepts/Z.yaml", "vi: số lẻ}", f"vi: {long}}}")
    edit(copy, HOME, "**số lẻ**", f"**{long}**")
    assert ("I002", HOME) not in warnings(copy)
    edit(copy, "concepts/Z.yaml", "forms: {en: [odd numbers]}", f"forms: {{en: [odd numbers], vi: [{long}, số lẻ]}}")
    edit(copy, "concepts/Z.yaml", f"vi: {long}}}", "vi: số không chẵn}")
    assert ("I002", HOME) not in warnings(copy)


def test_whole_chapters_and_behind(copy):
    """A chapter is whole when all its files have a translation; a draft of an older English text counts."""
    from conftest import translate
    vi = languages.language("vi", copy)
    rel = "content/Z0-even-and-odd/00-front/preface.md"
    assert languages.state(copy, vi, rel).state == "draft"
    with open(os.path.join(copy, rel), "a", encoding="utf-8") as f:
        f.write("\nOne more line.\n")
    s = languages.state(copy, vi, rel)
    assert s.state == "draft" and s.behind
    states = [languages.state(copy, vi, r) for r in languages.sources(Book(copy).volume("Z0"))]
    assert languages.counts(states)["behind"] == 1
    assert languages.chapters_done(copy, vi, Book(copy).volume("Z0")) == (0, 2)
    assert [ch.whole for ch in Book(copy, "vi").volume("Z0").chapters] == [False, False]
    made = translate(copy, "/01-parity/")
    assert sorted(os.path.basename(p) for p in made) == ["02-sums.md", "exercises.md", "notes.md", "solutions.md"]
    with open(os.path.join(copy, "content/Z0-even-and-odd/01-parity/02-sums.md"), "a", encoding="utf-8") as f:
        f.write("\nOne more line.\n")
    assert languages.chapters_done(copy, vi, Book(copy).volume("Z0")) == (1, 2)
    assert [ch.whole for ch in Book(copy, "vi").volume("Z0").chapters] == [True, False]
    os.remove(os.path.join(copy, VI, "01-parity", "solutions.md"))       # the solutions are part of the chapter
    assert languages.chapters_done(copy, vi, Book(copy).volume("Z0")) == (0, 2)


def test_the_vietnamese_order_of_the_index():
    words = ["tính", "đồng", "ơ", "o", "ô", "a", "ă", "â", "dê", "tỉnh", "tinh", "tĩnh", "tình", "tịnh"]
    got = sorted(words, key=lambda w: index.sort_key(w, "vi"))
    assert got == ["a", "ă", "â", "dê", "đồng", "o", "ô", "ơ", "tinh", "tình", "tỉnh", "tĩnh", "tính", "tịnh"]
    assert [index.letter(w, "vi") for w in ("ăn", "đi", "ước", "ơn")] == ["Ă", "Đ", "Ư", "Ơ"]


def test_the_check_command(capsys):
    assert main(["check", "--root", ROOT, "--lang", "vi"]) == 0
    assert "0 faults" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        main(["check", "--root", ROOT, "--lang", "ko"])


@pytest.mark.skipif(shutil.which("pandoc") is None or shutil.which("tectonic") is None,
                    reason="needs pandoc and tectonic")
def test_the_vietnamese_build(tmp_path):
    out = str(tmp_path / "out")
    assert main(["build", "--root", ROOT, "--volume", "Z0", "--lang", "vi", "--out", out]) == 0
    names = sorted(os.listdir(out))
    pdf = [n for n in names if n.endswith("-vi.pdf")]
    book = [n for n in names if n.endswith("-vi.epub")]
    assert pdf and book and pdf[0].startswith("Z0-even-and-odd-")
    with zipfile.ZipFile(os.path.join(out, book[0])) as z:
        opf = z.read("EPUB/content.opf").decode()
        assert "<dc:language>vi</dc:language>" in opf


@pytest.mark.parametrize("word", ["Định lý", "định lý"])
def test_r011_a_vietnamese_kind_word_before_a_reference(copy, word):
    """The Vietnamese reference prints "Định lý 1.2" itself, so "Định lý @thm:..." prints the word twice."""
    edit(copy, HOME, "theo @thm:even-or-odd[(b)]", f"theo {word} @thm:even-or-odd[(b)]")
    d = [x for x in check(Book(copy, "vi")) if x.code == "R011"]
    assert [(x.level, x.path) for x in d] == [("warning", HOME)]
    assert d[0].msg.startswith(f"the word {word} before @thm:even-or-odd prints twice: \"{word} Định lý")


@pytest.mark.parametrize("word, code", [("Bổ đề", "R012"), ("hệ quả", "R012"), ("mục", "R012"), ("định lý", "R011"),
                                        ("mô hình", ""), ("danh mục", ""), ("số", "")])
def test_r012_a_vietnamese_noun_before_a_reference(copy, word, code):
    """"bổ đề @thm:..." prints "bổ đề Định lý 1.2"; "mô hình" (a model) and "danh mục" (a list) are other words."""
    edit(copy, HOME, "theo @thm:even-or-odd[(b)]", f"theo {word} @thm:even-or-odd[(b)]")
    d = [x for x in check(Book(copy, "vi")) if x.code in ("R011", "R012")]
    assert [(x.code, x.level, x.path) for x in d] == ([(code, "warning", HOME)] if code else [])


def test_r013_a_capital_kind_in_a_translation_and_in_a_caption(copy):
    """R013 in a Vietnamese page and in the captions of the figures, in English and in Vietnamese."""
    en = "content/Z0-even-and-odd/01-parity/index.md"
    edit(copy, f"{VI}/01-parity/index.md", "Ta có ba cặp", "Theo @Thm:x, ta có ba cặp")
    edit(copy, HOME, "\n\n", "\n\nXem @Def:y.\n\n")
    edit(copy, en, "Three pairs form", "By @Thm:x, three pairs form")
    vi = [(d.path, d.msg.split()[0], d.level) for d in check(Book(copy, "vi")) if d.code == "R013"]
    assert sorted(vi) == [(HOME, "@Def:y", "fault"), (f"{VI}/01-parity/index.md", "@Thm:x", "fault")]
    got = [(d.path, d.msg.split()[0]) for d in check(Book(copy)) if d.code == "R013"]
    assert got == [(en, "@Thm:x")]
