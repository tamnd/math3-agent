"""site/hourly/hourly.sh with stand-ins for git, gh, curl and publish.sh: when it skips, when it makes a release
and when it only deploys and verifies the site of a release tag that is already on main."""

from __future__ import annotations

import base64
import datetime
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "site" / "hourly" / "hourly.sh"
MAIN = "a" * 40
PIN = "v0.2.22"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")

GIT = r"""#!/usr/bin/env bash
if [[ "$1" == ls-remote && "$2" == --tags ]]; then cat "$FAKE/tags" 2>/dev/null; exit 0; fi
if [[ "$1" == ls-remote ]]; then printf '%s\trefs/heads/main\n' "$FAKE_MAIN"; exit 0; fi
if [[ "$1" == clone ]]; then
  d="${@: -1}"; mkdir -p "$d/.git" "$d/site"; cp "$FAKE/publish.sh" "$d/site/publish.sh"; exit 0
fi
exit 0
"""

GH = r"""#!/usr/bin/env bash
echo "$*" >>"$FAKE/gh.log"
case "$1 $2" in
  "api "*) cat "$FAKE/edition.b64" ;;
  "issue list")
    if [[ "$*" == *"low disk"* ]]; then cat "$FAKE/disk_issue" 2>/dev/null; else cat "$FAKE/issue" 2>/dev/null; fi ;;
esac
exit 0
"""

CURL = r"""#!/usr/bin/env bash
[[ -f "$FAKE/version.json" ]] || exit 22
cat "$FAKE/version.json"
"""

UV = r"""#!/usr/bin/env bash
echo "${FAKE_REQUESTS:-unknown}"
"""

NOTIFY = r"""#!/usr/bin/env bash
printf '%s|%s\n' "$1" "$2" >>"$FAKE/notify.log"
"""

PUBLISH = r"""#!/usr/bin/env bash
echo "$*${MHB_PACK:+ MHB_PACK=$MHB_PACK}" >>"$FAKE/publish.log"
state="${MHB_PUBLISH_DIR}"
python3 -c 'import json,os,sys
r={"exit": int(os.environ.get("FAKE_RC", "0")), "release": os.environ.get("FAKE_RELEASE", ""),
   "error": os.environ.get("FAKE_ERROR", ""), "cache": "books: 2 rebuilt, 54 reused; figures: 0 drawn"}
if os.environ.get("FAKE_ASSETS"):
    r["assets"] = int(os.environ["FAKE_ASSETS"])
r["pack"] = "off: MHB_PACK=0" if os.environ.get("MHB_PACK") == "0" else "on"
open(sys.argv[1], "a").write(json.dumps(r) + "\n")' "$state/history.jsonl"
exit "${FAKE_RC:-0}"
"""


@pytest.fixture
def hourly(tmp_path):
    fake = tmp_path / "fake"
    bin_ = tmp_path / "bin"
    state = tmp_path / "state"
    for d in (fake, bin_, state):
        d.mkdir()
    for name, text in (("git", GIT), ("gh", GH), ("curl", CURL), ("uv", UV), ("notify", NOTIFY)):
        (bin_ / name).write_text(text)
        (bin_ / name).chmod(0o755)
    (fake / "publish.sh").write_text(PUBLISH)
    (fake / "edition.b64").write_text(base64.b64encode(f"agent_version: {PIN}  # pin\n".encode()).decode())

    def run(*args, rc=0, release="", error="", assets="", requests="", free_gb=""):
        env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "FAKE": str(fake), "FAKE_MAIN": MAIN,
               "MHB_HOURLY_DISK": str(tmp_path), "MHB_HOURLY_MIN_FREE_GB": free_gb or "0",
               "MHB_PUBLISH_DIR": str(state), "FAKE_RC": str(rc), "FAKE_RELEASE": release,
               "FAKE_ERROR": error, "FAKE_ASSETS": str(assets), "MHB_HOURLY_REMOTE": "", "FAKE_REQUESTS": requests,
               "MHB_HOURLY_NOTIFY": str(bin_ / "notify")}
        env.pop("MHB_PACK", None)
        p = subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, text=True, timeout=60)
        calls = (fake / "publish.log").read_text().splitlines() if (fake / "publish.log").exists() else []
        rows = (state / "status.tsv").read_text().splitlines()[1:] if (state / "status.tsv").exists() else []
        return p, calls, rows

    def tag(name):
        (fake / "tags").write_text(f"{MAIN}\trefs/tags/{name}\n")

    def live(release, handbook=MAIN):
        (fake / "version.json").write_text(json.dumps({"handbook": handbook, "release": release}))

    run.tag, run.live, run.state, run.fake = tag, live, state, fake
    return run


def test_a_new_main_makes_a_patch_release_and_the_next_run_skips(hourly):
    p, calls, rows = hourly(release="v0.1.12")
    assert p.returncode == 0, p.stdout + p.stderr
    assert calls == ["--release patch"]
    assert (hourly.state / "hourly.last").read_text().split() == [MAIN, PIN, "v0.1.12"]
    assert rows[-1].split("\t")[2:4] == ["v0.1.12", "2/54"] and rows[-1].endswith("\tok")
    hourly.tag("v0.1.12")
    p, calls, rows = hourly()
    assert calls == ["--release patch"]             # no second publish
    assert rows[-1].endswith("skip: no change")


