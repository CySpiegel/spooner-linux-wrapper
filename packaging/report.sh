#!/usr/bin/env bash
# Opens an issue for a failed run, with the end of each failed job's log in it. One open issue for each version.
# Usage: report.sh <run id> <wrapper version, may be empty>   (GH_TOKEN and GH_REPO set; DRY=1 only prints it)
set -euo pipefail
run="$1"; title="Not released: wrapper ${2:-(version not found)}"; body="$(mktemp)"
if [ -z "${DRY:-}" ] && gh issue list --state open --limit 200 --json title --jq '.[].title' | grep -qxF "$title"; then
  echo "already reported: $title"; exit
fi
read_log() {
  for wait in 0 10 20 40; do
    sleep $wait
    { gh api "repos/$GH_REPO/actions/jobs/$1/logs" > "$body.log" ||
      curl -fsSL -H "Authorization: Bearer $GH_TOKEN" "https://api.github.com/repos/$GH_REPO/actions/jobs/$1/logs" > "$body.log"; } &&
      [ -s "$body.log" ] && { cat "$body.log"; return; }
  done
  return 1
}
{
  echo "A build or test failed, so nothing was published. The whole run: https://github.com/$GH_REPO/actions/runs/$run"
  while IFS=$'\t' read -r id name step; do
    printf '\n### %s\n\nStopped at: %s ([full log](https://github.com/%s/actions/runs/%s/job/%s))\n\n' "$name" "${step:-?}" "$GH_REPO" "$run" "$id"
    # GitHub adds its own clean-up steps after the failure: end at the error. No times, no colours.
    echo '````text'
    { read_log "$id" || echo "(the log could not be read: see the full log above)"; } | tr -d '\r' |
      sed -E 's/^\xEF?\xBB?\xBF?[0-9T:.-]+Z //; s/\x1b\[[0-9;]*[A-Za-z]//g' |
      awk '{l[NR]=$0} /^##\[error\]/{e=NR} END{if(!e)e=NR; for(i=(e>60?e-59:1);i<=e;i++)print substr(l[i],1,300)}' | sed 's/````/` ` ` `/g' | tail -c 7000
    echo '````'
  done < <(gh api --paginate "repos/$GH_REPO/actions/runs/$run/jobs?per_page=100" \
             --jq ".jobs[]|select(.conclusion==\"${WHICH:-failure}\")|[.id,.name,([.steps[]|select(.conclusion==\"failure\")|.name]|first // \"\")]|@tsv" | head -8)
} > "$body"
if [ -n "${DRY:-}" ]; then echo "$title"; cat "$body"; else gh issue create --title "$title" --body-file "$body"; fi
