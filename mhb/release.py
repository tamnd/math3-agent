"""mhb release: build the PDF and the EPUB of each volume with written chapters and publish them on GitHub.

    mhb release v0.1.0 [--volume all] [--repo tamnd/math3-handbook] [--dry-run]

The steps:

1. The handbook must be a clean checkout, and `mhb check` must give no fault.
2. `mhb build` writes each volume that has at least one chapter, with the version of the release in the title page.
3. Each file gets a stable name without the version, <code>-<slug>.pdf and <code>-<slug>.epub, so that a link to
   https://github.com/<repo>/releases/latest/download/S11-expressions-and-equations.pdf always gives the newest file.
4. The notes of the release list each volume: complete, or a draft with the chapters that are written, and its pages,
   figures and exercises.
5. Each translation whose state in i18n/languages.yaml is active or released adds the volumes that are whole in it:
   every file is translated, no draft follows an older English text, no file is stale, and `mhb check --lang` gives
   no fault in the files of the volume. A draft that no reviewer has read yet is allowed; its copyright page says
   so. Those files are <code>-<slug>-<lang>.pdf and .epub, and the notes give the state of each language.
6. `gh release create` makes the tag on the commit of HEAD and uploads the files. When the release exists already,
   `gh release upload --clobber` replaces the files and `gh release edit` replaces the notes.

The files stay in .cache/release/<version>/ in the handbook. Nothing here needs GitHub Actions.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

DEFAULT_REPO = "tamnd/math3-handbook"


def git(root: str, *args: str) -> str:
    r = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"mhb release: git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def stable_name(v) -> str:
    """The name of a volume's files without the version: S11-expressions-and-equations."""
    return f"{v.code}-{v.slug}"


def status(v) -> str:
    """complete, or a draft with the count of written chapters, as "draft, 6 of 11 chapters"."""
    if not v.planned:
        return "complete"
    return f"draft, {len(v.chapters)} of {len(v.chapters) + len(v.planned)} chapters"


RELEASED = ("active", "released")      # the states of a language whose whole volumes a release includes


def lang_state(t: dict) -> str:
    """The state of a volume in a language for the notes, from languages.counts and the faults of its check."""
    if t.get("faults"):
        return f"not included: {t['faults']} faults of mhb check --lang"
    parts = [f"{t[k]} {k}" for k in ("missing", "stale") if t.get(k)]
    if t.get("behind"):
        parts.append(f"{t['behind']} behind the English text")
    if parts:
        return "not included: " + ", ".join(parts)
    return "draft, not reviewed" if t.get("draft") else "reviewed"


def lang_notes(version: str, langs: list[dict], repo: str) -> list[str]:
    """The section of the notes on the translations: for each language, the state of each volume and its files."""
    if not langs:
        return []
    lines = ["", "## Languages", ""]
    for g in langs:
        if g["state"] not in RELEASED:
            lines.append(f"{g['name']} ({g['tag']}): {g['state']}, not in this release.")
            lines.append("")
            continue
        lines += [f"{g['name']} ({g['tag']}): {g['state']}.", "",
                  "| Volume | State | Translated files | Files |", "| --- | --- | --- | --- |"]
        for r in g["rows"]:
            t = r["translation"]
            done = t.get("current", 0) + t.get("draft", 0) + t.get("stale", 0)
            files = " ".join(f"[{ext.upper()}](https://github.com/{repo}/releases/download/{version}/{r['name']}.{ext})"
                             for ext in ("pdf", "epub") if r.get(ext))
            lines.append(f"| {r['code']} {r['title']} | {lang_state(t)} | {done} of {t.get('total', 0)} | {files} |")
        lines.append("")
    lines.append("A volume is in a language when all its files are translated from the English text of this release. "
                 "A draft translation is one that no reviewer has read yet.")
    return lines


