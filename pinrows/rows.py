"""Starts and stops the rows. A row is a background job of Claude Code: `claude --bg --name NAME --exec COMMAND`.

pinrows remembers the id of each row that it started, in ~/.claude/pinrows/rows.json. It never touches another job.
"""
import contextlib
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys

from . import claude, paths
from .paths import Problem

LOOP = os.path.join(paths.ROOT, 'pinrows', 'loop.sh')
DEFAULT = os.path.join(paths.ROOT, 'rows.conf')
WATCH = ('pinrows page summary', 'pinrows page agents')     # these two follow the sessions, not only the clock


def config():
    """{name: command for the job} from your rows.conf, or from the one of the project."""
    place = os.path.join(paths.OWN, 'rows.conf')
    if not os.path.exists(place):
        place = DEFAULT
    try:
        with open(place, encoding='utf-8-sig') as f:
            lines = f.read().split('\n')
    except (OSError, UnicodeError) as e:
        raise Problem(f'I cannot read {place}: {e}')
    rows = {}
    for number, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        every, name, command = ([x.strip() for x in line.split('|', 2)] + ['', ''])[:3]
        name = ' '.join(name.split())
        if not re.fullmatch('[0-9]+', every) or int(every) < 1 or not name or name.startswith('-') or not command:
            raise Problem(f'{place}, line {number}: write `seconds | name | command`. This line is: {line}')
        if name in rows:
            raise Problem(f'{place}, line {number}: two rows have the name {name}.')
        if command == 'pinrows page mac' and sys.platform != 'darwin':
            continue
        rows[name] = ' '.join(shlex.quote(x) for x in [LOOP] + ['--watch'] * (command in WATCH) + [str(int(every)), command])
    return rows


def started():
    """{name: {'id': ..., 'command': ..., 'loop': ...}} of the rows that pinrows started."""
    place = os.path.join(paths.OWN, 'rows.json')
    try:
        with open(place, encoding='utf-8') as f:
            rows = json.load(f)
        if all(r['id'] and r['command'] for r in rows.values()):
            return rows
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    raise Problem(f'I cannot read {place}, so I do not know which rows are from pinrows.\n'
                  'Remove the rows in the list with ctrl+x, delete this file, and run `pinrows up` again.')


def remember(rows):
    place = paths.own('rows.json')
    with open(place + '.new', 'w', encoding='utf-8') as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    os.replace(place + '.new', place)


@contextlib.contextmanager
def alone():
    """Only one `pinrows up` or `pinrows down` works at a time. A second one waits here."""
    with open(paths.own('lock'), 'w') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def folders(wish, listed):
    """Where a row can start: your wish, or this folder, then the folders of your background sessions, the newest first, then
    all folders that you trust. The last ones are in a file that is not an official interface, so they may be missing."""
    if wish:
        place = os.path.abspath(os.path.expanduser(wish))
        if not os.path.isdir(place):
            raise Problem(f'There is no folder {place}')
        return [place]
    places = [os.getcwd()] + [r['cwd'] for r in sorted(listed, key=lambda r: -(r.get('startedAt') or 0)) if r.get('id') and r.get('cwd')]
    try:
        with open(paths.ACCOUNT, encoding='utf-8') as f:
            places += [x for x, about in json.load(f)['projects'].items() if about.get('hasTrustDialogAccepted') is True]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    return [x for x in dict.fromkeys(places) if os.path.isdir(x) and os.path.realpath(x) != os.path.realpath(paths.HOME)]


def loops():
    """The loops that run now, each as `loop.sh 60 COMMAND`. After a restart of the computer, the list can call a dead row
    "working" for some seconds. A row without its loop is dead."""
    lines = subprocess.run(['ps', '-axww', '-o', 'command='], capture_output=True, text=True, errors='replace', env=dict(os.environ, LC_ALL='en_US.UTF-8')).stdout.split('\n')
    return {x.split('bash ', 1)[1].rstrip() for x in lines if re.match(r'\S*bash ' + re.escape(LOOP), x)}


