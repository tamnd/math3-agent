#!/bin/bash
# Move the history of the math3-handbook clones under one folder into one shared object store, to save disk.
# Each clone keeps its own refs and work tree and reads the shared objects through objects/info/alternates.
usage() {
  cat <<'EOF'
Usage: scripts/hbstore.sh [ROOT]

  ROOT   the folder whose clones of math3-handbook share the store (default $MATH3_ROOT, else $HOME/math3).
         The script looks for .git folders down to 3 levels below ROOT.

The store is ROOT/.hbstore/hb.git, a bare partial clone (blob:none) with no gc and no prune. The script links the
packs of each clone into the store and repacks the store. Then for each clone it writes the alternates and repacks
the clone with only its local objects (git repack -a -d -l -k). It prints each clone with its size before and
after, and lost=N, the number of objects that the clone cannot read any more (this must be 0). A shallow clone, and
a clone that already has alternates, are skipped. Run it again after a new clone. Do not delete the store: the
clones need it.
EOF
}
case "${1:-}" in -h|--help) usage; exit 0;; esac
R=$(cd "${1:-${MATH3_ROOT:-$HOME/math3}}" && pwd) || exit 1; S=$R/.hbstore/hb.git; cd "$R" || exit 1
mkdir -p "$R/.hbstore"; [ -d "$S" ] || git init -q --bare "$S"
L=""     # the clones, as a list with spaces: a path of a clone has no space
# shellcheck disable=SC2044
for g in $(find . -maxdepth 3 -name objects -prune -o -maxdepth 3 -type d -name .git -print); do
  case "$(git -C "$g/.." remote get-url origin 2>/dev/null)" in
    *math3-handbook*) if [ -f "$g/shallow" ]; then echo "shallow, skipped: $g"; else L="$L $g"; fi;;
  esac
done
for g in $L; do
  [ -f "$g/objects/info/alternates" ] && continue
  for p in "$g"/objects/pack/*.promisor; do
    [ -f "$p" ] || continue
    for f in "${p%.promisor}".*; do ln -n "$f" "$S/objects/pack/" 2>/dev/null; done
  done
done
for kv in "core.repositoryformatversion 1" "extensions.partialClone origin" \
          "remote.origin.url https://github.com/tamnd/math3-handbook.git" "remote.origin.promisor true" \
          "remote.origin.partialclonefilter blob:none" "gc.auto 0" "gc.pruneExpire never" "maintenance.auto false"; do
  # shellcheck disable=SC2086
  git -C "$S" config $kv
done
nice git -C "$S" repack -a -d -q --window=10 || { echo "store repack failed"; exit 1; }
echo "store $(du -sk "$S/objects" | cut -f1) KB"
objs() { git -C "$1/.." cat-file --batch-all-objects --batch-check='%(objectname)' 2>/dev/null | sort; }
for g in $L; do
  [ -f "$g/objects/info/alternates" ] && continue
  a=$(du -sk "$g/objects" | cut -f1); objs "$g" > "$R/.hbstore/before"
  echo "$S/objects" > "$g/objects/info/alternates"
  nice git -C "$g/.." repack -a -d -l -k -q --window=10; rc=$?
  objs "$g" > "$R/.hbstore/after"
  echo "$g rc=$rc $a -> $(du -sk "$g/objects" | cut -f1) KB lost=$(comm -23 "$R/.hbstore/before" "$R/.hbstore/after" | wc -l)"
done
rm -f "$R/.hbstore/before" "$R/.hbstore/after"; df -h "$R" | tail -1; echo DONE
