"""Tests of the languages, the strings of each language and the states of the translated files.

The fake language xx has every message of English with its vowels doubled and accents on its letters (strings.pseudo).
A build in xx shows any fixed word that comes from the code or the templates instead of strings.yaml.

    uv run pytest
"""

from __future__ import annotations

import os
import re
import shutil
import zipfile

import pytest
import yaml

from mhb import epub, languages, latex, strings
from mhb.__main__ import main
from mhb.book import Book
from mhb.check import check
from mhb.content import source_hash

SETS = "content/Y1-counting/01-small-numbers/01-sets.md"
PAIRS = "content/Y1-counting/01-small-numbers/02-pairs.md"
INDEX = "content/Y1-counting/01-small-numbers/index.md"
OWN = open(languages.path(), encoding="utf-8").read()
XX = OWN + "\n- tag: xx\n  folder: xx\n  name: Xx\n  state: planned\n  plural: other\n"
ENGLISH = strings.load_file(os.path.join(strings.HERE, "i18n", "en", "strings.yaml"))


def test_the_languages():
    got = languages.load()
    assert [(x.tag, x.folder, x.state, x.plural) for x in got] == [
        ("en", "en", "source", "one-other"), ("vi", "vi", "planned", "other"),
        ("zh-CN", "zh-cn", "planned", "other"), ("ja", "ja", "planned", "other")]
    assert got[2].full == "zh-Hans-CN" and got[1].name == "Tiếng Việt"
    assert languages.language("ZH-cn").tag == "zh-CN" and languages.language("ko") is None


def test_a_bad_list_of_languages(handbook):
    bad = "- tag: vi\n  state: planned\n- tag: en\n  state: source\n  colour: red\n- tag: ja\n  state: later\n"
    got = [(d.code, d.line, d.msg) for d in check(Book(handbook({"i18n/languages.yaml": bad})))]
    assert got == [
        ("S003", 1, "language vi: the source language comes first, and only it has the state source"),
        ("S003", 3, "language en: `colour` is not a field of a language"),
        ("S003", 3, "language en: the source language comes first, and only it has the state source"),
        ("S003", 6, "language ja: the state must be one of source, active, released, planned, not later")]


def test_the_languages_as_a_map(handbook):
    # the form of the handbook: a map with `languages:`, its own names for some fields, and one reviewer as a string
    langs = ("languages:\n"
             "  - tag: en\n    full_tag: en-US\n    folder: content\n    url: /\n    name: English\n"
             "    script: Latn\n    order: 1\n    state: source\n"
             "  - tag: vi\n    full_tag: vi-VN\n    folder: i18n/vi\n    url: /vi/\n    name: Tiếng Việt\n"
             "    script: Latn\n    order: 2\n    state: planned\n    terminology: i18n/vi/terms.yaml\n"
             "    reviewer: someone\n")
    root = handbook({"i18n/languages.yaml": langs})
    assert [d for d in check(Book(root)) if d.code in ("S003", "I003")] == []
    got = {x.tag: x for x in languages.load(root)}
    assert list(got) == ["en", "vi"] and got["vi"].folder == "vi" and got["vi"].reviewers == ["someone"]
    assert got["en"].full == "en-US"


def test_the_pseudo_language_keeps_the_forms():
    assert strings.pseudo("Chapter {number}") == "Chààptéér {number}"
    stars = strings.pseudo(ENGLISH["exercise.stars"])
    assert stars == "{level, plural, one {★} =2 {★★} =3 {★★★} other {★★★★}}"
    for key, msg in ENGLISH.items():
        assert strings.names(strings.pseudo(msg)) == strings.names(msg), key


def test_plural_rules_come_from_the_language(handbook):
    root = handbook({"i18n/vi/strings.yaml": "exercise.stars: \"{level, plural, one {một} other {nhiều}}\"\n"})
    assert strings.Strings("vi", root)("exercise.stars", level=1) == "nhiều"     # Vietnamese has no "one"
    assert strings.Strings("en", root)("exercise.stars", level=1) == "★"


def test_the_strings_of_a_language(handbook):
    xx = ("kind.theorem: Théorème\n"
          "kind.lemma: \"{oops\"\n"
          "chapter.title: Chapitre {n}\n"
          "kind.widget: Machin\n")
    root = handbook({"i18n/languages.yaml": XX, "i18n/xx/strings.yaml": xx})
    got = [(d.code, d.path, d.line, d.msg) for d in check(Book(root))]
    assert got == [
        ("I003", "i18n/xx/strings.yaml", 2, "kind.lemma: no closing brace in '{oops'"),
        ("I003", "i18n/xx/strings.yaml", 3, "chapter.title must use the values of the English message: number"),
        ("I003", "i18n/xx/strings.yaml", 4, "kind.widget is not a message of English")]
    assert languages.strings_done(root, languages.language("xx", root)) == (3, len(ENGLISH))
    # an active language must translate every message
    root = handbook({"i18n/languages.yaml": OWN + "\n- tag: xx\n  folder: xx\n  name: Xx\n  state: active\n",
                     "i18n/xx/strings.yaml": "kind.theorem: Théorème\n"})
    got = [(d.code, d.msg) for d in check(Book(root))]
    assert got == [("I003", f"the language xx is active but does not translate {len(ENGLISH) - 1} messages: "
                            "kind.definition, kind.proposition, kind.lemma, kind.corollary, kind.example, ...")]


