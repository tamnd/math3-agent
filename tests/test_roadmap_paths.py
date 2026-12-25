"""scripts/roadmap_paths.py: the reading paths and the list of volumes of the roadmap."""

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


def test_order_and_redundant():
    r = rp.Roadmap(data())
    assert r.order == ["S1", "A1", "N1", "A2", "N2", "A10"]
    assert r.redundant() == [("N2", "A1")]


def test_cycle():
    d = data()
    d["volumes"][1]["prerequisites"] = ["A2"]
    with pytest.raises(ValueError, match="cycle.*A1, A10, A2, N1, N2"):
        rp.Roadmap(d)


def test_right_pages_have_no_fault():
    r = rp.Roadmap(data())
    assert rp.paths(GOOD_PATHS, r) == (GOOD_PATHS, [], [])
    assert rp.volumes(GOOD_VOLUMES, r) == (GOOD_VOLUMES, [])


@pytest.mark.parametrize("old, new", [
    ("A1, N1, A2, N2, A10", "A1, A2, N1, N2, A10"),
    ("A1, N1, A2, N2, A10 | 5", "A1, A2, N2, A10 | 4"),
    ("3,000", "2,900"),
])
def test_wrong_path(old, new):
    text, wrong, _ = rp.paths(GOOD_PATHS.replace(old, new), rp.Roadmap(data()))
    assert text == GOOD_PATHS and len(wrong) == 1


def test_a_volume_that_no_goal_needs_stays_and_is_named():
    row = "| 2 | Reader | N1 | A2, A1, N1 | 3 | 900 |"
    text, wrong, notes = rp.paths(row, rp.Roadmap(data()))
    assert text == "| 2 | Reader | N1 | A1, N1, A2 | 3 | 900 |"
    assert len(wrong) == 1 and notes == ["path 2: no goal needs A2"]


def test_a_school_goal_takes_the_school_volumes():
    row = "| 0 | School | S1 | S1 | 1 | 100 |"
    assert rp.paths(row, rp.Roadmap(data())) == (row, [], [])


def test_missing_and_unknown_volume():
    text = GOOD_VOLUMES.replace("[N2](N.md#n2)", "[N3](N.md#n3)")
    wrong = rp.volumes(text, rp.Roadmap(data()))[1]
    assert wrong == ["volumes.md: N3 is not in roadmap.yaml", "volumes.md: no row for N2"]


def test_main_writes_and_then_finds_nothing(tmp_path, capsys):
    d = tmp_path / "docs/plan/roadmap"
    d.mkdir(parents=True)
    (tmp_path / "roadmap.yaml").write_text(yaml.safe_dump(data(), sort_keys=False))
    (d / "paths.md").write_text(GOOD_PATHS.replace("N1, A2", "A2, N1"))
    (d / "volumes.md").write_text(GOOD_VOLUMES.replace("| 400 |", "| 450 |").replace("| 1,400 |", "| 1,450 |"))
    assert rp.main([str(tmp_path)]) == 1
    assert "3 faults found" in capsys.readouterr().out
    assert rp.main([str(tmp_path), "--write"]) == 0
    assert (d / "paths.md").read_text() == GOOD_PATHS and (d / "volumes.md").read_text() == GOOD_VOLUMES
    capsys.readouterr()
    assert rp.main([str(tmp_path)]) == 0
    assert "N2: the prerequisite A1 is redundant" in capsys.readouterr().out
