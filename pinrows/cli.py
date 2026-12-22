"""The commands of pinrows."""
import datetime as dt
import sys

from . import __version__, look, mac, rows, sessions, tokens, usage
from .paths import Problem
from .text import BACK, page, screen, wrap

HELP = f"""pinrows {__version__}: live info rows, pinned on top of the `claude agents` list

  pinrows up [FOLDER]    start the rows that do not run, for example after a restart of the Mac
  pinrows edit           change the rows, or add your own. It opens your editor, and then it does `up`
  pinrows down           take the rows out of the list
  pinrows page NAME      print one page now: usage, tokens, total, agents, summary or mac
  pinrows look on        a status line, and a banner with a sound, for all your Claude Code windows
  pinrows look off       take them away again"""

PAGES = {
    'usage': ('the plan usage', lambda now: usage.usage(now)),
    'tokens': ('the token history', lambda now: tokens.tokens(tokens.ledger(), now)),
    'total': ('the token history', lambda now: tokens.total(tokens.ledger(), now)),
    'agents': ('the sessions', lambda now: tokens.agents(tokens.ledger(), sessions.sessions(), now)),
    'summary': ('the session list', lambda now: sessions.summary(sessions.sessions(), now)),
    'mac': ('this Mac', lambda now: mac.show(mac.read(), now)),
}


def print_page(name):
    now = dt.datetime.now(dt.timezone.utc)
    what, make = PAGES[name]
    try:
        if name == 'mac' and sys.platform != 'darwin':
            raise Problem('This page works only on macOS.')
        print(make(now))
    except Exception as e:       # the row must say that it is blind, and never show an old state as the current one
        text = str(e) if isinstance(e, Problem) else f'{type(e).__name__}: {e}'
        print(page(f'Cannot read {what} · {BACK}', wrap(text, screen()[0], lines=8), f'⬛ no answer · tried {now.astimezone():%H:%M}'))


def main(words):
    try:
        if words[:1] == ['up'] and len(words) <= 2 and not words[-1].startswith('-'):
            rows.up(*words[1:])
        elif words == ['edit']:
            rows.edit()
        elif words == ['down']:
            rows.down()
        elif len(words) == 2 and words[0] == 'page' and words[1] in PAGES:
            print_page(words[1])
        elif words == ['look', 'on']:
            look.on()
        elif words == ['look', 'off']:
            look.off()
        elif words == ['banner']:
            look.banner_main()
        elif words == ['statusline']:
            look.statusline_main()
        elif words == ['--version']:
            print(__version__)
        elif words in ([], ['help'], ['-h'], ['--help']):
            print(HELP)
        else:
            sys.exit(f'pinrows does not know this: {" ".join(words)}\n\n{HELP}')
    except (Problem, OSError, UnicodeError) as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit(130)
