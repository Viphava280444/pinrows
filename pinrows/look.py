"""The look inside your Claude Code windows: a status line, and one banner with a sound when a turn ends.

`pinrows look on` adds them to ~/.claude/settings.json, and `pinrows look off` takes away exactly these entries.
"""
import contextlib
import datetime as dt
import json
import os
import shlex
import shutil
import subprocess
import sys

from . import paths
from .paths import Problem
from .sessions import session_name
from .text import clean, cut, gist, one_line

SOUND = {'✅': 'Glass', '❓': 'Ping', '❌': 'Basso'}
EVENTS = ('Stop', 'Notification')
COPY = 'settings-before-look.json'


# ---------- settings.json ----------

def command(word):
    return f'{shlex.quote(paths.PROGRAM)} {word}'


def is_ours(entry, word):
    """True for an entry exactly as pinrows writes it, also from a folder where pinrows was before. A command of yours that also
    calls pinrows is yours."""
    written = str(entry.get('command') or '') if isinstance(entry, dict) else ''
    try:
        words = shlex.split(written)
    except ValueError:
        return False
    return len(words) == 2 and words[0].endswith('/bin/pinrows') and written == f'{shlex.quote(words[0])} {word}'


def settings():
    """(real place, text, content). A dotfiles user has a link there, so the link must stay a link."""
    place = os.path.realpath(paths.SETTINGS)
    try:
        with open(place, encoding='utf-8', newline='') as f:
            text = f.read()
    except FileNotFoundError:
        return place, '', {}
    except (OSError, UnicodeError) as e:
        raise Problem(f'I cannot read {place}, so I changed nothing: {e}')
    try:
        found = json.loads(text) if text.strip() else {}
        hooks = found.get('hooks', {})
        if not all(isinstance(group.get('hooks', []), list) for groups in hooks.values() for group in groups):
            raise ValueError('its hooks have another form')
        return place, text, found
    except (ValueError, AttributeError, TypeError) as e:
        raise Problem(f'I cannot read {place}, so I changed nothing: {e}')


def save(place, text):
    """The whole file or nothing. It can hold keys, so nobody else can read the new file before it has the rights of the old one."""
    new = place + '.pinrows-new'
    try:
        os.makedirs(os.path.dirname(place), exist_ok=True)
        if os.path.exists(place) and not os.access(place, os.W_OK):
            raise PermissionError('this file is read-only')
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8', newline='') as f:
            f.write(text)
        if os.path.exists(place):
            shutil.copymode(place, new)
        os.replace(new, place)
    except (OSError, UnicodeError) as e:
        with contextlib.suppress(OSError):
            os.remove(new)
        raise Problem(f'I cannot write {place}, so I changed nothing: {e}')


def as_text(content):
    return json.dumps(content, ensure_ascii=False, indent=2) + '\n'


def without(content):
    """The settings without the entries of pinrows."""
    new = json.loads(json.dumps(content))
    if is_ours(new.get('statusLine'), 'statusline'):
        del new['statusLine']
    hooks = new.get('hooks', {})
    for event in EVENTS:
        groups = hooks.get(event, [])
        for group in [g for g in groups if any(is_ours(h, 'banner') for h in g.get('hooks', []))]:
            group['hooks'] = [h for h in group['hooks'] if not is_ours(h, 'banner')]
            if not group['hooks']:
                groups.remove(group)
            if not groups:
                del hooks[event]
            if not hooks:
                del new['hooks']
    return new


def with_look(content):
    """The settings with the entries of pinrows. Your own status line stays."""
    new = without(content)
    if not new.get('statusLine'):
        new['statusLine'] = {'type': 'command', 'command': command('statusline'), 'padding': 0}
    for event in EVENTS:
        groups = new.setdefault('hooks', {}).setdefault(event, [])
        if not changed_by_you(groups):                                    # a second entry would give two banners
            groups.append({'hooks': [{'type': 'command', 'command': command('banner'), 'timeout': 10}]})
    return new


def changed_by_you(part):
    """True if there is an entry of pinrows that is_ours() does not know, because you changed it."""
    return '/bin/pinrows' in json.dumps(part)


def on():
    place, text, content = settings()
    new = with_look(content)
    if not is_ours(new['statusLine'], 'statusline'):
        print('You have your own status line, so I keep it. For the one of pinrows, delete `statusLine` in settings.json and run this again.')
    if new == content:
        print('The look is on already.')
        return
    if text and '/bin/pinrows' not in json.dumps([content.get('statusLine'), content.get('hooks')]):
        save(paths.own(COPY), text)                                       # in our own folder, because your settings can stand in a dotfiles repository
    save(place, as_text(new))
    print(f'The look is on: {place}\nOpen a new Claude Code window to see it.')
    if content.get('disableAllHooks'):
        print('But your settings say `disableAllHooks`, so Claude Code shows no banner and no status line.')


def off():
    place, text, content = settings()
    new = without(content)
    if new == content:
        print('The look is off already.')
    else:
        old = before(content)
        save(place, old or as_text(new))
        if old:
            os.remove(os.path.join(paths.OWN, COPY))
        print(f'The look is off: {place}')
    if changed_by_you([new.get('statusLine'), new.get('hooks')]):
        print('One entry with pinrows stays, because you changed it. Please delete it by hand.')


def before(content):
    """Your file from before `look on`, byte for byte, if nothing else changed since then."""
    try:
        with open(os.path.join(paths.OWN, COPY), encoding='utf-8', newline='') as f:
            text = f.read()
        return text if with_look(json.loads(text)) == content else ''
    except (OSError, ValueError, AttributeError, TypeError):
        return ''


