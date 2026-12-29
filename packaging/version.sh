#!/usr/bin/env bash
# The wrapper's version: Spooner Systems' own newest release, so the two always match.
#   version.sh app   the app version this wrapper is built for (0.2.11)
#   version.sh       the wrapper's version (0.2.11, or 0.2.11.4 for a wrapper-only fix)
# For a wrapper-only fix, put "<app version> <number>" in REVISION. It stops counting when the app's version changes.
set -euo pipefail
cd "$(dirname "$0")/.."
v="${APP_VERSION:-$(git ls-remote --tags --refs https://github.com/citizenspooner/spoonersystems-beta 'v*' | sed 's#.*/v##' | grep -E '^[0-9]+(\.[0-9]+)+$' | sort -V | tail -1)}"
[[ "$v" =~ ^[0-9]+(\.[0-9]+)+$ ]] || { echo "couldn't find the newest Spooner Systems version" >&2; exit 1; }
if [ "${1:-}" != app ] && [ -f REVISION ]; then
  read -r for n < REVISION || true
  if [ "$for" = "$v" ] && [[ "${n:-}" =~ ^[1-9][0-9]*$ ]]; then v="$v.$n"; fi
fi
echo "$v"
