#!/usr/bin/env bash
# The "Bugs fixed" part of a release page: what this version fixes, then everything fixed earlier.
# A fix is a commit whose first line starts with "Fix: ". fixed-before.md holds the ones from before that rule.
# Needs the whole history and the tags. Usage: fixed.sh <version>
set -euo pipefail
cd "$(dirname "$0")/.."
fixes() { git log --format=%s "$1" | sed -n "s/^Fix: /- $2/p"; }
mapfile -t tags < <(git tag --merged HEAD --list 'v[0-9]*' | grep -vxF "v$1" | sort -rV)
printf '### Bugs fixed\n\n'
new="$(fixes "${tags[0]:+${tags[0]}..}HEAD" "")"
if [ -n "$new" ]; then printf '**New in %s**\n\n%s\n\n**Fixed earlier**\n\n' "$1" "$new"; else printf 'Nothing new in the wrapper for %s. It includes every fix so far:\n\n' "$1"; fi
for ((i = 0; i + 1 < ${#tags[@]}; i++)); do fixes "${tags[i+1]}..${tags[i]}" "**${tags[i]#v}:** "; done
cat packaging/fixed-before.md; echo
