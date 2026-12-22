#!/usr/bin/env python3
"""A test with the real Claude Code: python3 tests/live.py

It needs Claude Code on this computer, but no sign-in, and it uses no tokens. It works in its own config folder with
its own list, so your sessions and your settings stay as they are. It takes about one minute.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.dont_write_bytecode = True
from pinrows import paths, sessions  # noqa: E402

CLAUDE = paths.claude()
fails = []


def check(name, good, more=''):
    print('ok   ' if good else 'FAIL ', name, '' if good else more)
    if not good:
        fails.append(name)


with tempfile.TemporaryDirectory() as home:
    home = os.path.realpath(home)
    config, trusted, other = home + '/config', home + '/trusted', home + '/untrusted'
    for folder in (config + '/pinrows', trusted, other):
        os.makedirs(folder)
    with open(config + '/.claude.json', 'w') as f:
        json.dump({'hasCompletedOnboarding': True, 'projects': {trusted: {'hasTrustDialogAccepted': True}}}, f)
    env = {k: v for k, v in os.environ.items() if not k.startswith('CLAUDE')}
    env.update(CLAUDE_CONFIG_DIR=config, PINROWS_CLAUDE=CLAUDE)

    def pinrows(*words, folder=trusted):
        r = subprocess.run([ROOT + '/bin/pinrows', *words], capture_output=True, text=True, env=env, cwd=folder, timeout=120)
        return r.stdout + r.stderr

    def claude(*words):
        return subprocess.run([CLAUDE, *words], capture_output=True, text=True, env=env, cwd=trusted, timeout=60).stdout

    def listed():
        return {r['name']: r for r in json.loads(claude('agents', '--json', '--all'))}

    def conf(*lines):
        with open(config + '/pinrows/rows.conf', 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines) + '\n')

    try:
        conf('60 | 📋 SUMMARY | pinrows page summary', '5 | 🧪 OWN | printf "a page\\n\\n"; echo "own $CLAUDE_CONFIG_DIR"', '60 | C | echo c')
        out = pinrows('up', other)
        check('a folder without trust starts nothing and says why', 'not trusted' in out and not listed(), out)
        out = pinrows('up', folder=other)
        first = listed()
        check('up starts all rows in the order of rows.conf', sorted(first, key=lambda n: first[n]['startedAt']) == ['📋 SUMMARY', '🧪 OWN', 'C'], out)
        check('they run in a folder that you trust', {r['cwd'] for r in first.values()} == {trusted}, out)
        out = pinrows('up', folder=other)
        check('a second up starts nothing', out.count('runs already') == 3 and len(listed()) == 3, out)
        paths.JOBS = config + '/jobs'
        for name, read, want in (
                ('the summary page is in the row', lambda: claude('logs', first['📋 SUMMARY']['id']), '0: 0 need input, 0 done, 0 working'),
                ('an own command works, and it sees the config folder', lambda: claude('logs', first['🧪 OWN']['id']), f'own {config}'),
                ('pinrows can read the short texts that Claude Code keeps', lambda: str(sessions.texts(first['🧪 OWN']['id'])), f"'detail': 'own {config}'")):
            end = time.time() + 30
            while time.time() < end and want not in read():
                time.sleep(1)
            check(name, want in read(), read()[-300:])

        with open(config + '/pinrows/rows.json', encoding='utf-8') as f:
            before = f.read()
        with open(config + '/pinrows/rows.json', 'w', encoding='utf-8') as f:
            f.write(before.replace('"loop": "', '"loop": "old'))
        out = pinrows('up')
        now = listed()
        check('after an update, a running row starts again in its place', out.count('started again') == 3 and {n: r['id'] for n, r in now.items()} == {n: r['id'] for n, r in first.items()}
              and all(r['state'] == 'working' for r in now.values()), out + str(now))

        claude('stop', first['📋 SUMMARY']['id'])
        conf('60 | 📋 SUMMARY | pinrows page summary', '6 | 🧪 OWN | echo changed')
        out = pinrows('up')
        now = listed()
        check('a stopped row starts again in its place', now['📋 SUMMARY']['id'] == first['📋 SUMMARY']['id'] and now['📋 SUMMARY']['state'] == 'working', out)
        check('a changed row is new, a deleted row is gone', now['🧪 OWN']['id'] != first['🧪 OWN']['id'] and 'C' not in now, out)

        claude('--bg', '--name', '📋 SUMMARY', '--exec', 'sleep 100')
        out = pinrows('down')
        left = json.loads(claude('agents', '--json', '--all'))
        check('down removes only the rows of pinrows', [r['name'] for r in left] == ['📋 SUMMARY'] and left[0]['id'] != now['📋 SUMMARY']['id'], out)

        out = pinrows('look', 'on')
        with open(config + '/settings.json') as f:
            check('look on writes the settings of this config folder', 'statusLine' in json.load(f), out)
    finally:
        for r in json.loads(claude('agents', '--json', '--all') or '[]'):
            claude('rm', r['id'])
        try:                                 # end the background service of this config folder, and only this one
            with open(config + '/daemon.lock') as f:
                os.kill(json.load(f)['pid'], 15)
            time.sleep(1)
        except (OSError, ValueError, KeyError):
            pass

print('\nall checks pass' if not fails else f'\n{len(fails)} failed')
sys.exit(bool(fails))