# ---------- banner ----------
# One event gives one banner. For a background session, the open `claude agents` window sends it: "NAME finished" or
# "NAME needs your input: QUESTION". There pinrows only adds a sound. For a session in a terminal window, Claude Code
# sends nothing when a turn ends, so pinrows sends the name with the result or the question.

def banner(event):
    """(mark, name, text) for one event. No text = only the sound. None = nothing."""
    kind = event.get('notification_type') or event.get('hook_event_name')
    message = (event.get('message') or '').strip()
    if kind == 'Stop':
        if any(t.get('type') in ('subagent', 'workflow', 'teammate', 'cloud session') for t in event.get('background_tasks') or []):
            return None      # not finished: a helper still works and wakes the session again
        kind, text = gist(event.get('last_assistant_message') or '')
        return {'needs': '❓', 'failed': '❌', 'done': '✅'}[kind], session_name(event), text or 'finished'
    if kind == 'agent_completed':        # "NAME finished", or another text when it failed
        return '✅' if message.endswith(' finished') else '❌', '', None
    if kind in ('agent_needs_input', 'permission_prompt', 'elicitation_dialog', 'elicitation_url_dialog'):
        return '❓', '', None
    return None


def send(found, terminal):
    """Shows one banner. Claude Code in Ghostty or iTerm2 sends the returned sequence itself, and a click on that banner
    opens the window. In other places macOS shows the banner."""
    mark, name, text = (one_line(x) for x in found)
    title, text = cut(f'{mark} {name}'.replace(';', ','), 60), cut(text, 230)
    if terminal == 'ghostty':
        return json.dumps({'terminalSequence': f'\033]777;notify;{title};{text}\007'})
    if terminal == 'iTerm.app':
        return json.dumps({'terminalSequence': f'\033]9;{title}: {text}\007'})
    # the two texts are arguments, never a part of the script
    background('/usr/bin/osascript', '-e', 'on run argv', '-e', 'display notification (item 2 of argv) with title (item 1 of argv)', '-e', 'end run', title, text)
    return ''


def background(*words):
    """Starts a program and does not wait, so the hook ends at once."""
    try:
        subprocess.Popen(words, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass                 # not a Mac


def banner_main():
    # Quiet in a background session: the open `claude agents` window reports for it.
    # Quiet in `claude -p`: a script runs that, and nobody waits for it.
    if 'CLAUDE_JOB_DIR' in os.environ or os.environ.get('CLAUDE_CODE_ENTRYPOINT', '').startswith('sdk'):
        return
    try:
        found = banner(json.load(sys.stdin))
        if not found:
            return
        background('/usr/bin/afplay', f'/System/Library/Sounds/{SOUND[found[0]]}.aiff')
        if found[2]:
            answer = send(found, os.environ.get('TERM_PROGRAM', ''))
            if answer:
                print(answer)
    except Exception as e:   # a fault here must never disturb the session
        print(f'pinrows banner: {type(e).__name__}: {e}', file=sys.stderr)


# ---------- status line ----------
#   ⎇ main │ Opus 5.6 │ my-project │ $1.20 │ +10/-2 │ ctx 31% 62k
#   5-hour limit 42% used, resets 18:40 │ weekly limit 74% used, resets Sat 26 Dec 12:00
# Claude Code sends the limits only with a Claude plan, and only after the first answer of a session.

DIM, RESET, YELLOW, CYAN, GREEN, RED = '\033[2m', '\033[0m', '\033[33m', '\033[36m', '\033[32m', '\033[31m'


def level(percent):
    return RED if percent >= 80 else YELLOW if percent >= 50 else GREEN


def limit(d, key, label, form):
    d = (d.get('rate_limits') or {}).get(key) or {}
    used, reset = d.get('used_percentage'), d.get('resets_at')
    if not isinstance(used, (int, float)):
        return ''
    text = f'{label} limit {int(used)}% used'
    if isinstance(reset, (int, float)):
        when = dt.datetime.fromtimestamp(reset)
        text += ', resets ' + form.format(when=when)
    return f'{level(used)}{text}{RESET}'


def statusline(d):
    """The two rows for the JSON that Claude Code sends. Every field can be missing."""
    folder = (d.get('workspace') or {}).get('current_dir') or d.get('cwd') or ''
    cost, context = d.get('cost') or {}, d.get('context_window') or {}
    try:
        branch = subprocess.run(['git', '-C', folder or '.', 'rev-parse', '--abbrev-ref', 'HEAD'], capture_output=True, text=True, timeout=2).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        branch = ''
    parts = [f'{CYAN}⎇ {clean(branch)}{RESET}'] if branch else []
    parts += [clean((d.get('model') or {}).get('display_name') or 'Claude'), clean(os.path.basename(folder)), f'${cost.get("total_cost_usd") or 0:.2f}',
              f'+{cost.get("total_lines_added") or 0}/-{cost.get("total_lines_removed") or 0}']
    percent, tokens = context.get('used_percentage'), context.get('total_input_tokens')
    if isinstance(percent, (int, float)):
        used = f' {YELLOW if tokens > 200000 else DIM}{(tokens + 500) // 1000:.0f}k{RESET}' if isinstance(tokens, (int, float)) else ''
        parts.append(f'{level(percent)}ctx {int(percent)}%{RESET}{used}')
    between = f'{DIM} │ {RESET}'
    limits = [x for x in (limit(d, 'five_hour', '5-hour', '{when:%H:%M}'), limit(d, 'seven_day', 'weekly', '{when:%a} {when.day} {when:%b %H:%M}')) if x]
    return '\n'.join(between.join(x) for x in (parts, limits) if x)


def statusline_main():
    try:
        d = json.load(sys.stdin)
    except ValueError:
        d = {}
    print(statusline(d if isinstance(d, dict) else {}))
