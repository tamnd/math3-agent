"""check._file_ids: the ids of the files for the key of a check, from the index of git where that is safe."""
import os
import subprocess

from mhb import check


def _git(root, *args):
    return subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
                          check=True, capture_output=True, text=True).stdout.strip()


def _repo(root):
    root.mkdir()
    _git(root, "init", "-q")
    for name in ("a.md", "b.md", "c.svg", "gone.md"):
        (root / name).write_text(name)
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "one")


def _ids(root):
    return check._file_ids(str(root), check._handbook_files(str(root)))


def test_the_ids_are_the_blob_ids_and_clean_files_are_not_read(tmp_path, monkeypatch):
    root = tmp_path / "r"
    _repo(root)
    (root / "b.md").write_text("changed")
    (root / "new.md").write_text("new")
    os.remove(root / "gone.md")
    read, real = [], open
    monkeypatch.setattr("builtins.open", lambda p, *a, **k: read.append(os.path.basename(str(p))) or real(p, *a, **k))
    ids = _ids(root)
    monkeypatch.undo()
    assert ids == {n: _git(root, "hash-object", n) for n in ("a.md", "b.md", "c.svg", "new.md")}
    assert sorted(n for n in read if n.endswith((".md", ".svg"))) == ["b.md", "new.md"]


def test_the_ids_do_not_depend_on_git(tmp_path):
    root = tmp_path / "r"
    _repo(root)
    ids = _ids(root)
    (root / ".git").rename(tmp_path / "git")
    assert _ids(root) == ids


def test_a_file_that_git_does_not_compare_is_read(tmp_path):
    root = tmp_path / "r"
    _repo(root)
    _git(root, "update-index", "--assume-unchanged", "a.md")
    _git(root, "update-index", "--skip-worktree", "b.md")
    for n in ("a.md", "b.md"):
        (root / n).write_text("changed " + n)
    ids = _ids(root)
    assert all(ids[n] == _git(root, "hash-object", n) for n in ("a.md", "b.md"))
