"""Tests of the covers: the picture of each shelf, the colours, the type on the web and the catalogue of the plan."""

from __future__ import annotations

import pytest

from mhb import catalogue
from mhb import cover as covers


@pytest.mark.parametrize("shelf", list(covers.CLOTH))
def test_each_shelf_has_a_picture(shelf):
    svg = covers.art_svg(shelf + "3", "A title", "volumes/x/volume.yaml")
    assert svg.startswith("<svg") and svg.rstrip().endswith("</svg>")
    assert f'fill="#{covers.CLOTH[shelf]}"' in svg
    assert "<circle" in svg or "<path" in svg or "<line" in svg or "<polyline" in svg or "<polygon" in svg


def test_the_picture_is_the_same_each_time():
    assert covers.art_svg("N1", "Calculus") == covers.art_svg("N1", "Calculus")
    assert covers.art_svg("N1", "Calculus") != covers.art_svg("N2", "Calculus")


@pytest.mark.parametrize("shelf", list(covers.CLOTH))
def test_the_type_is_easy_to_read_on_each_cloth(shelf):
    pal = covers.palette(shelf + "1")
    assert covers.contrast(pal["ink"], pal["bg"]) >= 4.5
    assert covers.contrast(pal["gold"], pal["bg"]) >= 3


def test_the_shelf_css_has_each_shelf():
    css = covers.shelf_css()
    for shelf, cloth in covers.CLOTH.items():
        assert f".shelf-{shelf} {{ --cloth: #{cloth};" in css


def test_the_cover_on_the_web_escapes_the_type():
    out = covers.cover_html("A1", "Rings & <fields>", "Undergraduate", "/read/a1/cover.svg", author="A. Author")
    assert 'class="cover shelf-A" aria-hidden="true"' in out
    assert "Rings &amp; &lt;fields&gt;" in out and 'alt=""' in out and "A. Author" in out


class _Vol:
    def __init__(self, level):
        self.level = level


def test_the_name_of_a_level():
    def s(key):
        if key == "level.undergraduate":
            return "Đại học"
        raise KeyError(key)
    assert covers.level_name(s, _Vol("undergraduate")) == "Đại học"
    assert covers.level_name(s, _Vol("unknown")) == "unknown"
    assert covers.level_name(s, _Vol("")) == ""


def test_the_catalogue_of_the_plan(tmp_path):
    (tmp_path / "roadmap.yaml").write_text(
        "shelves:\n  A: Algebra\nvolumes:\n  - code: A1\n    title: Linear Algebra\n    level: undergraduate\n",
        encoding="utf-8")
    plan = tmp_path / "docs" / "plan" / "roadmap"
    plan.mkdir(parents=True)
    (plan / "A-algebra.md").write_text(
        "# Algebra\n\n### A1 Linear Algebra\n\n**Why read it.** It is the base of the rest. You compute with it.\n\n"
        "### A2 Advanced Linear Algebra\n\nNo text here.\n", encoding="utf-8")
    assert catalogue.roadmap(str(tmp_path))["A1"]["title"] == "Linear Algebra"
    assert catalogue.shelves(str(tmp_path)) == {"A": "Algebra"}
    assert catalogue.blurbs(str(tmp_path)) == {"A1": "It is the base of the rest. You compute with it."}
    assert catalogue.first_sentence("It is the base of the rest. You compute with it.") == "It is the base of the rest."


def test_an_empty_catalogue(tmp_path):
    assert catalogue.roadmap(str(tmp_path)) == {} and catalogue.shelves(str(tmp_path)) == {}
    assert catalogue.blurbs(str(tmp_path)) == {}
