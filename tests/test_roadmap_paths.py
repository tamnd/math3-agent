"""scripts/roadmap_paths.py: the pages of the roadmap and the volume.yaml files against roadmap.yaml."""

import importlib.util
import pathlib

import pytest
import yaml

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "roadmap_paths.py"
spec = importlib.util.spec_from_file_location("roadmap_paths", SCRIPT)
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)


def volume(code, level, prereqs, budget, year=None):
    v = {"code": code, "level": level, "prerequisites": prereqs, "budget": budget}
    return v | ({"year": year} if year else {})


def data():
    """A2 comes after N1 of a later shelf; N2 is of year 2, and its entry A1 is redundant."""
    return {
        "shelves": {"S": "School", "A": "Algebra", "N": "Analysis"},
        "levels": ["high", "undergraduate", "graduate"],
        "volumes": [
            volume("S1", "high", [], 100),
            volume("A1", "undergraduate", ["S1"], 200, 1),
            volume("A2", "undergraduate", ["N1"], 300, 1),
            volume("N1", "undergraduate", ["A1"], 400, 1),
            volume("N2", "undergraduate", ["A1", "N1"], 500, 2),
            volume("A10", "graduate", ["A2"], 1600),
        ],
    }


GOOD_PATHS = """| # | Reader | Goals | Codes | Volumes | Pages |
| --- | --- | --- | --- | --- | --- |
| 1 | Algebra, and more | A10, N2 | A1, N1, A2, N2, A10 | 5 | 3,000 |
"""

GOOD_VOLUMES = """| Level | Volumes | Pages |
| --- | --- | --- |
| high | 1 | 100 |
| undergraduate | 4 | 1,400 |
| graduate | 1 | 1,600 |
| total | 6 | 3,100 |

| S School | 1 | 100 |
| A Algebra | 3 | 2,100 |
| N Analysis | 2 | 900 |

| [S1](S.md#s1) | One | 9 to 9 | none | 100 |
| [A1](A.md#a1) | Two | 1 | S1 | 200 |
| [A2](A.md#a2) | Three | 1 | N1 | 300 |
| [N1](N.md#n1) | Four | 1 | A1 | 400 |
| [N2](N.md#n2) | Five | 2 | A1, N1 | 500 |
| [A10](A.md#a10) | Six | A2 | 1,600 |
"""


GOOD_TOTALS = "The roadmap has 6 volumes and 3,100 pages of budget.\n\n" + GOOD_VOLUMES.split("\n\n")[0] + "\n"

HEAD = "| Code | Title | Level | Year | Prerequisites | Pages |\n| --- | --- | --- | --- | --- | --- |\n"

GOOD_SHELF = """| Code | Title | Level | Year | Prerequisites | Pages |
| --- | --- | --- | --- | --- | --- |
| A1 | Two | undergraduate | 1 | S1 | 200 |
| A2 | Three | undergraduate | 1 | N1 | 300 |
| A10 | Six | graduate | | A2 | 1,600 |

Totals: 3 volumes, 2,100 pages; by level: undergraduate 2 volumes, 500 pages (year 1: 2 volumes, 500 pages); \
graduate 1 volume and 1,600 pages.
"""


def handbook(root):
    """A small handbook without a fault; only A1 and N2 have a folder in content/."""
    d = root / "docs/plan/roadmap"
    d.mkdir(parents=True)
    (root / "roadmap.yaml").write_text(yaml.safe_dump(data(), sort_keys=False))
    (root / "docs/roadmap.md").write_text(GOOD_TOTALS)
    (d / "paths.md").write_text(GOOD_PATHS)
    (d / "volumes.md").write_text(GOOD_VOLUMES)
    (d / "A-algebra.md").write_text(GOOD_SHELF)
    (d / "S-school.md").write_text(
        HEAD + "| S1 | One | high | 9 | none | 100 |\n\n"
        "Totals: 1 volumes, 100 pages; by level: high 1 volume, 100 pages.\n")
    (d / "N-analysis.md").write_text(
        HEAD + "| N1 | Four | undergraduate | 1 | A1 | 400 |\n| N2 | Five | undergraduate | 2 | A1, N1 | 500 |\n\n"
        "Totals: 2 volumes, 900 pages; by level: undergraduate 2 volumes, 900 pages (year 1: 1 volume, 400 pages; "
        "year 2: 1 volume, 500 pages).\n")
    for name, code, budget, prereqs in (("A1-two", "A1", 200, ["S1"]), ("N2-five", "N2", 500, ["N1", "A1"])):
        (root / "content" / name).mkdir(parents=True)
        text = yaml.safe_dump({"code": code, "budget": budget, "prerequisites": prereqs})
        (root / "content" / name / "volume.yaml").write_text(text)
    return d


