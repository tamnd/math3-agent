"""Tests of the covers: the picture of each shelf, the colours, the type on the web and the catalogue of the plan."""

from __future__ import annotations

import pytest

from mhb import catalogue
from mhb import cover as covers


@pytest.mark.parametrize("shelf", list(covers.CLOTH))
def test_each_shelf_has_a_picture(shelf):
    svg = covers.art_svg(shelf + "3", "A title", "volumes/x/volume.yaml")
    assert svg.startswith("<svg") and svg.rstrip().endswith("</svg>")
    assert f'fill="#{covers.cloth(shelf + "3")}"' in svg
    assert "<circle" in svg or "<path" in svg or "<line" in svg or "<polyline" in svg or "<polygon" in svg


def test_the_picture_is_the_same_each_time():
    assert covers.art_svg("N1", "Calculus") == covers.art_svg("N1", "Calculus")
    assert covers.art_svg("N1", "Calculus") != covers.art_svg("N2", "Calculus")


@pytest.mark.parametrize("shelf", list(covers.CLOTH))
def test_the_type_is_easy_to_read_on_each_cloth(shelf):
    for n in range(1, 60):
        pal = covers.palette(f"{shelf}{n}")
        assert covers.contrast(pal["ink"], pal["bg"]) >= 4.5
        assert covers.contrast(pal["gold"], pal["bg"]) >= 3


def test_each_volume_of_a_shelf_has_its_own_tint():
    tints = {covers.cloth(f"S{n}") for n in range(1, 25)}
    assert len(tints) == 24


def test_each_school_volume_has_its_own_picture():
    codes = ("S1", "S2", "S5", "S6", "S9", "S11", "S15", "S23")
    assert len({str(covers.motif(code)) for code in codes}) == len(codes)
    # a volume with no picture of its own has the square of dots
    assert covers.motif("S3") == covers.school_dots(3) and covers.motif("S1") == covers.school_dots(1)


def test_p1_has_a_galton_board():
    shapes = covers.motif("P1")
    pegs = [s for s in shapes if s[0] == "circle" and s[3] == 5.5]
    assert len(pegs) == sum(range(1, 11))
    assert covers.motif("P2") == covers.probability_walks(2)


def test_the_shelf_css_has_each_shelf():
    css = covers.shelf_css()
    for shelf, cloth in covers.CLOTH.items():
        assert f".shelf-{shelf} {{ --cloth: #{cloth};" in css


def test_the_shelf_css_gives_each_volume_the_tint_of_its_cover():
    """The tint of a cover is a class of covers-<hash>.css, not a style attribute, which the check of the site
    refuses: v0.1.9 stopped in the check of the site on 132 of them."""
    css = covers.shelf_css(["S1", "P1", "S1", "bad code"])
    assert f".cloth-S1 {{ --cloth: #{covers.cloth('S1')}; }}" in css
    assert f".cloth-P1 {{ --cloth: #{covers.cloth('P1')}; }}" in css
    assert css.count(".cloth-S1 ") == 1 and "bad" not in css
    assert css.index(".shelf-S ") < css.index(".cloth-S1 ")    # the tint of the volume wins over the shelf


def test_the_cover_on_the_web_escapes_the_type():
    out = covers.cover_html("A1", "Rings & <fields>", "Undergraduate", "/read/a1/cover.svg", author="A. Author")
    assert 'class="cover shelf-A cloth-A1" aria-hidden="true"' in out and "style=" not in out
    assert 'loading="lazy"' not in out                  # a cover shows at once, also at the end of a long shelf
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


PHASES = """# Phases

## The phases

| Phase | Releases | Volumes | Count | Pages |
| --- | --- | --- | --- | --- |
| 1. Pilot | v0.4.0 | A1, A2 | 2 | 950 |
| 2. First year | v0.6.0 | F1, N1 | 2 | 900 |
| 4. Year two | v1.x | the 3 year 2 volumes | 3 | 700 |

With the D14 check a volume can pass its budget.

## Phase 4: year two

| Order | Volume | Track | Dependents | Why first |
| --- | --- | --- | --- | --- |
| 1 | A3 Groups | 1 | 135 | Needs A2 |
| 2 | N3 Real Analysis | 2 | 238 | Needed by N6 |

## Phase 5: year three

1. **Wave 1 (2 volumes):** N6 Measure, A4 Rings. N6 by itself is needed by most.
2. **Wave 2:** the others. By shelf: D1 to D3 (3).

## The school track

| Order | Volumes | Count | Pages | Why |
| --- | --- | --- | --- | --- |
| 1 | High school: S3 to S4 | 2 | 300 | First |
| 2 | Elementary: S1 to S2 | 2 | 200 | Last |
"""


def test_the_order_of_writing(tmp_path):
    codes = ["A1", "A2", "A3", "A4", "F1", "N1", "N3", "N6", "D1", "D2", "D3", "D14", "S1", "S2", "S3", "S4", "S5"]
    (tmp_path / "roadmap.yaml").write_text(
        "volumes:\n" + "".join(f"  - code: {c}\n    title: T{c}\n" for c in codes), encoding="utf-8")
    plan = tmp_path / "docs" / "plan" / "roadmap"
    plan.mkdir(parents=True)
    (plan / "phases.md").write_text(PHASES, encoding="utf-8")
    uni, school = catalogue.writing_order(str(tmp_path))
    assert uni == ["A1", "A2", "F1", "N1", "A3", "N3", "N6", "A4", "D1", "D2", "D3"]
    assert school == ["S3", "S4", "S1", "S2"]
    started = {"A1", "F1", "S1"}
    assert catalogue.next_volumes(str(tmp_path), ["S1", "S5", "A1", "A2"], started, 6) == \
        ["S5", "A2", "S3", "N1", "S4", "A3"]
    # with no order of writing, the roadmap in shelf order
    (plan / "phases.md").unlink()
    assert catalogue.writing_order(str(tmp_path)) == ([], [])
    assert catalogue.next_volumes(str(tmp_path), ["A2"], started, 3) == ["A2", "A3", "A4"]
