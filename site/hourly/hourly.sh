#!/usr/bin/env bash
# The hourly release of Math 3.0: launchd starts this script every hour (install.sh). It makes a patch release of
# handbook main and deploys the site with `mhb publish`, with the math3-agent that the EDITION of that commit pins.
#
#   bash hourly.sh              what launchd runs
#   bash hourly.sh --force      a new patch release even when nothing changed
#   bash hourly.sh --dry-run    say what the run would do, and do nothing (no publish, no issue, no status row)
#
# - One run at a time: <state>/hourly.lock (a lock of a process that has ended is stale and is broken).
# - Done: <state>/hourly.last keeps "<main> <pin> <tag>" of the last run that went to the end: the release is
#   published, the site is deployed and the verify step found the new build in /version.json. A run on that same
#   main (and so the same pin of the agent in its EDITION) writes "skip" to status.tsv and stops in a few seconds.
# - Resume: when a release tag is on main but no run went to the end with it (the deploy or the verify failed), the
#   run makes no new tag. When the live /version.json already gives that main and that tag, it only records that.
#   Else it runs `publish --release <tag> --no-books --ref <main>`: the site of that release, the deploy, the verify.
# - Else a patch release: `publish --release patch`.
# - The build: on this computer, or with MHB_HOURLY_REMOTE="server1" (hosts with spaces between them) on the first
#   of those hosts that answers and has 5 GB free, with `mhb publish --remote` (the secrets stay here). server2,
#   server3 and server4 have too little free disk for the stores of books and figures.
# - The faults: B001 and B002 (page budgets) ship as warnings (mhb publish). Any other fault stops the release.
#   When the release was made but a later step failed, the next run resumes as above. When the fault came before
#   the release and is not one of mhb check, a run of the site alone follows, which deploys if its own checks pass.
#   A failed run writes its reason to status.tsv and opens (or adds to) one issue "Hourly release failing" in
#   math3-handbook; the next run that goes to the end closes it. From the second failed run in a row on the same
#   commit of main, each failed run also writes a row "alert: <n> failed runs in a row on <commit>: <reason>" and
#   puts a notification on the screen (macOS, or the command $MHB_HOURLY_NOTIFY <title> <text>).
# - The Worker: the pages of a chapter are in one pack, and each request for one of them runs Worker code, which
#   Workers Free allows 100,000 times a day (from 00:00 UTC) for all the Workers of the account together. Each run
#   reads the Worker requests of the account today at its start, and mhb publish reads them again just before the
#   deploy. Over MHB_WORKER_MAX (75000), the deploy has each page as a file of its own (MHB_PACK=0, no Worker code).
#   When verify meets a 429 or the 1027 page of Cloudflare (the limit), mhb publish deploys again at once with no
#   packs, and status.tsv gives "(packs off: 1027)". A run with nothing new deploys the site of the last
#   release with MHB_PACK=0 when packs are live and the count is over MHB_WORKER_MAX, and with packs again when no
#   packs are live and a new UTC day began since they went off. status.tsv gives each switch ("packs off: ..." and
#   "packs on: ..."). <state>/hourly.pack keeps the choice of the last deploy: "on|off <UTC day> <reason>".
# - The disk: with less than MHB_HOURLY_MIN_FREE_GB (6) GB free on /System/Volumes/Data, the run builds nothing,
#   writes "skip: low disk" and opens (or adds to) one issue "Hourly release low disk"; a run with space closes it.
# - The size: when the site has more than MHB_HOURLY_ASSET_WARN (18000) static files, the run opens (or adds to)
#   one issue "Site near the Cloudflare file limit" (Workers Free deploys at most 20,000); a run under it closes it.
#   Over MHB_ASSET_MAX (19500) static files, mhb publish does not deploy, and the run fails with that reason.
#
# The state folder is $MHB_PUBLISH_DIR, else ~/.cache/mhb/publish: logs/hourly-<time>.log, status.tsv (time,
# handbook commit, version, books, minutes, result), hourly.last and the clone of the agent hourly/agent.
# Settings may come from <state>/hourly.env (MHB_HOURLY_REMOTE, MHB_HOURLY_REPO, MHB_HOURLY_URL). No secret goes
# into a log.
set -uo pipefail

state="${MHB_PUBLISH_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/mhb/publish}"
mkdir -p "$state/logs" "$state/hourly"
# shellcheck disable=SC1091
[[ -f "$state/hourly.env" ]] && . "$state/hourly.env"
repo="${MHB_HOURLY_REPO:-tamnd/math3-handbook}"
agent_git="${MHB_HOURLY_AGENT_GIT:-https://github.com/tamnd/math3-agent}"
url="${MHB_HOURLY_URL:-https://math3.tamnd.com}"
force="" dry=""
for a in "$@"; do
  case "$a" in
    --force) force=1 ;;
    --dry-run) dry=1 ;;
    *) echo "hourly: unknown option $a (--force, --dry-run)" >&2; exit 2 ;;
  esac