def test_order_and_redundant():
    r = rp.Roadmap(data())
    assert r.order == ["S1", "A1", "N1", "A2", "N2", "A10"]
    assert r.redundant() == [("N2", "A1")]


def test_cycle():
    d = data()
    d["volumes"][1]["prerequisites"] = ["A2"]
    with pytest.raises(ValueError, match="cycle.*A1, A10, A2, N1, N2"):
        rp.Roadmap(d)


def test_unknown_prerequisite():
    d = data()
    d["volumes"][1]["prerequisites"] = ["Z9"]
    with pytest.raises(ValueError, match="Z9 in A1"):
        rp.Roadmap(d)


def test_right_pages_have_no_fault():
    r = rp.Roadmap(data())
    assert rp.paths(GOOD_PATHS, r) == (GOOD_PATHS, [], [], [])
    assert rp.volumes(GOOD_VOLUMES, r) == (GOOD_VOLUMES, [], [])
    assert rp.shelf(GOOD_SHELF, r, "A-algebra.md") == (GOOD_SHELF, [], [])


@pytest.mark.parametrize("old, new", [
    ("A1, N1, A2, N2, A10", "A1, A2, N1, N2, A10"),
    ("A1, N1, A2, N2, A10 | 5", "A1, A2, N2, A10 | 4"),
    ("3,000", "2,900"),
])
def test_wrong_path(old, new):
    text, wrong, stay, _ = rp.paths(GOOD_PATHS.replace(old, new), rp.Roadmap(data()))
    assert text == GOOD_PATHS and len(wrong) == 1 and not stay


def test_a_volume_that_no_goal_needs_stays_and_is_named():
    row = "| 2 | Reader | N1 | A2, A1, N1 | 3 | 900 |"
    text, wrong, _, notes = rp.paths(row, rp.Roadmap(data()))
    assert text == "| 2 | Reader | N1 | A1, N1, A2 | 3 | 900 |"
    assert len(wrong) == 1 and notes == ["path 2: no goal needs A2"]


def test_a_volume_that_no_goal_needs_brings_its_prerequisites():
    row = "| 2 | Reader | A1 | A1, A2 | 2 | 500 |"
    text, wrong, _, notes = rp.paths(row, rp.Roadmap(data()))
    assert text == "| 2 | Reader | A1 | A1, N1, A2 | 3 | 900 |"
    assert len(wrong) == 1 and notes == ["path 2: no goal needs A2"]


def test_an_unknown_code_and_a_missing_blank_in_a_path():
    r = rp.Roadmap(data())
    row = "| 2 | Reader | N1 | A1, Z99, N1 | 3 | 900 |"
    assert rp.paths(row, r) == (row, [], ["path 2: not in roadmap.yaml: Z99"], [])
    assert rp.paths("| 2 | Reader | N1 | A1,N1 | 2 | 600 |", r)[0] == "| 2 | Reader | N1 | A1, N1 | 2 | 600 |"
    assert rp.paths("no table", r)[2] == ["paths.md: no row of a path"]


def test_a_school_goal_takes_the_school_volumes():
    row = "| 0 | School | S1 | S1 | 1 | 100 |"
    assert rp.paths(row, rp.Roadmap(data())) == (row, [], [], [])


def test_missing_double_and_unknown_volume():
    r = rp.Roadmap(data())
    wrong = rp.volumes(GOOD_VOLUMES.replace("[N2](N.md#n2)", "[N3](N.md#n3)"), r)[2]
    assert wrong == ["volumes.md: N3 is not in roadmap.yaml", "volumes.md: no rows for N2"]
    twice = "| [N2](N.md#n2) | Five | 2 | A1, N1 | 500 |\n"
    assert rp.volumes(GOOD_VOLUMES + twice, r)[2] == ["volumes.md: 2 rows for N2"]


@pytest.mark.parametrize("old, new, left", [
    ("| graduate | 1 | 1,600 |\n", "", "graduate"),
    ("| N Analysis | 2 | 900 |", "| N Analysis | 2 | 0.9k |", "N"),
    ("| total | 6 | 3,100 |\n", "", "total"),
])
def test_missing_row_of_totals(old, new, left):
    assert rp.volumes(GOOD_VOLUMES.replace(old, new), rp.Roadmap(data()))[2] == [
        f"volumes.md: no row of totals for {left}"]


