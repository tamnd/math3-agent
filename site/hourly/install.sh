#!/usr/bin/env bash
# Install the hourly release of Math 3.0 as a launchd agent of this user (macOS):
#
#   bash site/hourly/install.sh       copy hourly.sh to <state>/hourly/, write the plist and load it
#   bash site/hourly/uninstall.sh     unload it and remove the plist (the state and the logs stay)
#
# The PATH of the agent is the one of the tools that mhb publish needs, as this shell finds them now.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
label=com.math3.hourly-release
state="${MHB_PUBLISH_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/mhb/publish}"
mkdir -p "$state/hourly" "$state/logs" "$HOME/Library/LaunchAgents"
install -m 755 "$here/hourly.sh" "$state/hourly/hourly.sh"

dirs=()
for t in uv git gh pandoc tectonic node npm npx rsync python3 ssh; do
  p="$(PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH" type -P "$t" || true)"
  if [[ -z "$p" ]]; then echo "install: $t is not on PATH" >&2; exit 4; fi
  dirs+=("$(dirname "$p")")
done
path="$(printf '%s\n' "${dirs[@]}" /usr/bin /bin /usr/sbin /sbin | awk '!seen[$0]++' | paste -sd: -)"

plist="$HOME/Library/LaunchAgents/$label.plist"
sed -e "s|@SCRIPT@|$state/hourly/hourly.sh|" -e "s|@PATH@|$path|" -e "s|@HOME@|$HOME|" -e "s|@STATE@|$state|g" \
  "$here/$label.plist.in" >"$plist"
plutil -lint "$plist" >/dev/null
launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$plist"
echo "install: $label loaded; it runs $state/hourly/hourly.sh every hour"
echo "install: the status is in $state/status.tsv, the logs in $state/logs/hourly-*.log"
