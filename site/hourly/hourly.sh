#!/usr/bin/env bash
# The hourly release of Math 3.0: launchd starts this script every hour (install.sh). It makes a patch release of
# handbook main and deploys the site with `mhb publish`, with the math3-agent that the EDITION of that commit pins.
#
#   bash hourly.sh            what launchd runs
#   bash hourly.sh --force    a release even when nothing changed
#
# - One run at a time: <state>/hourly.lock (a lock of a process that has ended is stale and is broken).
# - Skip: when handbook main is the commit of a release tag (and so the pin of the agent in its EDITION is the one of
#   that release), the run writes "skip" to status.tsv and stops in a few seconds.
# - The build: on this computer, or with MHB_HOURLY_REMOTE="server3 server4" on the first of those hosts that
#   answers and has 5 GB free, with `mhb publish --remote` (the secrets stay here).
# - The faults: B001 and B002 (page budgets) ship as warnings (mhb publish). Any other fault stops the release;
#   when the fault is not one of mhb check, a run of the site alone follows, which deploys if its own checks pass.
#   A failed run writes its reason to status.tsv and opens (or adds to) one issue "Hourly release failing" in
#   math3-handbook; the next run that releases closes it.
#
# The state folder is $MHB_PUBLISH_DIR, else ~/.cache/mhb/publish: logs/hourly-<time>.log, status.tsv (time,
# handbook commit, version, books, minutes, result), hourly.last and the clone of the agent hourly/agent.
# Settings may come from <state>/hourly.env (MHB_HOURLY_REMOTE, MHB_HOURLY_REPO). No secret goes into a log.
set -uo pipefail

state="${MHB_PUBLISH_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/mhb/publish}"
mkdir -p "$state/logs" "$state/hourly"
# shellcheck disable=SC1091
[[ -f "$state/hourly.env" ]] && . "$state/hourly.env"
repo="${MHB_HOURLY_REPO:-tamnd/math3-handbook}"
agent_git="${MHB_HOURLY_AGENT_GIT:-https://github.com/tamnd/math3-agent}"
force=""
[[ "${1:-}" == "--force" ]] && force=1
stamp="$(date +%Y%m%d-%H%M%S)"
log="$state/logs/hourly-$stamp.log"
status="$state/status.tsv"
started=$(date +%s)
exec >>"$log" 2>&1
echo "hourly: start $(date '+%F %T')"

[[ -f "$status" ]] || printf 'time\tcommit\tversion\tbooks\tminutes\tresult\n' >"$status"
row() {   # commit version books result
  local mins
  mins=$(awk -v s="$started" -v e="$(date +%s)" 'BEGIN { printf "%.1f", (e - s) / 60 }')
  printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$(date '+%F %T')" "${1:0:12}" "$2" "$3" "$mins" "$4" | tr -d '\r' >>"$status"
}

lock="$state/hourly.lock"
if ! mkdir "$lock" 2>/dev/null; then
  pid="$(cat "$lock/pid" 2>/dev/null || true)"
  if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
    echo "hourly: run $pid still holds $lock"
    row "-" "-" "-" "skip: the run $pid is still going"
    exit 0
  fi
  echo "hourly: the lock of $pid is stale; broken"
  rm -rf "$lock"
  mkdir "$lock"
fi
echo $$ >"$lock/pid"
trap 'rm -rf "$lock"' EXIT

main="$(git ls-remote "https://github.com/$repo" refs/heads/main | cut -f1)"
if [[ -z "$main" ]]; then
  echo "hourly: cannot read main of $repo"
  row "-" "-" "-" "fail: cannot read main of $repo"
  exit 4
fi
pin="$(gh api "repos/$repo/contents/EDITION?ref=$main" --jq .content 2>/dev/null | base64 -d 2>/dev/null |
  sed -n 's/^agent_version:[[:space:]]*\([^[:space:]#]*\).*/\1/p' | head -1)"
if [[ -z "$pin" ]]; then
  echo "hourly: EDITION at ${main:0:12} pins no agent_version"
  row "$main" "-" "-" "fail: no agent_version in EDITION"
  exit 4
