#!/bin/bash
# The full `mhb check` of one volume at a pushed branch or commit of math3-handbook, on a shared check host.
# It waits for a slot, makes its own checkout from one shared bare clone, writes a log for each language, and
# removes the checkout again. Each result line also goes to $MATH3_ROOT/chk/logs/results.txt.
usage() {
  cat <<'EOF'
Usage: scripts/volcheck.sh REF VOLUME [en|vi|both] [TIMEOUT_SECONDS]

  REF      a branch, a tag or a commit of math3-handbook that GitHub has (a fetch takes it)
  VOLUME   the code of the volume, as C9
  en|vi|both   the languages to check (default both); vi runs `mhb check --lang vi`
  TIMEOUT_SECONDS   the limit for each language (default 5400)

Exit 0 only when every language passed, 75 when there is no slot or too little disk, 2 when the fetch or the
checkout failed. Read the log for the line "RESULT" before you trust a run under nohup.

It needs bash, git, flock and timeout, as on a Linux host.

Environment:
  MATH3_ROOT   the work folder (default $HOME/math3): chk/hb.git, chk/wt/ and chk/logs/ go there
  MHB          the mhb to run (default: mhb on PATH)
  MHBSLOT      the slot command that runs its arguments in a shared slot (default: mhbslot when it is on
               PATH, else none); MHBSLOTS is passed to it (default 4)
  MIN_FREE_GB  the free disk that a check needs before it starts (default 6; a checkout is about 1 GB)
  HANDBOOK_URL the repository (default https://github.com/tamnd/math3-handbook.git)
EOF
}
case "${1:-}" in -h|--help|"") usage; [ -n "${1:-}" ]; exit $?;; esac
set -u
ref=${1:?ref}; vol=${2:?volume}; lang=${3:-both}; lim=${4:-5400}
R=${MATH3_ROOT:-$HOME/math3}; G=$R/chk/hb.git; mkdir -p "$R/chk/logs" "$R/chk/wt"
MHB=${MHB:-mhb}; URL=${HANDBOOK_URL:-https://github.com/tamnd/math3-handbook.git}
export MHBSLOTS=${MHBSLOTS:-4}
# The slot comes first: a check that waits holds no checkout.
if [ -z "${VOLCHECK_IN_SLOT:-}" ]; then
  slot=${MHBSLOT-$(command -v mhbslot)}
  export VOLCHECK_IN_SLOT=1
  [ -n "$slot" ] && exec "$slot" "$0" "$ref" "$vol" "$lang" "$lim"
fi
free=$(df -k "$R" | awk 'NR==2{print int($4/1048576)}')
[ "$free" -ge "${MIN_FREE_GB:-6}" ] || { echo "RESULT $ref $vol: only ${free} GB free, not started"; exit 75; }
# One fetch at a time into the shared bare clone (blobs come when a checkout needs them).
exec 9>"$R/chk/git.lock"; flock 9
[ -d "$G" ] || git clone -q --bare --filter=blob:none "$URL" "$G" || exit 2
git -C "$G" config gc.auto 0; git -C "$G" config maintenance.auto false
git -C "$G" fetch -q origin "+$ref" || { echo "RESULT $ref $vol: fetch failed"; exit 2; }
sha=$(git -C "$G" rev-parse FETCH_HEAD); id=$vol-${sha:0:9}-$$; W=$R/chk/wt/$id
git -C "$G" worktree add -q --detach "$W" "$sha" || { echo "RESULT $ref $vol: checkout failed"; exit 2; }
flock -u 9; exec 9>&-
trap 'cd /; rm -rf "$W" "$R/chk/wt/$id.cache"; git -C "$G" worktree prune' EXIT
cd "$W" || exit 2; bad=0
[ "$lang" = both ] && lang="en vi"
for l in $lang; do
  log=$R/chk/logs/$id-$l.log; x=""; [ "$l" = vi ] && x="--lang vi"
  echo "log: $log"
  # shellcheck disable=SC2086
  XDG_CACHE_HOME=$R/chk/wt/$id.cache timeout "$lim" "$MHB" check --root . --volume "$vol" --no-web $x > "$log" 2>&1
  rc=$?
  tail -4 "$log"; echo "RESULT $ref $sha $vol $l rc=$rc $(date +%H:%M)" | tee -a "$log" "$R/chk/logs/results.txt"
  [ $rc = 0 ] || bad=1
done
exit $bad
