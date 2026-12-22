#!/usr/bin/env bash
# Prints one page again and again. Claude Code shows the last printed line of a background job in its list,
# so the last line of the page is the text of the row.
#
#   loop.sh SECONDS COMMAND           runs COMMAND with bash, prints its text, waits, and starts again
#   loop.sh --watch SECONDS COMMAND   also prints it again about 5 seconds after a background session starts, stops or waits
#
# To open a row changes the size of its window, and that prints the page again at once. So an open page is fresh.

watch=''
if [ "$1" = --watch ]; then watch=1; shift; fi
every="$1" command="$2" limit="${PINROWS_LIMIT:-600}"

bin="$(cd "$(dirname "${BASH_SOURCE[0]}")/../bin" && pwd)"
export PATH="$bin:$PATH"
case "${LC_ALL:-${LC_CTYPE:-$LANG}}" in *UTF-8*|*utf8*) ;; *) export LC_ALL=en_US.UTF-8 ;; esac

# A person can open the row and press keys. The keys must not print here, because the last printed line is the
# text of the row. Ctrl+C must not stop the job either.
stty -echo -icanon -isig -imaxbel 2>/dev/null
trap '' INT
trap 'resized=1' WINCH

# The text of the command. Without a time limit, a command that hangs or waits for a key would leave an old number in the
# row for ever. `set -m` gives the command its own process group, so everything that it started ends with it. A program that
# stays would hold the pipe open, and the page would never come. `<&0` keeps the terminal as input, because a page reads the
# size of its window there.
page() {
  local job clock begin=$SECONDS
  trap 'kill -KILL -- "-$job" "-$clock"; exit' HUP TERM      # the row ends while its command runs
  set -m
  bash -c "$command" <&0 2>&1 & job=$!
  { sleep "$limit"; kill -TERM -- "-$job"; sleep 2; kill -KILL -- "-$job"; } > /dev/null & clock=$!
  wait "$job"
  kill -KILL -- "-$job" "-$clock"
  [ $((SECONDS - begin)) -lt "$limit" ] || printf '\n⬛ stopped after %s s\n' "$limit"
}

states() { grep -h -o -E '"(state|tempo)": ?"[a-z]+"' "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/jobs/*/state.json 2>/dev/null; }

pause() {        # $1 = the states before the page was made
  [ -n "$watch" ] || exec sleep "$every"
  local end=$((SECONDS + every))
  while [ "$SECONDS" -lt "$end" ]; do
    sleep 5
    [ "$(states)" = "$1" ] || return
  done
}

echo "reading, please wait"
while true; do
  resized=''
  before="${watch:+$(states)}"
  text="$(page 2>/dev/null)"
  clear                                    # print the page at once, so the row never shows a half page
  printf '%s\n' "${text:-no text from: $command}"
  pause "$before" &
  [ -n "$resized" ] || wait $!             # a new window size ends this wait early
  { kill $!; wait $!; } 2>/dev/null        # end the old wait without a message on the page
  while read -r -s -n 1 -t 1; do :; done   # throw away the keys pressed meanwhile
done