fi
echo "hourly: handbook main ${main:0:12}, agent pin $pin"

released="$(git ls-remote --tags "https://github.com/$repo" 'refs/tags/v*' | awk -v m="$main" '$1 == m { print $2 }' |
  sed 's|refs/tags/||; s|\^{}||' | sort -V | tail -1)"
if [[ -z "$force" && -n "$released" ]]; then     # the pin is in EDITION, so the same main is the same pin
  echo "hourly: $released is already main (and so the pin $pin); nothing to do"
  row "$main" "$released" "-" "skip: no change"
  exit 0
fi

# The agent of the pin, in a clone of its own.
ag="$state/hourly/agent"
if [[ ! -d "$ag/.git" ]]; then git clone -q "$agent_git" "$ag" || { row "$main" "-" "-" "fail: clone of the agent"; exit 4; }; fi
if ! { git -C "$ag" fetch -q --tags --force origin && git -C "$ag" checkout -q --detach "$pin"; }; then
  row "$main" "-" "-" "fail: no tag $pin in math3-agent"
  exit 4
fi

remote=()
for host in ${MHB_HOURLY_REMOTE:-}; do
  free=$(ssh -o BatchMode=yes -o ConnectTimeout=10 "$host" "df -Pk ~ | awk 'NR==2 { print \$4 }'" 2>/dev/null || true)
  if [[ -n "$free" && "$free" -gt 5000000 ]]; then remote=(--remote "$host"); break; fi
  echo "hourly: $host does not answer or has less than 5 GB free; the next one"
done
echo "hourly: build on ${remote[1]:-this computer}"

last_record() {   # the field of the last line of history.jsonl
  python3 -c 'import json,sys
lines=open(sys.argv[1]).read().splitlines()
r=json.loads(lines[-1]) if lines else {}
v=r.get(sys.argv[2], "")
print(v if isinstance(v, str) else json.dumps(v))' "$state/history.jsonl" "$1" 2>/dev/null
}

rc=0
bash "$ag/site/publish.sh" --release patch ${remote[@]+"${remote[@]}"} || rc=$?
version="$(last_record release)"
books="$(last_record cache | sed -n 's/^books: \([0-9]*\) rebuilt, \([0-9]*\) reused.*/\1\/\2/p')"
if [[ $rc -eq 0 ]]; then
  echo "$main $pin" >"$state/hourly.last"
  row "$main" "${version:--}" "${books:--}" "ok"
  num="$(gh issue list --repo "$repo" --state open --search 'in:title "Hourly release failing"' --json number --jq '.[0].number' 2>/dev/null)"
  if [[ -n "$num" ]]; then
    gh issue close "$num" --repo "$repo" --comment "The hourly release works again: $version from ${main:0:12}." >/dev/null
  fi
  exit 0
fi

error="$(last_record error)"
if [[ $rc -eq 3 ]]; then
  row "$main" "-" "-" "skip: another publish holds the lock"
  exit 0
fi
result="fail ($rc): ${error:-see $log}"
if [[ "$error" != "mhb check gives"* ]]; then
  echo "hourly: the release failed ($rc); the site alone, which deploys if its own checks pass"
  src=0
  bash "$ag/site/publish.sh" --no-books ${remote[@]+"${remote[@]}"} || src=$?
  result="$result; site alone: $([[ $src -eq 0 ]] && echo deployed || echo "failed ($src)")"
fi
row "$main" "${version:--}" "${books:--}" "$result"
body="The hourly release of $(date '+%F %T') failed on ${main:0:12} (agent $pin) with exit $rc: ${error:-see the log}. The log is $log on the publishing computer. The next run that releases closes this issue."
num="$(gh issue list --repo "$repo" --state open --search 'in:title "Hourly release failing"' --json number --jq '.[0].number' 2>/dev/null)"
if [[ -n "$num" ]]; then
  gh issue comment "$num" --repo "$repo" --body "$body" >/dev/null
else
  gh issue create --repo "$repo" --title "Hourly release failing" --label kind/tool --body "$body" >/dev/null ||
    gh issue create --repo "$repo" --title "Hourly release failing" --body "$body" >/dev/null
fi
exit "$rc"
