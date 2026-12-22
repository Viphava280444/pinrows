#!/usr/bin/env bash
# Does a website answer, and how fast?
#   120 | 🌍 WEBSITE | ~/.pinrows/examples/website.sh https://example.com
url="$1"
answer="$(curl -sS -L -o /dev/null -m 15 -w '%{http_code} %{time_total}' -- "$url" 2>&1)"
code="$(printf '%s' "$answer" | grep -oE '[0-9]{3} [0-9.,]+$' | cut -d' ' -f1)"
seconds="$(printf '%s' "$answer" | grep -oE '[0-9.,]+$')"

printf '%s\n\n%s\n\nRead at %s\n\n' "$url" "$answer" "$(date +%H:%M)"
case "$code" in
  2??) echo "🟦 up · ${seconds}s" ;;
  ''|000) echo "🟥 no answer · $(date +%H:%M)" ;;
  *) echo "🟥 error $code · $(date +%H:%M)" ;;
esac
