"""scripts/roadmap_status.py: the status of each volume in the roadmap, from the chapters of a checkout."""

import importlib.util
import pathlib
import subprocess

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scripts" / "roadmap_status.py"
spec = importlib.util.spec_from_file_location("roadmap_status", SCRIPT)
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)


def entry(code, status="planned"):
    return f"### {code} Title of {code}\n\n```yaml\ncode: {code}\nstatus: {status}\n```\n\n**Why read it.** Text.\n\n"


def volume(root, code, listed, written):
    d = root / "content" / f"{code}-x"
    d.mkdir(parents=True, exist_ok=True)
    (d / "volume.yaml").write_text(f"code: {code}\nchapters:\n" + "".join(f"  - {c}\n" for c in listed))
    for c in written:
        (d / c).mkdir(exist_ok=True)
        (d / c / "chapter.yaml").write_text("title: t\n")


def git(root, *args):
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com",
                    "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args], check=True, capture_output=True)


def handbook(tmp_path):
    volume(tmp_path, "A1", ["01-a", "02-b"], ["01-a", "02-b"])
    volume(tmp_path, "A2", ["01-a", "02-b"], ["01-a"])
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "one")
    git(tmp_path, "tag", "v0.1.9")
    git(tmp_path, "tag", "v0.1.10")
    volume(tmp_path, "A2", ["01-a", "02-b"], ["01-a", "02-b"])
    volume(tmp_path, "A3", ["01-a"], [])
    return tmp_path


def test_statuses(tmp_path):
    root = handbook(tmp_path)
    assert rs.latest_tag(root) == "v0.1.10"
    assert rs.statuses(root, "v0.1.10") == {"A1": "released", "A2": "review", "A3": "writing"}
    assert rs.statuses(root, "")["A1"] == "review"


def test_update_keeps_the_rest():
    text = entry("A1") + entry("A2", "writing") + entry("A3") + entry("A4", "withdrawn")
    new, changes = rs.update(text, {"A1": "released", "A2": "writing"})
    assert changes == [("A1", "planned", "released")]
    assert new == text.replace("code: A1\nstatus: planned", "code: A1\nstatus: released")


def test_main_writes_and_then_finds_nothing(tmp_path, capsys):
    root = handbook(tmp_path)
    shelf = root / "docs/plan/roadmap/A-algebra.md"
    shelf.parent.mkdir(parents=True)
    shelf.write_text(entry("A1") + entry("A2") + entry("A3") + entry("A4"))
    (root / "tools").mkdir()
    (root / "tools/roadmap_export.py").write_text("open('roadmap.yaml', 'w').write('done')\n")
    assert rs.main([str(root)]) == 1 and "planned" in shelf.read_text() and not (root / "roadmap.yaml").exists()
    assert rs.main([str(root), "--write"]) == 0 and (root / "roadmap.yaml").read_text() == "done"
    assert [s for s in rs.STATUS.findall(shelf.read_text())] == ["released", "review", "writing", "planned"]
    assert rs.main([str(root)]) == 0
    assert "0 volumes out of date" in capsys.readouterr().out
