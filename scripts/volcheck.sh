#!/bin/bash
# The full `mhb check` of one volume at a pushed branch or commit of math3-handbook, on a shared check host.
# It waits for a slot, takes a checkout of a small pool (all from one shared bare clone), writes a log for each
# language, and gives the checkout back. A checkout stays on the disk for the next check, which then writes only the
# files that differ. Each result line also goes to $MATH3_ROOT/chk/logs/results.txt.
usage() {
  cat <<'EOF'
Usage: scripts/volcheck.sh REF VOLUME [en|vi|both] [TIMEOUT_SECONDS]

  REF      a branch, a tag or a commit of math3-handbook that GitHub has (a fetch takes it)
  VOLUME   the code of the volume, as C9
  en|vi|both   the languages to check (default both); vi runs `mhb check --lang vi`
  TIMEOUT_SECONDS   the limit for each language (default 5400)

Each run writes a line "RESULT REF SHA VOLUME LANG rc=N HH:MM" to the log, to chk/logs/results.txt and to
stdout. It writes this line also when the run stops early: no slot, too little disk, a failed fetch, the
timeout (rc=124), a TERM or INT (rc=143 or 130, with the word "stopped"). A lost ssh connection does not stop
the run. Only a KILL signal leaves no line.

The check is the full `mhb check`, as in the CI of the handbook, with the dry run of the web reader (P001 and
P003 on its pages). That dry run needs pandoc on PATH: with no pandoc the check does not start (rc=3), because
mhb would leave P001 out. A dry run that passed keeps its key in MHB_WEB_DIR, so a later check of the volume, in
any checkout and with any mhb that makes the same pages, runs the reader again only when the volume changed.

Exit 0 only when every language passed, 75 when there is no slot or too little disk, 2 when the fetch or the
checkout failed, 3 when pandoc is missing.

It needs bash, git, flock, timeout and pandoc, as on a Linux host.

Environment:
  MATH3_ROOT   the work folder (default $HOME/math3): chk/hb.git, chk/pool/, chk/wt/ and chk/logs/ go there
  MHB          the mhb to run (default: mhb on PATH)
  MHBSLOT      the slot command that runs its arguments in a shared slot (default: mhbslot when it is on
               PATH, else none); MHBSLOTS is passed to it (default 4)
  MHB_CHECK_JOBS the processes of one check (default 2 here: the slots already run checks side by side, and
               the default of mhb, the cores less two, is for a computer with no other work)
  MHB_WEB_DIR  the keys of the dry runs of the reader that passed (default $MATH3_ROOT/chk/web), shared by all
               the checks; the key holds the mhb code and the pandoc version that make the pages
  MHB_CHECK_DIR the store of the checks (default $MATH3_ROOT/chk/check), shared by all the checks: the results
               by key, the style of each file and the formulas that KaTeX passed (each is written whole, KaTeX
               under a lock), so a check does not start with a cold store
  MHB_PANDOC   need (the default here): with no pandoc on PATH, the dry run of the reader (P001) cannot run, and
               that is a fault of the check, as in mhb release; empty gives one line "P001 skipped" instead
  MIN_FREE_GB  the free disk that a check needs before it starts (default 6; a checkout is about 1 GB, and
               the pool keeps one for each check that ran at the same time)
  HANDBOOK_URL the repository (default https://github.com/tamnd/math3-handbook.git)
EOF
}
case "${1:-}" in -h|--help|"") usage; [ -n "${1:-}" ]; exit $?;; esac
set -u
ref=${1:?ref}; vol=${2:?volume}; lang=${3:-both}; lim=${4:-5400}
R=${MATH3_ROOT:-$HOME/math3}; G=$R/chk/hb.git; mkdir -p "$R/chk/logs" "$R/chk/wt" "$R/chk/pool"
MHB=${MHB:-mhb}; URL=${HANDBOOK_URL:-https://github.com/tamnd/math3-handbook.git}
export MHBSLOTS=${MHBSLOTS:-4}
export MHB_CHECK_JOBS=${MHB_CHECK_JOBS:-2}
export MHB_PANDOC=${MHB_PANDOC:-need}
# The dry run of the web reader (P001) keeps the keys of the pages that passed here, for all later checks.
export MHB_WEB_DIR=${MHB_WEB_DIR:-$R/chk/web}; mkdir -p "$MHB_WEB_DIR"
# The store of the checks (results, the style of each file, the formulas that KaTeX passed) is shared too: each run
# has its own XDG_CACHE_HOME, which goes at its end, and a cold store makes the style check of all files again.
export MHB_CHECK_DIR=${MHB_CHECK_DIR:-$R/chk/check}; mkdir -p "$MHB_CHECK_DIR"

# stdout is often an ssh connection that can go away. Then a write to it must not stop the run.
trap '' HUP PIPE
sha=-; log=""; cur=""; pid=""; W=""; C=""; start=""
say() { printf '%s\n' "$*" 2>/dev/null; }
# The RESULT line goes to the files first and to stdout last, so a closed stdout cannot lose it.
result() {
  local line
  line="RESULT $ref $sha $vol $1 rc=$2 $(date +%H:%M)${3:+ $3}"
  [ -n "$log" ] && printf '%s\n' "$line" >> "$log"
  printf '%s\n' "$line" >> "$R/chk/logs/results.txt"
  say "$line"; cur=""
}
# Runs a command as a child and waits for it: bash runs a TERM or INT trap only after a foreground child
# ends, but it runs it at once during `wait`.
sub() { "$@" & pid=$!; wait "$pid"; local rc=$?; pid=""; return "$rc"; }
# shellcheck disable=SC2329 # finish is the EXIT trap
finish() {
  local rc=$?
  [ -n "$pid" ] && { kill -TERM "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; }
  [ -n "$cur" ] && result "$cur" "$rc" stopped
  if [ -n "$start" ] && [ -e "$start" ]; then rm -f "$start"; result "$lang" "$rc" "not started"; fi
  # The checkout stays in the pool. Its lock (fd 8) goes with this process.
  if [ -n "$C" ]; then cd / && rm -rf "$C"; fi
  exit "$rc"
}
trap finish EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

# No pandoc, no dry run of the reader: stop before the slot, as the check would not be the check of the CI.
if [ "$MHB_PANDOC" = need ] && ! command -v pandoc > /dev/null; then
  result "$lang" 3 "no pandoc on PATH, not started"; exit 3
fi
# The slot comes first: a check that waits holds no checkout.
if [ -z "${VOLCHECK_IN_SLOT:-}" ]; then
  slot=${MHBSLOT-$(command -v mhbslot)}
  if [ -n "$slot" ]; then
    # The check in the slot removes this file when it starts. If the file is still there, no check ran.
    start=$R/chk/wt/.start-$$; : > "$start"; export VOLCHECK_IN_SLOT=$start
    sub "$slot" "$0" "$ref" "$vol" "$lang" "$lim"; exit $?
  fi
else
  rm -f "$VOLCHECK_IN_SLOT"
fi
free=$(df -k "$R" | awk 'NR==2{print int($4/1048576)}')
[ "$free" -ge "${MIN_FREE_GB:-6}" ] || { result "$lang" 75 "only ${free} GB free, not started"; exit 75; }
# One fetch at a time into the shared bare clone (blobs come when a checkout needs them).
exec 9>"$R/chk/git.lock"; sub flock 9
if [ ! -d "$G" ]; then
  sub git clone -q --bare --filter=blob:none "$URL" "$G" || { result "$lang" 2 "clone failed"; exit 2; }
fi
git -C "$G" config gc.auto 0; git -C "$G" config maintenance.auto false
sub git -C "$G" fetch -q origin "+$ref" || { result "$lang" 2 "fetch failed"; exit 2; }
sha=$(git -C "$G" rev-parse FETCH_HEAD); id=$vol-${sha:0:9}-$$; C=$R/chk/wt/$id.cache
# The first free checkout of the pool. Its lock is held to the end of the run.
n=1
while :; do
  exec 8>"$R/chk/pool/$n.lock"
  flock -n 8 && break
  n=$((n + 1))
done
W=$R/chk/pool/hb-$n
# Brings the checkout to the commit: git writes only the files that differ. A run that was killed can leave the
# index locked; nobody else works in this checkout, so the lock is old.
reuse() {
  local d
  [ -e "$W/.git" ] && d=$(git -C "$W" rev-parse --absolute-git-dir 2>/dev/null) || return 1
  rm -f "$d/index.lock"
  sub git -C "$W" checkout -q --force --detach "$sha" && sub git -C "$W" clean -qffdx &&
    [ "$(git -C "$W" rev-parse HEAD)" = "$sha" ] && [ -z "$(git -C "$W" status --porcelain)" ]
}
if ! reuse; then
  rm -rf "$W"; git -C "$G" worktree prune
  sub git -C "$G" worktree add -q --detach "$W" "$sha" || { result "$lang" 2 "checkout failed"; exit 2; }
fi
flock -u 9; exec 9>&-
cd "$W" || { result "$lang" 2 "checkout failed"; exit 2; }
bad=0
[ "$lang" = both ] && lang="en vi"
for l in $lang; do
  log=$R/chk/logs/$id-$l.log; x=""; [ "$l" = vi ] && x="--lang vi"
  say "log: $log"; cur=$l
  # shellcheck disable=SC2086
  sub env XDG_CACHE_HOME="$C" timeout "$lim" "$MHB" check --root . --volume "$vol" $x > "$log" 2>&1
  rc=$?
  tail -4 "$log" 2>/dev/null; result "$l" "$rc"
  [ "$rc" = 0 ] || bad=1
done
exit $bad