def notes(version: str, commit: str, agent: str, rows: list[dict], repo: str, langs: list[dict] | None = None) -> str:
    lines = [f"Math 3.0, {version}. The PDF and the EPUB of each volume that has written chapters.", ""]
    lines += ["| Volume | State | Pages | Figures | Exercises | Files |", "| --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        files = " ".join(f"[{ext.upper()}](https://github.com/{repo}/releases/download/{version}/{r['name']}.{ext})"
                         for ext in ("pdf", "epub") if r.get(ext))
        lines.append(f"| {r['code']} {r['title']} | {r['state']} | {r.get('pages', '')} | {r.get('figures', '')} | "
                     f"{r.get('exercises', '')} | {files} |")
    lines += ["", "A draft volume has only the chapters that are written; the rest come in later releases. The link "
              f"https://github.com/{repo}/releases/latest/download/<file> always gives the newest file."]
    lines += lang_notes(version, langs or [], repo)
    lines += ["", f"Built from {commit[:12]} with mhb {agent}."]
    return "\n".join(lines) + "\n"


def gh(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise SystemExit(f"mhb release: gh {' '.join(args[:3])}: {r.stderr.strip()}")
    return r


def cmd_release(args) -> int:
    from . import __version__
    from .__main__ import load, main, pick
    tag = args.tag if args.tag.startswith("v") else "v" + args.tag
    version = tag[1:]
    book = load(args)
    root = book.root
    if git(root, "status", "--porcelain", "--untracked-files=no") and not args.dry_run:
        raise SystemExit("mhb release: the handbook has changes that are not committed")
    commit = git(root, "rev-parse", "HEAD")

    print(f"mhb release {tag}: check", file=sys.stderr)
    if main(["check", "--root", root]) != 0:
        raise SystemExit("mhb release: mhb check gives faults; fix them first")

    vols = [v for v in pick(book, args.volume) if v.chapters]
    if not vols:
        raise SystemExit("mhb release: no volume has a written chapter")
    out = os.path.join(root, ".cache", "release", version)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    print(f"mhb release {tag}: build {', '.join(v.code for v in vols)}", file=sys.stderr)
    rc = main(["build", "--root", root, "--volume", ",".join(v.code for v in vols), "--version", version,
               "--out", out])
    report = json.load(open(os.path.join(out, "report.json")))
    if rc != 0:
        raise SystemExit("mhb release: a build failed; see the lines above")

    rows, files = [], []
    for v in vols:
        info = report.get(v.code, {})
        row = {"code": v.code, "title": v.title, "name": stable_name(v), "state": status(v),
               "pages": info.get("pages", ""), "figures": info.get("figures", ""),
               "exercises": info.get("exercises", "")}
        for ext in ("pdf", "epub"):
            src = info.get(ext)
            if src and os.path.exists(src):
                dst = os.path.join(out, f"{row['name']}.{ext}")
                shutil.copy(src, dst)
                files.append(dst)
                row[ext] = dst
        rows.append(row)
    langs = translations(root, vols, out, version, files)
    body = notes(tag, commit, __version__, rows, args.repo, langs)
    nf = os.path.join(out, "NOTES.md")
    open(nf, "w", encoding="utf-8").write(body)
    print(body)
    if args.dry_run:
        print(f"mhb release {tag}: dry run, files in {out}", file=sys.stderr)
        return 0

    title = f"Math 3.0 {tag}"
    if gh("release", "view", tag, "-R", args.repo, check=False).returncode == 0:
        gh("release", "upload", tag, "-R", args.repo, "--clobber", *files)
        gh("release", "edit", tag, "-R", args.repo, "--title", title, "--notes-file", nf)
        print(f"mhb release {tag}: updated the files and the notes", file=sys.stderr)
    else:
        gh("release", "create", tag, "-R", args.repo, "--target", commit, "--title", title, "--notes-file", nf,
           *files)
        print(f"mhb release {tag}: created", file=sys.stderr)
    print(f"https://github.com/{args.repo}/releases/tag/{tag}", file=sys.stderr)
    return 0


def translations(root: str, vols: list, out: str, version: str, files: list[str]) -> list[dict]:
    """Build the volumes that are whole in each active or released language, copy their files to stable names in
    `out` and add them to `files`. The result has one entry per language other than English, for the notes."""
    from . import languages
    from .__main__ import main
    from .book import Book
    from .check import check
    from .diag import FAULT

    out_langs = []
    for lang in languages.load(root):
        if lang.state == "source":
            continue
        g = {"tag": lang.tag, "name": lang.name, "state": lang.state, "rows": []}
        out_langs.append(g)
        if lang.state not in RELEASED:
            continue
        print(f"mhb release: check --lang {lang.tag}", file=sys.stderr)
        book = Book(root, lang.tag)
        diags = check(book, [v.code for v in vols])
        dirs = tuple(f"i18n/{lang.folder}/{v.dirname}/" for v in book.volumes)
        strings_bad = any(d.level == FAULT and not d.path.startswith(dirs) for d in diags)   # I003 and the like
        ok = []
        for v in vols:
            states = [languages.state(root, lang, rel) for rel in languages.sources(v)]
            t = languages.counts(states)
            prefix = f"i18n/{lang.folder}/{v.dirname}/"
            t["faults"] = sum(1 for d in diags if d.level == FAULT and (d.path.startswith(prefix) or strings_bad))
            g["rows"].append({"code": v.code, "title": book.volume(v.code).title, "translation": t,
                              "name": f"{stable_name(v)}-{lang.tag.lower()}"})
            if languages.whole(states) and not t["faults"]:
                ok.append(v.code)
        if not ok:
            continue
        d = os.path.join(out, lang.tag.lower())
        print(f"mhb release: build {', '.join(ok)} in {lang.tag}", file=sys.stderr)
        rc = main(["build", "--root", root, "--volume", ",".join(ok), "--version", version, "--out", d,
                   "--lang", lang.tag])
        if rc != 0:
            raise SystemExit(f"mhb release: a build in {lang.tag} failed; see the lines above")
        report = json.load(open(os.path.join(d, "report.json")))
        for row in g["rows"]:
            info = report.get(row["code"], {})
            for ext in ("pdf", "epub"):
                src = info.get(ext)
                if src and os.path.exists(src):
                    dst = os.path.join(out, f"{row['name']}.{ext}")
                    shutil.copy(src, dst)
                    files.append(dst)
                    row[ext] = dst
    return out_langs


def add_parser(sub, common) -> None:
    r = sub.add_parser("release", parents=[common], help="build the volumes and publish them as a GitHub release")
    r.add_argument("tag", help="the version, as v0.1.0")
    r.add_argument("--volume", default="all", help="the volumes to publish (default all with written chapters)")
    r.add_argument("--repo", default=DEFAULT_REPO, help=f"the GitHub repository (default {DEFAULT_REPO})")
    r.add_argument("--dry-run", action="store_true", help="build and write the notes, but publish nothing")
