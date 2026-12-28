"""mhb release: build the PDF and the EPUB of each volume with written chapters and publish them on GitHub.

    mhb release v0.1.0 [--volume all] [--repo tamnd/math3-handbook] [--dry-run]

The steps:

1. The handbook must be a clean checkout, and `mhb check` must give no fault.
2. `mhb build` writes each volume that has at least one chapter, with the version of the release in the title page.
3. Each file gets a stable name without the version, <code>-<slug>.pdf and <code>-<slug>.epub, so that a link to
   https://github.com/<repo>/releases/latest/download/S11-expressions-and-equations.pdf always gives the newest file.
4. The notes of the release list each volume: complete, or a draft with the chapters that are written, and its pages,
   figures and exercises.
5. Each translation whose state in i18n/languages.yaml is active or released adds the volumes that have at least
   one whole chapter in it (chapter.yaml and all the files of the chapter, its solutions too, are translated) and no
   fault of `mhb check --lang` in their files. A part that is not translated stays English with a note, and a stale
   file or a draft of an older English text stays in, as on the website. A draft that no reviewer has read yet is
   allowed; its copyright page says so. Those files are <code>-<slug>-<lang>.pdf and .epub, and the notes give the
   state of each language and how many chapters of each volume are in it.
6. `gh release create` makes the tag on the commit of HEAD and uploads the files. When the release exists already on
   the same commit, `gh release upload --clobber` replaces the files and `gh release edit` replaces the notes. A tag
   on another commit stops the release.

`mhb publish` (mhb/publish.py) runs the same steps through faults(), build_files(), translations(), write_notes()
and publish().

The files stay in .cache/release/<version>/ in the handbook. Nothing here needs GitHub Actions.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

from . import figs

DEFAULT_REPO = "tamnd/math3-handbook"


def git(root: str, *args: str) -> str:
    r = subprocess.run(["git", "-C", root, *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"mhb release: git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def stable_name(v, lang: str = "en") -> str:
    """The name of a volume's files without the version: S11-expressions-and-equations, and for another language
    than English the tag after it, S11-expressions-and-equations-vi (docs/languages.md of the handbook)."""
    return f"{v.code}-{v.slug}" + ("" if lang in ("", "en") else f"-{lang}")


def status(v) -> str:
    """complete, or a draft with the count of written chapters, as "draft, 6 of 11 chapters"."""
    if not v.planned:
        return "complete"
    return f"draft, {len(v.chapters)} of {len(v.chapters) + len(v.planned)} chapters"


RELEASED = ("active", "released")      # the states of a language whose volumes a release includes


def lang_state(t: dict, name: str = "") -> str:
    """The state of a volume in a language for the notes, from languages.counts, the whole chapters (`chapters`,
    from languages.chapters_done) and the faults of its check."""
    if t.get("faults"):
        return f"not included: {t['faults']} faults of mhb check --lang"
    done, total = t.get("chapters") or (0, 0)
    if not done:
        return "not included: no whole chapter yet"
    out = ["draft, not reviewed" if t.get("draft") else "reviewed"]
    if done < total:
        out.append(f"{done} of {total} chapters in {name or 'the language'}; the rest in English")
    if t.get("stale"):
        out.append(f"{t['stale']} stale")
    if t.get("behind"):
        out.append(f"{t['behind']} behind the English text")
    return "; ".join(out)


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
            lines.append(f"| {r['code']} {r['title']} | {lang_state(t, g['name'])} | {done} of {t.get('total', 0)} | "
                         f"{files} |")
        lines.append("")
    lines.append("A volume is in a language when at least one of its chapters is whole in it (the chapter and all its "
                 "pages and solutions are translated) and the check of the language gives no fault in its files. A "
                 "part that is not translated yet is in English, with a note. A stale translation stays in, as on the "
                 "website. A draft translation is one that no reviewer has read yet.")
    return lines


def notes(version: str, commit: str, agent: str, rows: list[dict], repo: str, langs: list[dict] | None = None,
          soft: list | None = None) -> str:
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
    lines += soft_notes(soft or [])
    lines += ["", f"Built from {commit[:12]} with mhb {agent}."]
    return "\n".join(lines) + "\n"


def gh(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["gh", *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise SystemExit(f"mhb release: gh {' '.join(args[:3])}: {r.stderr.strip()}")
    return r


# The faults of `mhb check` that stop a pull request but not a release: the page budgets (B001 of a chapter, B002 of
# a volume). A chapter over its budget is a matter of length, and the books are still right, so a release ships
# them and its notes list them. Every other fault (references, labels, figures, builds, translations) stops it.
SOFT = ("B001", "B002")


def faults(book) -> tuple[list, int, list]:
    """Run `mhb check` on the whole handbook. Print each fault, and return the faults that stop a release, the count
    of warnings, and the faults of SOFT (the page budgets), which do not stop it."""
    from .check import check, counts
    was = {k: os.environ.get(k) for k in ("MHB_KATEX", "MHB_PANDOC")}
    os.environ["MHB_KATEX"] = "need"        # P003 with the KaTeX of the site, never the rule of thumb (texcheck.py)
    os.environ["MHB_PANDOC"] = "need"       # P001, the dry run of the reader, never skipped for no pandoc
    try:
        diags = check(book, None)
    finally:
        for k, x in was.items():
            if x is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = x
    bad = [d for d in diags if d.level == "fault" and d.code not in SOFT]
    soft = [d for d in diags if d.level == "fault" and d.code in SOFT]
    for d in bad + soft:
        print(d, file=sys.stderr)
    nf, nw = counts(diags)
    print(f"mhb check: {nf} faults, {nw} warnings" + (f"; {len(soft)} of the faults are page budgets, which do not "
          "stop a release" if soft else ""), file=sys.stderr)
    return bad, nw, soft


def soft_notes(soft: list) -> list[str]:
    """The lines of the notes for the faults of SOFT: each chapter or volume over its page budget."""
    if not soft:
        return []
    out = ["", "Over the page budget (`mhb check` B001 and B002; a release still ships these volumes):", ""]
    return out + [f"- {d.path}: {d.msg}" for d in soft]


def build_files(book, vols, version: str, out: str, date: str = "", jobs: int = 0) -> tuple[list[dict], list]:
    """Build the English PDF and EPUB of the volumes into `out` with `mhb build` (and its cache), and copy each file
    to its stable name in `out`. Return a row for the notes for each volume, and the files. A failed build stops
    with SystemExit. translations() builds the other languages."""
    from .__main__ import main
    os.makedirs(out, exist_ok=True)
    cmd = ["build", "--root", book.root, "--volume", ",".join(v.code for v in vols), "--version", version,
           "--out", out, *(["--date", date] if date else []), *(["--jobs", str(jobs)] if jobs else [])]
    rc = main(cmd)
    rp = os.path.join(out, "report.json")
    report = json.load(open(rp)) if os.path.exists(rp) else {}
    if rc != 0:
        raise SystemExit("mhb release: a build failed; see the lines above")
    rows, files = [], []
    for v in vols:
        info = report.get(v.code, {})
        if not info:
            continue
        if not info.get("pages") and info.get("pdf") and os.path.exists(info["pdf"]):
            from .latex import pdf_pages
            info["pages"] = pdf_pages(info["pdf"]) or ""
        row = {"code": v.code, "title": v.title, "name": stable_name(v), "state": status(v),
               "pages": info.get("pages", ""), "figures": info.get("figures", ""),
               "exercises": info.get("exercises", ""), "cached": bool(info.get("cached"))}
        for ext in ("pdf", "epub"):
            src = info.get(ext)
            if src and os.path.exists(src):
                dst = os.path.join(out, f"{row['name']}.{ext}")
                if os.path.abspath(src) != os.path.abspath(dst):
                    figs.copy(src, dst)     # a clone on APFS: the books take no new space
                files.append(dst)
                row[ext] = dst
        rows.append(row)
    return rows, files


def write_notes(tag: str, commit: str, rows: list[dict], repo: str, out: str, langs: list[dict] | None = None,
                soft: list | None = None) -> str:
    from . import __version__
    nf = os.path.join(out, "NOTES.md")
    open(nf, "w", encoding="utf-8").write(notes(tag, commit, __version__, rows, repo, langs, soft))
    return nf


def tag_commit(tag: str, repo: str) -> str:
    """The commit of a tag on GitHub, or "" when the tag does not exist."""
    r = gh("api", f"repos/{repo}/commits/{tag}", "--jq", ".sha", check=False)
    return r.stdout.strip() if r.returncode == 0 else ""


def publish(tag: str, commit: str, files: list[str], notes_file: str, repo: str) -> str:
    """Create the release `tag` on `commit` with the files, or update the files and the notes of a release that is
    on the same commit. A tag on another commit stops with SystemExit: a release always matches its commit."""
    title = f"Math 3.0 {tag}"
    have = tag_commit(tag, repo)
    if have and have != commit:
        raise SystemExit(f"mhb release: the tag {tag} of {repo} is on {have[:12]}, not on {commit[:12]}; "
                         "pick another version")
    if gh("release", "view", tag, "-R", repo, check=False).returncode == 0:
        gh("release", "upload", tag, "-R", repo, "--clobber", *files)
        gh("release", "edit", tag, "-R", repo, "--title", title, "--notes-file", notes_file)
        print(f"mhb release {tag}: updated the files and the notes", file=sys.stderr)
    else:
        gh("release", "create", tag, "-R", repo, "--target", commit, "--title", title, "--notes-file", notes_file,
           *files)
        print(f"mhb release {tag}: created", file=sys.stderr)
    url = f"https://github.com/{repo}/releases/tag/{tag}"
    print(url, file=sys.stderr)
    return url


def cmd_release(args) -> int:
    from .__main__ import load, pick
    tag = args.tag if args.tag.startswith("v") else "v" + args.tag
    version = tag[1:]
    book = load(args)
    root = book.root
    if git(root, "status", "--porcelain", "--untracked-files=no") and not args.dry_run:
        raise SystemExit("mhb release: the handbook has changes that are not committed")
    commit = git(root, "rev-parse", "HEAD")

    print(f"mhb release {tag}: check", file=sys.stderr)
    bad, _, soft = faults(book)
    if bad:
        raise SystemExit("mhb release: mhb check gives faults; fix them first")

    vols = [v for v in pick(book, args.volume) if v.chapters]
    if not vols:
        raise SystemExit("mhb release: no volume has a written chapter")
    out = os.path.join(root, ".cache", "release", version)
    shutil.rmtree(out, ignore_errors=True)
    print(f"mhb release {tag}: build {', '.join(v.code for v in vols)}", file=sys.stderr)
    rows, files = build_files(book, vols, version, out, jobs=args.jobs)
    langs = translations(root, vols, out, version, files, jobs=args.jobs)
    nf = write_notes(tag, commit, rows, args.repo, out, langs, soft)
    print(open(nf, encoding="utf-8").read())
    if args.dry_run:
        print(f"mhb release {tag}: dry run, files in {out}", file=sys.stderr)
        return 0
    publish(tag, commit, files, nf, args.repo)
    return 0


def translations(root: str, vols: list, out: str, version: str, files: list[str],
                 only: set[str] | None = None, jobs: int = 0) -> list[dict]:
    """Build the volumes with a whole chapter in each active or released language (languages.chapters_done), copy
    their files to stable names in `out` and add them to `files`. The result has one entry per language other than
    English, for the notes. With `only`, a set of tags in lower case, the other languages are left out."""
    from . import languages
    from .__main__ import main
    from .book import Book
    from .check import check
    from .diag import FAULT

    out_langs = []
    for lang in languages.load(root):
        if lang.state == "source" or (only is not None and lang.tag.lower() not in only):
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
            t["chapters"] = list(languages.chapters_done(root, lang, v))
            g["rows"].append({"code": v.code, "title": book.volume(v.code).title, "translation": t,
                              "name": stable_name(v, lang.tag.lower())})
            if t["chapters"][0] and not t["faults"]:
                ok.append(v.code)
        if not ok:
            continue
        d = os.path.join(out, lang.tag.lower())
        print(f"mhb release: build {', '.join(ok)} in {lang.tag}", file=sys.stderr)
        rc = main(["build", "--root", root, "--volume", ",".join(ok), "--version", version, "--out", d,
                   "--lang", lang.tag, *(["--jobs", str(jobs)] if jobs else [])])
        if rc != 0:
            raise SystemExit(f"mhb release: a build in {lang.tag} failed; see the lines above")
        report = json.load(open(os.path.join(d, "report.json")))
        for row in g["rows"]:
            info = report.get(row["code"], {})
            if info:
                row["cached"] = bool(info.get("cached"))
            for ext in ("pdf", "epub"):
                src = info.get(ext)
                if src and os.path.exists(src):
                    dst = os.path.join(out, f"{row['name']}.{ext}")
                    figs.copy(src, dst)     # a clone on APFS: the books take no new space
                    files.append(dst)
                    row[ext] = dst
    return out_langs


def add_parser(sub, common) -> None:
    r = sub.add_parser("release", parents=[common], help="build the volumes and publish them as a GitHub release")
    r.add_argument("tag", help="the version, as v0.1.0")
    r.add_argument("--volume", default="all", help="the volumes to publish (default all with written chapters)")
    r.add_argument("--repo", default=DEFAULT_REPO, help=f"the GitHub repository (default {DEFAULT_REPO})")
    r.add_argument("--dry-run", action="store_true", help="build and write the notes, but publish nothing")
    r.add_argument("--jobs", type=int, default=0, help="the books built at once (default $MHB_JOBS, else the cores "
                   "less two)")