done
stamp="$(date +%Y%m%d-%H%M%S)"
log="$state/logs/hourly-$stamp.log"
status="$state/status.tsv"
started=$(date +%s)
[[ -z "$dry" ]] && exec >>"$log" 2>&1
echo "hourly: start $(date '+%F %T')${dry:+ (dry run)}"

[[ -f "$status" ]] || printf 'time\tcommit\tversion\tbooks\tminutes\tresult\n' >"$status"
row() {   # commit version books result
  [[ -n "$dry" ]] && return 0
  local mins
  mins=$(awk -v s="$started" -v e="$(date +%s)" 'BEGIN { printf "%.1f", (e - s) / 60 }')
  printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$(date '+%F %T')" "${1:0:12}" "$2" "$3" "$mins" "$4" | tr -d '\r' >>"$status"
}

# A notice on the screen of the publishing computer: $MHB_HOURLY_NOTIFY <title> <text> when it is set, else the
# notification of macOS (osascript; none on other systems). The words go as arguments, never as AppleScript.
notify() {
  [[ -n "$dry" ]] && return 0
  if [[ -n "${MHB_HOURLY_NOTIFY:-}" ]]; then
    "$MHB_HOURLY_NOTIFY" "$1" "${2:0:240}" || true
  elif command -v osascript >/dev/null; then
    osascript -e 'on run argv' -e 'display notification (item 2 of argv) with title (item 1 of argv)' \
      -e 'end run' "$1" "${2:0:240}" >/dev/null 2>&1 || true
  fi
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
done_line="$(cat "$state/hourly.last" 2>/dev/null || true)"
ag="$state/hourly/agent"
switch=""

# The Worker requests of today (UTC), at the start of each run. hourly.pack: "on|off <UTC day> <reason>" of the
# last deploy (an older file has "on" or "off: <reason>" only).
today="$(date -u +%F)"
most="${MHB_WORKER_MAX:-75000}"
pack_line="$(head -1 "$state/hourly.pack" 2>/dev/null || true)"
packs="${pack_line%%[ :]*}"
pack_day="$(awk '{ print $2 }' <<<"$pack_line")"
[[ "$pack_day" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || pack_day=""
requests=""
if [[ -f "$ag/pyproject.toml" ]]; then
  requests="$(uv run --quiet --locked --project "$ag" mhb publish --worker-requests 2>/dev/null || true)"
fi
[[ "$requests" =~ ^[0-9]+$ ]] || requests=""
echo "hourly: Worker requests of the account today ($today UTC): ${requests:-unknown}; packs ${packs:-unknown}${pack_day:+ since $pack_day}"
forced=""
if [[ -n "$requests" && "$requests" -gt "$most" ]]; then
  forced="$requests Worker requests on $today, over $most"
  export MHB_PACK=0
  echo "hourly: the Workers of the account ran $requests requests today, over $most; this run deploys with no packs"
fi
if [[ -z "$force" && "$done_line" == "$main $pin"* ]]; then
  if [[ -n "$forced" && "$packs" == on ]]; then
    switch=off
  elif [[ -z "$forced" && -n "$requests" && "$packs" == off && "$pack_day" != "$today" && "${MHB_PACK:-1}" != 0 ]]; then
    switch=on
    echo "hourly: a new UTC day ($today) since the packs went off${pack_day:+ on $pack_day}; the site again with packs"
  else
    echo "hourly: the last run went to the end on ${main:0:12} (${done_line##* }); nothing to do"
    row "$main" "${released:--}" "-" "skip: no change${requests:+, $requests Worker requests today}"
    exit 0
  fi
fi

live_is() {   # main tag: does the live /version.json give this commit and this release?
  curl -fsS --max-time 30 "$url/version.json" 2>/dev/null | python3 -c 'import json,sys
d=json.load(sys.stdin)
sys.exit(0 if d.get("handbook") == sys.argv[1] and d.get("release") == sys.argv[2] else 1)' "$1" "$2" 2>/dev/null
}
finish() {    # tag books note: a run that went to the end
  [[ -n "$dry" ]] && return 0
  echo "$main $pin $1" >"$state/hourly.last"
  row "$main" "$1" "$2" "$3"
  local num
  num="$(gh issue list --repo "$repo" --state open --search 'in:title "Hourly release failing"' --json number --jq '.[0].number' 2>/dev/null)"
  if [[ -n "$num" ]]; then
    gh issue close "$num" --repo "$repo" --comment "The hourly release works again: $1 from ${main:0:12}." >/dev/null
  fi
}

mode=release
if [[ -n "$switch" ]]; then
  mode=resume
elif [[ -z "$force" && -n "$released" ]]; then
  if live_is "$main" "$released"; then
    echo "hourly: $released is on main ${main:0:12} and $url serves it; recorded as done"
    finish "$released" "-" "ok: $released already live"
    exit 0
  fi
  mode=resume
  echo "hourly: $released is on main ${main:0:12}, but no run deployed and verified it; the site of $released only"
fi
if [[ "$mode" == resume && -z "$released" ]]; then
  args=(--no-books --ref "$main")
elif [[ "$mode" == resume ]]; then
  args=(--release "$released" --no-books --ref "$main")
else
  args=(--release patch)
fi

# The disk: a build needs space for the books, the figures and the site. With less than MHB_HOURLY_MIN_FREE_GB
# (default 6) GB free on MHB_HOURLY_DISK (default /System/Volumes/Data, else the state folder), the run builds
# nothing, writes "skip: low disk" and opens (or adds to) one issue "Hourly release low disk"; a run with enough
# space closes it.
disk="${MHB_HOURLY_DISK:-/System/Volumes/Data}"
[[ -d "$disk" ]] || disk="$state"
need="${MHB_HOURLY_MIN_FREE_GB:-6}"
free_kb="$(df -Pk "$disk" 2>/dev/null | awk 'NR==2 { print $4 }')"
disk_title="Hourly release low disk"
if [[ "$free_kb" =~ ^[0-9]+$ ]]; then
  free_gb=$(awk -v k="$free_kb" 'BEGIN { printf "%.1f", k / 1048576 }')
  if [[ -z "$dry" ]]; then
    dnum="$(gh issue list --repo "$repo" --state open --search "in:title \"$disk_title\"" --json number --jq '.[0].number' 2>/dev/null)"
  else
    dnum=""
  fi
  if [[ "$free_kb" -lt $((need * 1048576)) ]]; then
    echo "hourly: skip: low disk: $free_gb GB free on $disk, under $need GB"
    if [[ -n "$dry" ]]; then exit 0; fi
    row "$main" "${released:--}" "-" "skip: low disk ($free_gb GB free on $disk, under $need GB)"
    dbody="The hourly release of $(date '+%F %T') on ${main:0:12} did not build: $free_gb GB free on $disk of the publishing computer, under $need GB. Free some space; the next run with enough space builds and closes this issue."
    if [[ -n "$dnum" ]]; then
      gh issue comment "$dnum" --repo "$repo" --body "$dbody" >/dev/null
    else
      gh issue create --repo "$repo" --title "$disk_title" --label kind/tool --body "$dbody" >/dev/null ||
        gh issue create --repo "$repo" --title "$disk_title" --body "$dbody" >/dev/null
    fi
    exit 0
  elif [[ -n "$dnum" ]]; then
    gh issue close "$dnum" --repo "$repo" --comment "$free_gb GB free on $disk again; the hourly release builds." >/dev/null
  fi
fi
if [[ -n "$dry" ]]; then
  echo "hourly: dry run: would run publish.sh ${args[*]} with math3-agent $pin"
  exit 0
fi

# The agent of the pin, in a clone of its own.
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

records() { [[ -f "$state/history.jsonl" ]] && wc -l <"$state/history.jsonl" | tr -d ' ' || echo 0; }
last_record() {   # the field of the last line of history.jsonl, when this run wrote one
  [[ "$(records)" -gt "$before" ]] || return 0
  python3 -c 'import json,sys
lines=open(sys.argv[1]).read().splitlines()
r=json.loads(lines[-1]) if lines else {}
v=r.get(sys.argv[2], "")
print(v if isinstance(v, str) else json.dumps(v))' "$state/history.jsonl" "$1" 2>/dev/null
}

before="$(records)"
rc=0
bash "$ag/site/publish.sh" "${args[@]}" ${remote[@]+"${remote[@]}"} || rc=$?
if [[ $rc -eq 3 ]]; then
  row "$main" "-" "-" "skip: another publish holds the lock"
  exit 0
fi
version="$(last_record release)"
switched=""
if [[ $rc -eq 0 ]]; then
  record="$(last_record pack)"
  if [[ -n "$record" ]]; then
    now="${record%%[ :]*}"
    day="$(last_record pack_day)"
    [[ -n "$forced" ]] && day="$today"      # the day of the count that turned the packs off
    [[ "$day" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]] || day="$(date -u +%F)"
    if [[ "$now" == off && -n "$forced" ]]; then record="off: $forced"; fi
    echo "$now $day $record" >"$state/hourly.pack"
    if [[ -n "$packs" && "$now" != "$packs" ]]; then
      if [[ "$now" == off ]]; then
        switched="packs off: ${record#off: }"
      else
        switched="packs on: a new UTC day ($day)${requests:+, $requests Worker requests at the start}"
      fi
      echo "hourly: $switched"
    fi
  fi
fi
books="$(last_record cache | sed -n 's/^books: \([0-9]*\) rebuilt, \([0-9]*\) reused.*/\1\/\2/p')"

# The static files of the site against the limit of Cloudflare Workers Free (20,000 in a deploy): over
# MHB_HOURLY_ASSET_WARN (default 18000) the run opens (or adds to) one issue "Site near the Cloudflare file limit";
# a run under it closes the issue.
assets="$(last_record assets)"
limit_title="Site near the Cloudflare file limit"
if [[ "$assets" =~ ^[0-9]+$ ]]; then
  warn="${MHB_HOURLY_ASSET_WARN:-18000}"
  lnum="$(gh issue list --repo "$repo" --state open --search "in:title \"$limit_title\"" --json number --jq '.[0].number' 2>/dev/null)"
  if [[ "$assets" -gt "$warn" ]]; then
    echo "hourly: warning: the site has $assets static files, over $warn; Cloudflare Workers Free deploys at most 20000"
    lbody="The site of $(date '+%F %T') on ${main:0:12} has $assets static files, over $warn. Cloudflare Workers Free deploys at most 20,000 files in a version of the Worker, and a deploy over that fails. Make the site smaller, or move to Workers Paid (100,000). The next run under $warn closes this issue."
    if [[ -n "$lnum" ]]; then
      gh issue comment "$lnum" --repo "$repo" --body "$lbody" >/dev/null
    else
      gh issue create --repo "$repo" --title "$limit_title" --label kind/tool --body "$lbody" >/dev/null ||
        gh issue create --repo "$repo" --title "$limit_title" --body "$lbody" >/dev/null
    fi
  elif [[ -n "$lnum" ]]; then
    gh issue close "$lnum" --repo "$repo" --comment "The site has $assets static files, under $warn." >/dev/null
  fi
fi
if [[ $rc -eq 0 ]]; then
  if [[ "$mode" == resume ]]; then
    finish "$released" "-" "ok: the site of $released deployed and verified${switched:+ ($switched)}"
  else
    finish "${version:--}" "${books:--}" "ok${switched:+ ($switched)}"
  fi
  exit 0
fi

error="$(last_record error)"
result="fail ($rc): ${error:-see $log}"
if [[ "$mode" == release && -z "$version" && "$error" != "mhb check gives"* ]]; then
  echo "hourly: the release failed ($rc) before a tag; the site alone, which deploys if its own checks pass"
  src=0
  bash "$ag/site/publish.sh" --no-books ${remote[@]+"${remote[@]}"} || src=$?
  result="$result; site alone: $([[ $src -eq 0 ]] && echo deployed || echo "failed ($src)")"
elif [[ -n "$version" || "$mode" == resume ]]; then
  result="$result; the next run deploys and verifies ${version:-$released} without a new tag"
fi
row "$main" "${version:-${released:--}}" "${books:--}" "$result"
# The failed runs in a row on this same commit, this one too (a row of "skip" or "alert" is not a run that built).
fails="$(awk -F'\t' -v c="${main:0:12}" 'NR > 1 { k[++n] = $2; r[n] = $6 }
  END { m = 0; for (i = n; i > 0; i--) { if (r[i] ~ /^(skip|alert)/) continue; if (k[i] == c && r[i] ~ /^fail/) m++; else break }; print m }' "$status")"
again=""
if (( fails >= 2 )); then
  alert="$fails failed runs in a row on ${main:0:12}: ${error:-see $log}"
  echo "hourly: alert: $alert"
  row "$main" "${version:-${released:--}}" "-" "alert: $alert"
  notify "Math 3.0: hourly release failing" "$fails failed runs in a row on ${main:0:12}: ${error:-see the log}"
  again=" This is failed run $fails in a row on this commit: a new commit on main must fix it."
fi
body="The hourly release of $(date '+%F %T') failed on ${main:0:12} (agent $pin) with exit $rc: ${error:-see the log}.$again The log is $log on the publishing computer. The next run that goes to the end closes this issue."
num="$(gh issue list --repo "$repo" --state open --search 'in:title "Hourly release failing"' --json number --jq '.[0].number' 2>/dev/null)"
if [[ -n "$num" ]]; then
  gh issue comment "$num" --repo "$repo" --body "$body" >/dev/null
else
  gh issue create --repo "$repo" --title "Hourly release failing" --label kind/tool --body "$body" >/dev/null ||
    gh issue create --repo "$repo" --title "Hourly release failing" --body "$body" >/dev/null
fi
exit "$rc"
