#!/usr/bin/env bash
# Build the site of Math 3.0 and deploy it as a Cloudflare Worker with static assets at https://math3.tamnd.com.
# The settings are in wrangler.jsonc of the site checkout (tamnd/math3).
#
# Needs CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID. When they are not in the environment, the script reads them
# from $HOME/data/.env (or the file in MATH3_ENV). The values are never printed.
#
#   mhb site deploy [--no-build] [--dry-run] [--site DIR]
#   bash deploy.sh [--no-build] [--dry-run] [DIR]     the same without mhb (DIR defaults to $MATH3_SITE, else .)
#
# Without --no-build it first runs build.sh --check; with --no-build it deploys the public/ folder as it is. With
# --dry-run, wrangler reads the settings and the assets and uploads nothing, and the secrets are not needed.
#
# Before wrangler, pack.py puts the pages of each chapter of the reader into one file (pack.txt), which the Worker
# reads. MHB_PACK=0 deploys each page as a file of its own, as before. A folder that is packed stays as it is.
# With no packed chapter and no old URL of a section to send on (_moved.json), the Worker only gives the 404 page,
# so the deploy goes up with no Worker code and with
# "not_found_handling": "404-page" (pack.py --static-config writes these settings from wrangler.jsonc to a file in a
# temporary folder): no request then runs Worker code, and the daily limit of the Workers of the account does not
# touch the site. With packs or with old URLs of sections, the settings of wrangler.jsonc as they are: the Worker
# then runs only for a URL with no file.
set -euo pipefail

tools="$(cd "$(dirname "$0")" && pwd)"
build=1
dry=""
root=""
for a in "$@"; do
  case "$a" in
    --no-build) build="" ;;
    --dry-run) dry=1 ;;
    -*) echo "deploy: unknown option $a" >&2; exit 2 ;;
    *) root="$a" ;;
  esac
done
root="$(cd "${root:-${MATH3_SITE:-.}}" && pwd)"
if [[ ! -f "$root/wrangler.jsonc" ]]; then
  echo "deploy: $root has no wrangler.jsonc; give the checkout of tamnd/math3" >&2
  exit 1
fi
if [[ -z "$dry" ]] && [[ -z "${CLOUDFLARE_API_TOKEN:-}" || -z "${CLOUDFLARE_ACCOUNT_ID:-}" ]]; then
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
if [[ -z "$dry" ]]; then
  : "${CLOUDFLARE_API_TOKEN:?not set}" "${CLOUDFLARE_ACCOUNT_ID:?not set}"
  export CLOUDFLARE_API_TOKEN CLOUDFLARE_ACCOUNT_ID
fi

if [[ -n "$build" ]]; then
  bash "$tools/build.sh" --check "$root"
fi

"${PYTHON:-python3}" "$tools/pack.py" "$root/public"

cd "$root"
set -- deploy
[[ -n "$dry" ]] && set -- "$@" --dry-run
conf="$(mktemp -d)"
trap 'rm -rf "$conf"' EXIT
if "${PYTHON:-python3}" "$tools/pack.py" --static-config "$root/public" >"$conf/wrangler.jsonc"; then
  echo "deploy: no packed chapter and no moved section: no Worker code, and a URL with no file gets 404.html" >&2
  set -- "$@" --config "$conf/wrangler.jsonc"
fi
npx -y wrangler@4 "$@"