def start(name, command, places, seen):
    """(id, folder) of a new row. The id comes from the answer of Claude Code (`backgrounded · 39dd6969 · NAME`), because you can
    have a job with the same name. If the answer looks different one day, the list helps: `seen` holds the ids of before."""
    answer = 'This is your home folder.'
    for place in places:
        ok, answer = claude.run('--bg', '--name', name, '--exec', command, folder=place)
        if ok:
            found = re.match(r'backgrounded · ([0-9a-f]{8})\b', answer)
            new = [found[1]] if found else [r['id'] for r in claude.listed() if r.get('id') in set(answer.split()) - seen]
            if new:
                return new[0], place
            raise Problem(f'Claude Code started the row {name}, but I do not find its id in this answer: {answer[:200]}\n'
                          'Remove the row in the list with ctrl+x, and look for a newer pinrows.')
    raise Problem(f'Claude Code did not start the row {name}. It said: {answer[:400]}\n\n'
                  'A row can start only in a folder that you trust, and never in your home folder.\n'
                  'Go to a project where you already use Claude Code, and run this again:\n\n'
                  f'  cd ~/my-project\n  {shlex.quote(paths.PROGRAM)} up')


def drop(mine, name, live):
    """Takes one row out of the list. pinrows forgets it only if that worked."""
    if mine[name]['id'] in live:
        ok, answer = claude.run('rm', mine[name]['id'])
        if not ok:
            raise Problem(f'Claude Code did not remove the row {name}. It said: {answer[:400]}')
    del mine[name]
    remember(mine)


@alone()
def up(wish=None):
    """Starts what does not run. A stopped row starts again in its place and keeps its pin."""
    wanted, mine, listed = config(), started(), claude.listed()
    live, places, new = {r['id']: r for r in listed if r.get('id')}, folders(wish, listed), []
    running = loops()
    with open(LOOP, 'rb') as f:
        loop = hashlib.sha256(f.read()).hexdigest()[:12]              # after an update, a running row still has the old loop
    for name in [n for n, r in mine.items() if wanted.get(n) != r['command']]:         # you changed or deleted its line
        drop(mine, name, live)
        if name not in wanted:
            print('removed        ', name)
    for name, command in wanted.items():
        row = live.get(mine[name]['id']) if name in mine else None
        if row:
            if row.get('state') == 'working' and mine[name].get('loop') == loop and ' '.join(shlex.split(command)) in running:
                print('runs already   ', name)
                continue
            if claude.run('respawn', row['id'])[0]:
                mine[name]['loop'] = loop
                remember(mine)
                print('started again  ', name)
                continue
            drop(mine, name, live)                                     # for example, its folder is gone
        number, place = start(name, command, places, set(live))
        places = [place]                                               # all rows of one start stand in one folder
        mine[name] = {'id': number, 'command': command, 'loop': loop}
        remember(mine)
        new.append(name)
        print('started        ', name)
    if new:
        if os.path.realpath(places[0]) != os.path.realpath(os.getcwd()):
            print(f'\nThe rows run in {places[0]}, because Claude Code needs a folder that you trust.')
        print('\nNow open the list:  claude agents\nSelect each new row with the arrow keys and press ctrl+t. That pins it on top.')


def edit():
    """Opens your rows.conf in your editor, and then applies it."""
    place = paths.own('rows.conf')
    if not os.path.exists(place):
        shutil.copyfile(DEFAULT, place)
    editor = os.environ.get('VISUAL') or os.environ.get('EDITOR') or ('nano' if shutil.which('nano') else 'vi')
    worked = subprocess.run(['/bin/sh', '-c', editor + ' "$1"', editor, place]).returncode == 0       # your setting can have options
    with open(place, 'rb') as mine, open(DEFAULT, 'rb') as default:
        same = mine.read() == default.read()
    if same:
        os.remove(place)                       # you changed nothing, so a new pinrows can still bring new rows
    if not worked:
        raise Problem(f'The editor `{editor}` ended with an error, so I did not change the rows. You can name another one:\n\n  EDITOR=vi pinrows edit')
    up()


@alone()
def down():
    """Takes the rows of pinrows out of the list. Your sessions stay."""
    mine = started()
    if not mine:
        print('No row of pinrows runs.')
        return
    live = {r.get('id') for r in claude.listed()}
    for name in list(mine):
        drop(mine, name, live)
        print('removed        ', name)