@pytest.mark.parametrize("old, new", [
    ("| N1 | 300 |", "| A1, N1 | 300 |"),
    ("| S1 | 200 |", "| S1 | 250 |"),
    ("volumes, 2,100", "volumes, 2,000"),
    ("1: 2 volumes, 500", "1: 2 volumes, 450"),
    ("1 volume and 1,600", "1 volume and 1,500"),
])
def test_wrong_shelf_file(old, new):
    text, wrong, stay = rp.shelf(GOOD_SHELF.replace(old, new), rp.Roadmap(data()), "A-algebra.md")
    assert text == GOOD_SHELF and len(wrong) == 1 and not stay


def test_missing_part_of_the_totals():
    r = rp.Roadmap(data())
    text = GOOD_SHELF.replace("(year 1: 2 volumes, 500 pages)", "(two)")
    assert rp.shelf(text, r, "A-algebra.md")[2] == ["A-algebra.md: year 1 misses in the line of totals"]
    text = GOOD_SHELF.replace("1,600 pages.", "1,600 pgs.")
    assert rp.shelf(text, r, "A-algebra.md")[2] == ["A-algebra.md: graduate misses in the line of totals"]


def test_a_missing_path():
    text = "\n".join(f"| {n} | Reader | A1 | A1 | 1 | 200 |" for n in (1, 3))
    assert rp.paths(text, rp.Roadmap(data()))[2] == ["paths.md: the numbers of the paths are 1, 3"]


def test_the_sentence_with_the_totals():
    r = rp.Roadmap(data())
    text, wrong, _ = rp.front(GOOD_TOTALS.replace("3,100 pages of", "3,000 pages of"), r)
    assert text == GOOD_TOTALS and len(wrong) == 1
    assert rp.front(GOOD_TOTALS.replace("The roadmap", "It"), r)[2] == ["docs/roadmap.md: no sentence with the totals"]


def test_missing_files(tmp_path, capsys):
    d = handbook(tmp_path)
    (d / "A-algebra.md").unlink()
    for f in tmp_path.glob("content/*/volume.yaml"):
        f.unlink()
    assert rp.main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "no files for the shelf A" in out and "content/: no volume.yaml" in out


def test_missing_line_of_totals():
    text = GOOD_SHELF.replace("Totals:", "Sums:")
    assert rp.shelf(text, rp.Roadmap(data()), "A-algebra.md")[2] == ["A-algebra.md: no lines of totals"]


def test_volume_yaml(tmp_path):
    handbook(tmp_path)
    r = rp.Roadmap(data())
    assert rp.folders(tmp_path, r) == []
    f = tmp_path / "content/A1-two/volume.yaml"
    f.write_text("code: A1\nbudget: 250\nprerequisites: []\n")
    (tmp_path / "content/N2-five/volume.yaml").write_text("code: N7\nbudget: 1\n")
    (tmp_path / "content/X").mkdir()
    (tmp_path / "content/X/volume.yaml").write_text("budget: 1\n")
    assert rp.folders(tmp_path, r) == [
        "content/A1-two/volume.yaml: budget is 250, and the roadmap has 200",
        "content/A1-two/volume.yaml: prerequisites is [], and the roadmap has ['S1']",
        "content/N2-five/volume.yaml: N7 is not in roadmap.yaml",
        "content/X/volume.yaml: None is not in roadmap.yaml",
    ]


def test_main_writes_and_then_finds_nothing(tmp_path, capsys):
    d = handbook(tmp_path)
    (d / "paths.md").write_text(GOOD_PATHS.replace("N1, A2", "A2, N1"))
    (d / "volumes.md").write_text(GOOD_VOLUMES.replace("| 400 |", "| 450 |").replace("| 1,400 |", "| 1,450 |"))
    (tmp_path / "docs/roadmap.md").write_text(GOOD_TOTALS.replace("| 3,100", "| 3,000"))
    assert rp.main([str(tmp_path)]) == 1
    assert "faults: 4" in capsys.readouterr().out
    assert rp.main([str(tmp_path), "--write"]) == 0
    assert (d / "paths.md").read_text() == GOOD_PATHS and (d / "volumes.md").read_text() == GOOD_VOLUMES
    capsys.readouterr()
    assert rp.main([str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "N2: the prerequisite A1 is redundant" in out and "faults: 0" in out


def test_write_leaves_what_it_cannot_correct(tmp_path, capsys):
    d = handbook(tmp_path)
    (d / "volumes.md").write_text(GOOD_VOLUMES.replace("| [N2](N.md#n2) | Five | 2 | A1, N1 | 500 |\n", ""))
    yaml_file = tmp_path / "content/A1-two/volume.yaml"
    yaml_file.write_text("code: A1\nbudget: 250\nprerequisites: [S1]\n")
    assert rp.main([str(tmp_path), "--write"]) == 1
    assert "corrected: 0, left: 2" in capsys.readouterr().out
    assert "budget: 250" in yaml_file.read_text()
