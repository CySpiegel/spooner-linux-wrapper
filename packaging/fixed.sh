#!/usr/bin/env bash
# The "Bugs fixed" part of a release page: every commit since the last release whose first line starts with "Fix: ".
# Needs the whole history and the tags. Usage: fixed.sh
set -euo pipefail
last="$(git describe --tags --abbrev=0 --match 'v[0-9]*' 2>/dev/null || true)"
echo "### Bugs fixed"; echo
fixes="$(git log --reverse --format=%s ${last:+"$last..HEAD"} | sed -n 's/^Fix: /- /p')"
echo "${fixes:-No wrapper bugs fixed in this one. It is for the new Spooner Systems version.}"; echo