def test_too_many_worker_requests_deploy_the_site_with_no_packs_and_a_new_day_packs_again(hourly):
    today = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d")
    p, calls, rows = hourly(release="v0.1.12")
    assert (hourly.state / "hourly.pack").read_text().split()[:2] == ["on", today]
    (hourly.state / "hourly" / "agent" / "pyproject.toml").write_text("")
    hourly.tag("v0.1.12")
    p, calls, rows = hourly(requests="40000")
    assert len(calls) == 1 and rows[-1].endswith("skip: no change, 40000 Worker requests today")
    p, calls, rows = hourly(requests="75001")
    assert p.returncode == 0, p.stdout + p.stderr
    assert calls[-1] == f"--release v0.1.12 --no-books --ref {MAIN} MHB_PACK=0"
    off = f"75001 Worker requests on {today}, over 75000"
    assert (hourly.state / "hourly.pack").read_text().strip() == f"off {today} off: {off}"
    assert rows[-1].endswith(f"ok: the site of v0.1.12 deployed and verified (packs off: {off})")
    p, calls, rows = hourly(requests="90000")
    assert len(calls) == 2 and "skip: no change" in rows[-1]
    p, calls, rows = hourly(requests="12")             # the same UTC day: the packs stay off
    assert len(calls) == 2 and rows[-1].endswith("skip: no change, 12 Worker requests today")
    (hourly.state / "hourly.pack").write_text(f"off 2026-01-01 off: {off}\n")     # the next UTC day
    p, calls, rows = hourly(requests="12")
    assert calls[-1] == f"--release v0.1.12 --no-books --ref {MAIN}" and len(calls) == 3
    assert (hourly.state / "hourly.pack").read_text().split()[:2] == ["on", today]
    assert rows[-1].endswith(f"(packs on: a new UTC day ({today}), 12 Worker requests at the start)")
    p, calls, rows = hourly(requests="unknown")
    assert len(calls) == 3 and rows[-1].endswith("skip: no change")


def test_a_release_reads_the_worker_requests_at_its_start(hourly):
    today = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%d")
    hourly(release="v0.1.12")
    (hourly.state / "hourly" / "agent" / "pyproject.toml").write_text("")
    p, calls, rows = hourly("--force", release="v0.1.13", requests="80000")
    assert calls[-1] == "--release patch MHB_PACK=0"
    assert rows[-1].endswith(f"\tok (packs off: 80000 Worker requests on {today}, over 75000)")
    (hourly.state / "hourly.pack").write_text("off: 81000 Worker requests today\n")     # an older file, no day
    p, calls, rows = hourly("--force", release="v0.1.14", requests="30")
    assert calls[-1] == "--release patch"
    assert "\tok (packs on: a new UTC day" in rows[-1]
    assert (hourly.state / "hourly.pack").read_text().startswith(f"on {today} on")


def test_a_tag_on_main_that_the_site_serves_is_recorded_and_not_built(hourly):
    hourly.tag("v0.1.11")
    hourly.live("v0.1.11")
    p, calls, rows = hourly()
    assert p.returncode == 0 and calls == []
    assert (hourly.state / "hourly.last").read_text().split() == [MAIN, PIN, "v0.1.11"]
    assert "already live" in rows[-1]


def test_a_failed_deploy_is_resumed_without_a_new_tag(hourly):
    (hourly.fake / "issue").write_text("")
    p, calls, rows = hourly(rc=6, release="v0.1.12", error="wrangler deploy failed")
    assert p.returncode == 6
    assert calls == ["--release patch"]             # no run of the site alone: the tag is made
    assert not (hourly.state / "hourly.last").exists()
    assert "the next run deploys and verifies v0.1.12 without a new tag" in rows[-1]
    assert "issue create" in (hourly.fake / "gh.log").read_text()
    hourly.tag("v0.1.12")
    hourly.live("v0.1.11", handbook="b" * 40)        # the site still serves the release before
    (hourly.fake / "issue").write_text("77")
    p, calls, rows = hourly(release="v0.1.12")
    assert p.returncode == 0, p.stdout + p.stderr
    assert calls[-1] == f"--release v0.1.12 --no-books --ref {MAIN}"
    assert (hourly.state / "hourly.last").read_text().split() == [MAIN, PIN, "v0.1.12"]
    assert "issue close 77" in (hourly.fake / "gh.log").read_text()


def test_a_site_near_the_file_limit_opens_an_issue_and_a_smaller_one_closes_it(hourly):
    (hourly.fake / "issue").write_text("")
    p, calls, rows = hourly(release="v0.1.12", assets=18500)
    assert p.returncode == 0
    log = (hourly.fake / "gh.log").read_text()
    assert "issue create" in log and "Site near the Cloudflare file limit" in log and "18500 static files" in log
    assert "over 18000" in (next(hourly.state.glob("logs/hourly-*.log"))).read_text()
    (hourly.fake / "issue").write_text("12")
    p, calls, rows = hourly("--force", release="v0.1.13", assets=17000)
    assert "issue close 12 --repo tamnd/math3-handbook --comment The site has 17000 static files, under 18000." in (
        hourly.fake / "gh.log").read_text()