def translation(root: str, rel: str, hash_: str, reviewer: str) -> None:
    p = os.path.join(root, languages.translated(languages.language("xx", root), rel))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(f"---\ntitle: Xx\nsource: {rel}\nsource_hash: {hash_}\ntranslator: a test\n"
                f"reviewed_by: {reviewer}\n---\n\nXx.\n")


def hash_of(root: str, rel: str) -> str:
    return source_hash(open(os.path.join(root, rel), "rb").read())


def test_the_states_of_the_files_in_a_fake_language(handbook, capsys):
    root = handbook({"i18n/languages.yaml": XX})
    assert source_hash("") == "e3b0c442"            # the first 8 hexadecimal digits of the sha256
    translation(root, SETS, hash_of(root, SETS), "A Reviewer")
    translation(root, PAIRS, "00000000", "A Reviewer")
    translation(root, INDEX, hash_of(root, INDEX), "")
    xx = languages.language("xx", root)
    book = Book(root)
    got = {f.source: f.state for f in languages.status(book, xx)["Y1"]}
    assert (got[SETS], got[PAIRS], got[INDEX]) == ("current", "stale", "draft")
    assert set(got.values()) == {"current", "stale", "draft", "missing"}
    assert languages.summary(languages.status(book, xx)["Y1"]) == "1 of 9 current (11%), 1 stale, 1 draft, 6 missing"
    # a change of the English file makes its translation stale
    with open(os.path.join(root, SETS), "a", encoding="utf-8") as f:
        f.write("\nA set can be empty.\n")
    assert languages.state(root, xx, SETS).state == "stale"
    assert main(["i18n", "status", "--root", root, "--lang", "xx", "--volume", "Y1", "--files"]) == 0
    out = capsys.readouterr().out.split("\n")
    assert out[0] == f"xx Xx (planned): 0 of {len(ENGLISH)} strings"
    assert out[1] == "  Y1: 0 of 9 current (0%), 2 stale, 1 draft, 6 missing"
    assert f"    stale    i18n/xx/Y1-counting/01-small-numbers/01-sets.md: from {hash_of(root, INDEX)}" not in out
    assert any(ln.startswith("    stale    i18n/xx/Y1-counting/01-small-numbers/01-sets.md: from ") for ln in out)
    assert f"    draft    i18n/xx/Y1-counting/01-small-numbers/index.md: source_hash {hash_of(root, INDEX)}" in out
    with pytest.raises(SystemExit, match="no language ko"):
        main(["i18n", "status", "--root", root, "--lang", "ko"])


@pytest.mark.skipif(shutil.which("pandoc") is None, reason="needs pandoc")
def test_no_fixed_word_outside_the_strings(handbook):
    """Build the test handbook in the fake language: no English word of strings.yaml may be left in the LaTeX or the
    EPUB, other than the words of the source text itself."""
    root = handbook({"i18n/languages.yaml": XX})
    os.makedirs(os.path.join(root, "i18n", "xx"))
    with open(os.path.join(root, "i18n", "xx", "strings.yaml"), "w", encoding="utf-8") as f:
        yaml.safe_dump({k: strings.pseudo(v) for k, v in ENGLISH.items()}, f, allow_unicode=True)
    book = Book(root, "xx")
    source = " ".join(f.text for v in book.volumes for f in v.files) + " " + book.series.title
    fixed = {w for msg in ENGLISH.values() for w in re.findall(r"[A-Za-z]{3,}", re.sub(r"\{[^{}]*\}", "", msg))}
    fixed -= set(re.findall(r"[A-Za-z]{3,}", source))
    fixed |= {"Contents", "Cover", "Chapter", "Index", "Symbols", "Table"}
    for v in book.volumes:
        md, _, _ = book.markdown(v)
        d = os.path.join(root, "build", v.code)
        latex.build(book, v, md, d, "0.1.0", "2026-12-14", pdf=False)
        epub.build(book, v, md, d, "0.1.0", "2026-12-14")
        texts = [open(os.path.join(d, f), encoding="utf-8").read() for f in ("body.tex", "main.tex")]
        with zipfile.ZipFile(os.path.join(d, "main.epub")) as z:
            texts += [z.read(n).decode("utf-8") for n in z.namelist() if n.endswith((".xhtml", ".opf", ".ncx"))]
        text = re.sub(r"<math.*?</math>|<[^>]+>|\\[A-Za-z]+|\{[^{}\s]*\}", " ", " ".join(texts), flags=re.S)
        words = set(re.findall(r"\b[A-Za-z]+\b", text))
        assert words & fixed == set(), v.code
        assert "Vöölûûméé" in texts[1] and "Îñdééx" in texts[0]
