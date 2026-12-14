#!/usr/bin/env bash
# Build the site of Math 3.0 and deploy it as a Cloudflare Worker with static assets at https://math3.tamnd.com.
# The settings are in wrangler.jsonc of the site checkout (tamnd/math3).
#
# Needs CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID. When they are not in the environment, the script reads them
# from $HOME/data/.env (or the file in MATH3_ENV). The values are never printed.
#
#   mhb site deploy [--no-build] [--site DIR]
#   bash deploy.sh [--no-build] [DIR]     the same without mhb (DIR defaults to $MATH3_SITE, else .)
#
# Without --no-build it first runs build.sh --check; with --no-build it deploys the public/ folder as it is.
set -euo pipefail

tools="$(cd "$(dirname "$0")" && pwd)"
build=1
root=""
for a in "$@"; do
  case "$a" in
    --no-build) build="" ;;
    -*) echo "deploy: unknown option $a" >&2; exit 2 ;;
    *) root="$a" ;;
  esac
done
root="$(cd "${root:-${MATH3_SITE:-.}}" && pwd)"
if [[ ! -f "$root/wrangler.jsonc" ]]; then
  echo "deploy: $root has no wrangler.jsonc; give the checkout of tamnd/math3" >&2
  exit 1
fi
if [[ -z "${CLOUDFLARE_API_TOKEN:-}" || -z "${CLOUDFLARE_ACCOUNT_ID:-}" ]]; then
  env_file="${MATH3_ENV:-$HOME/data/.env}"
  if [[ ! -f "$env_file" ]]; then
    echo "deploy: CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID are not set and $env_file does not exist" >&2
    exit 1
  fi
  set -a
  # shellcheck disable=SC1090
  source "$env_file"
  set +a
fi
: "${CLOUDFLARE_API_TOKEN:?not set}" "${CLOUDFLARE_ACCOUNT_ID:?not set}"
export CLOUDFLARE_API_TOKEN CLOUDFLARE_ACCOUNT_ID

if [[ -n "$build" ]]; then
  bash "$tools/build.sh" --check "$root"
fi

cd "$root"
npx -y wrangler@4 deploy