def test_a_fault_before_the_tag_runs_the_site_alone(hourly):
    p, calls, rows = hourly(rc=1, error="a book does not build")
    assert p.returncode == 1
    assert calls == ["--release patch", "--no-books"]
    assert "site alone: failed (1)" in rows[-1]


def test_a_fault_of_the_check_runs_nothing_more(hourly):
    p, calls, rows = hourly(rc=1, error="mhb check gives 1 fault")
    assert calls == ["--release patch"]


def test_two_failed_runs_in_a_row_on_one_commit_give_an_alert(hourly):
    """The runs of 2026-12-19: each run failed on the same commit for 19 hours, and only a row of status.tsv and a
    comment on the issue said so. From the second failed run on one commit, a row "alert" and a notification."""
    note = hourly.fake / "notify.log"
    p, calls, rows = hourly(rc=1, error="mhb check gives 1 fault")
    assert rows[-1].split("\t")[5].startswith("fail (1)") and not note.exists()
    p, calls, rows = hourly(rc=1, error="mhb check gives 1 fault")
    assert p.returncode == 1
    assert rows[-2].split("\t")[5].startswith("fail (1)")
    assert rows[-1].split("\t")[5] == f"alert: 2 failed runs in a row on {MAIN[:12]}: mhb check gives 1 fault"
    assert note.read_text() == (f"Math 3.0: hourly release failing|2 failed runs in a row on {MAIN[:12]}: "
                                "mhb check gives 1 fault\n")
    assert "This is failed run 2 in a row on this commit" in (hourly.fake / "gh.log").read_text()
    p, calls, rows = hourly(rc=1, error="mhb check gives 1 fault")
    assert rows[-1].split("\t")[5].startswith("alert: 3 failed runs in a row")
    assert len(note.read_text().splitlines()) == 2
    with open(hourly.state / "status.tsv", "a") as f:        # a run that went to the end breaks the row
        f.write(f"2026-12-19 01:00:00\t{MAIN[:12]}\tv0.1.12\t-\t1.0\tok\n")
    p, calls, rows = hourly(rc=1, error="mhb check gives 1 fault")
    assert rows[-1].split("\t")[5].startswith("fail (1)") and len(note.read_text().splitlines()) == 2


def test_failed_runs_on_two_commits_give_no_alert(hourly):
    with open(hourly.state / "status.tsv", "w") as f:
        f.write("time\tcommit\tversion\tbooks\tminutes\tresult\n")
        f.write(f"2026-12-19 01:00:00\t{'b' * 12}\t-\t-\t1.0\tfail (1): mhb check gives 1 fault\n")
    p, calls, rows = hourly(rc=1, error="mhb check gives 1 fault")
    assert rows[-1].split("\t")[5].startswith("fail (1)") and not (hourly.fake / "notify.log").exists()


def test_force_makes_a_release_on_a_main_that_is_done(hourly):
    hourly(release="v0.1.12")
    hourly.tag("v0.1.12")
    p, calls, rows = hourly("--force", release="v0.1.13")
    assert calls == ["--release patch", "--release patch"]
    assert (hourly.state / "hourly.last").read_text().split()[2] == "v0.1.13"


def test_a_dry_run_says_the_plan_and_does_nothing(hourly):
    hourly.tag("v0.1.11")
    p, calls, rows = hourly("--dry-run")
    assert p.returncode == 0
    assert f"would run publish.sh --release v0.1.11 --no-books --ref {MAIN}" in p.stdout
    assert calls == [] and rows == []
    assert not (hourly.state / "hourly.last").exists()
    assert not (hourly.fake / "gh.log").read_text().count("issue")


def test_a_low_disk_skips_the_run_with_an_issue_and_a_run_with_space_closes_it(hourly):
    p, calls, rows = hourly(release="v0.1.12", free_gb="100000000")
    assert p.returncode == 0 and calls == []
    assert "skip: low disk (" in rows[-1] and "under 100000000 GB)" in rows[-1]
    assert not (hourly.state / "hourly.last").exists()
    log = (hourly.fake / "gh.log").read_text()
    assert "issue create" in log and "Hourly release low disk" in log
    (hourly.fake / "disk_issue").write_text("31")
    p, calls, rows = hourly(release="v0.1.12", free_gb="100000000")
    assert calls == [] and "issue comment 31" in (hourly.fake / "gh.log").read_text()
    p, calls, rows = hourly(release="v0.1.12")
    assert p.returncode == 0 and calls == ["--release patch"] and rows[-1].endswith("\tok")
    assert "issue close 31" in (hourly.fake / "gh.log").read_text()
    p, calls, rows = hourly("--dry-run", "--force", free_gb="100000000")
    assert "skip: low disk" in p.stdout and len(calls) == 1
