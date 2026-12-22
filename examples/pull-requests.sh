#!/usr/bin/env bash
# The GitHub pull requests that wait for your review. It needs the GitHub program `gh`, signed in.
#   300 | 🔀 REVIEWS | ~/.pinrows/examples/pull-requests.sh
list="$(gh search prs --review-requested=@me --state=open --limit 30 --json title,url,repository \
  --jq '.[] | "• \(.repository.name): \(.title)\n  \(.url)"' 2>&1)" || { printf '%s\n\n⬛ no answer from gh\n' "$list"; exit; }

count="$(printf '%s' "$list" | grep -c '^•')"
echo "Pull requests that wait for your review"
echo
printf '%s\n\n' "${list:-Nothing waits for you.}"
if [ "$count" -gt 0 ]; then echo "🟨 $count to review"; else echo "🟦 nothing to review"; fi
