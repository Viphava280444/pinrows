#!/usr/bin/env bash
# The open tasks of a Markdown file: the lines like "- [ ] Call the bank".
#   60 | ✅ TODAY | ~/.pinrows/examples/todo.sh ~/todo.md
file="${1:-$HOME/todo.md}"
[ -f "$file" ] && [ -r "$file" ] || { printf 'I cannot read %s\n\n⬛ no task file\n' "$file"; exit; }

open="$(sed -nE 's/^[[:space:]]*([-*+]|[0-9]+[.)]) \[ \] *//p' "$file")"
echo "Open tasks in $file"
echo
if [ -z "$open" ]; then
  printf 'All tasks are done.\n\n🟦 all done\n'
else
  printf '%s\n' "$open" | sed 's/^/• /'
  printf '\n🟨 %d open: %s\n' "$(printf '%s\n' "$open" | grep -c '')" "$(printf '%s\n' "$open" | head -1)"
fi
