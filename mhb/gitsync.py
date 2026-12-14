"""Clones that belong to mhb, and the versions of the handbook's releases.

A clone of mhb is never a working copy that a person or an agent edits: each fetch moves it to the ref with a forced
checkout and removes the files that git does not track. `mhb site sync` and `mhb publish` use these functions, so
both fetch the same way.

    fetch_clean(url, folder, ref)        clone or fetch, check out the ref, clean; return the full commit
    pick_version(tags, "patch")          the next patch version after the highest vX.Y.Z tag
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")


class GitError(Exception):
    """A git command failed. The message names the command and gives the last line of its error."""


def git(folder: str, *args: str, timeout: int = 600) -> str:
    cmd = ["git", "-C", folder, *args] if folder else ["git", *args]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise GitError(f"git {' '.join(args[:2])}: {e}") from e
    if r.returncode != 0:
        err = (r.stderr.strip().splitlines() or ["exit code " + str(r.returncode)])[-1]
        raise GitError(f"git {' '.join(args[:2])}: {err}")
    return r.stdout.strip()


def fetch_clean(url: str, folder: str, ref: str = "main", keep_ignored: bool = True) -> str:
    """Bring the clone in `folder` to `ref` of `url` and return the full commit.

    The checkout is forced and detached, and `git clean` removes the files that git does not track, so local changes
    (for example the pictures that `mhb figs` redraws) never block the next fetch. With keep_ignored the ignored files
    stay, as the caches in .cache/ of the handbook; without it the clean removes them too."""
    if not os.path.isdir(os.path.join(folder, ".git")):
        os.makedirs(os.path.dirname(os.path.abspath(folder)), exist_ok=True)
        git("", "clone", "-q", url, folder)
    elif git(folder, "remote", "get-url", "origin") != url:
        git(folder, "remote", "set-url", "origin", url)
    git(folder, "fetch", "-q", "--tags", "--force", "origin", ref)
    git(folder, "checkout", "-q", "--force", "--detach", "FETCH_HEAD")
    git(folder, "clean", "-q", "-d", "--force", *([] if keep_ignored else ["-x"]))
    sha = git(folder, "rev-parse", "HEAD")
    print(f"{os.path.basename(folder)} at {ref}: {git(folder, 'log', '-1', '--format=%h %cs %s')}", file=sys.stderr)
    return sha


def describe(folder: str) -> str:
    """One line about HEAD: the short commit, its date and its subject."""
    try:
        return git(folder, "log", "-1", "--format=%h %cs %s")
    except GitError:
        return ""


def tags(folder: str) -> list[str]:
    try:
        return git(folder, "tag", "--list", "v*").split()
    except GitError:
        return []


def parse(tag: str) -> tuple[int, int, int] | None:
    m = TAG.match(tag.strip())
    return (int(m[1]), int(m[2]), int(m[3])) if m else None


def latest(all_tags: list[str]) -> str:
    """The highest tag of the form vX.Y.Z, or "" when there is none."""
    best = max((p for p in map(parse, all_tags) if p), default=None)
    return "v{}.{}.{}".format(*best) if best else ""


def pick_version(all_tags: list[str], spec: str) -> str:
    """The tag of a release: `spec` itself when it is vX.Y.Z (or X.Y.Z), else the next patch or minor version after
    the highest vX.Y.Z tag. With no such tag, the first version is v0.1.0. A tag that exists already is returned as
    it is: release.publish then accepts it only when it is on the same commit."""
    spec = spec.strip()
    if parse(spec) or parse("v" + spec):
        return spec if spec.startswith("v") else "v" + spec
    if spec not in ("patch", "minor"):
        raise ValueError(f"--release takes vX.Y.Z, patch or minor, not {spec!r}")
    top = latest(all_tags)
    if not top:
        return "v0.1.0"
    a, b, c = parse(top)
    return f"v{a}.{b}.{c + 1}" if spec == "patch" else f"v{a}.{b + 1}.0"
