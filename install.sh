#!/usr/bin/env bash
# Installs pinrows, or updates it to the newest release:
#
#   curl -fsSL https://raw.githubusercontent.com/Viphava280444/pinrows/main/install.sh | bash
#
# It puts the project into ~/.pinrows, and a link to the program into ~/.local/bin. After an update, it also
# starts your rows again. It changes nothing else, and it needs no sudo.

set -euo pipefail

stop() {
  printf '%s\n' "$@" >&2
  exit 1
}

main() {
  local source="${PINROWS_SOURCE:-https://github.com/Viphava280444/pinrows.git}"
  local home="$HOME/.pinrows" link="$HOME/.local/bin/pinrows" newest path_hint=''
  local program="$home/bin/pinrows"

  command -v git > /dev/null || stop 'pinrows needs git.'
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2> /dev/null || stop 'pinrows needs Python 3.9 or newer, with the name python3.'

  if [ -d "$home/.git" ]; then
    [ -z "$(git -C "$home" status --porcelain --untracked-files=no)" ] || stop "You changed files in $home, and an update would mix with them." "See your changes:  git -C $home status"
    git -C "$home" fetch --quiet --tags --force "$source"
  else
    [ ! -e "$home" ] || stop "$home is there already, but it is not a clone of pinrows. Please move it away."
    git clone --quiet "$source" "$home"
  fi
  newest="$(git -C "$home" tag --list 'v*' --sort=-version:refname | head -n 1)"
  [ -n "$newest" ] || stop "I found no release in $source"
  git -C "$home" checkout --quiet "$newest"

  echo "pinrows ${newest#v} is in $home"

  if [ -e "$link" ] && [ "$(readlink "$link")" != "$program" ]; then
    echo "I did not touch $link, because it is another program."
  else
    mkdir -p "$HOME/.local/bin"
    ln -sfn "$program" "$link"
    case ":$PATH:" in
      *":$HOME/.local/bin:"*) program=pinrows ;;
      *) path_hint=1 ;;
    esac
  fi
  if [ -e "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/pinrows/rows.json" ]; then
    echo
    "$home/bin/pinrows" up
    return
  fi
  cat << END

  $program up         start the rows
  claude agents      open the list. Then select each row and press ctrl+t, so it stays on top

  $program edit       change the rows, or add your own
  $program look on    a status line, and a banner with a sound when a turn ends
END
  if [ -n "$path_hint" ]; then
    cat << 'END'

For the short name `pinrows`, add this line to ~/.zshrc or ~/.bashrc, and open a new window:

  export PATH="$HOME/.local/bin:$PATH"
END
  fi
}

main "$@"       # the last line, so a download that breaks off runs nothing
