#!/usr/bin/env python3
"""Makes the screenshots of the README again: the real `claude agents` screen and the real pages, with sample data.

  uv run --with pyte docs/images/make.py

It needs Claude Code and Google Chrome. It works in its own config folder, so none of your sessions is in a picture.
"""
import datetime as dt
import fcntl
import glob
import html
import json
import os
import pty
import select
import shlex
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import time
from concurrent.futures import ThreadPoolExecutor

import pyte

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.dont_write_bytecode = True
os.environ['TZ'] = 'America/New_York'
time.tzset()
CLAUDE = os.path.realpath(subprocess.run(['/bin/sh', '-c', 'command -v claude'], capture_output=True, text=True).stdout.strip())
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
NOW = dt.datetime(2026, 12, 23, 19, 5, tzinfo=dt.timezone.utc)
HOME = os.path.realpath(tempfile.mkdtemp())
os.environ['CLAUDE_CONFIG_DIR'] = HOME + '/.claude'
from pinrows import claude, look, mac, paths, rows, sessions, text, tokens, usage  # noqa: E402
paths.HOME = HOME

SESSIONS = [  # state, name, text, minutes ago, tasks of its subagents
    ('working', 'api: slow search', '3 reviewers read the new index', 1, ['Read the query plan', 'Check the index size', 'Review the migration']),
    ('working', 'shop: dark mode', 'Runs the browser tests', 2, ['Compare the screenshots']),
    ('working', 'docs: new start page', 'Checks every link', 4, []),
    ('blocked', 'shop: add Apple Pay', 'Stripe or Adyen for the payment?', 6, []),
    ('done', 'shop: fix the login page', '2 files changed, 41 tests pass', 12, []),
    ('done', 'blog: update the packages', '12 packages are new, the build passes', 47, [])]


def put(name, content):
    place = f'{HOME}/.claude/{name}'
    os.makedirs(os.path.dirname(place), exist_ok=True)
    with open(place, 'w', encoding='utf-8') as f:
        f.write(content if isinstance(content, str) else json.dumps(content))
    return place


def answer(number, when, model, new, write, read, out):
    return json.dumps({'type': 'assistant', 'timestamp': when.strftime('%Y-%m-%dT%H:%M:%SZ'), 'message': {'id': f'm{number}', 'model': model, 'content': [{'type': 'text', 'text': 'Done.'}], 'usage': {
        'input_tokens': new, 'cache_creation_input_tokens': write, 'cache_read_input_tokens': read, 'output_tokens': out}}}, separators=(',', ':')) + '\n'


def sample_data():
    """A false home folder with six sessions, six weeks of answers, and one usage answer."""
    listed, number = [], 0
    for n, (state, name, words, ago, tasks) in enumerate(SESSIONS):
        ident, when = f'demo{n}', NOW - dt.timedelta(minutes=ago)
        listed.append({'id': ident, 'sessionId': ident, 'name': name, 'state': state, 'cwd': f'{HOME}/{name.split(":")[0]}'})
        put(f'jobs/{ident}/state.json', {'sessionId': ident, 'name': name, 'updatedAt': when.isoformat(), 'detail': words, 'needs': words if state == 'blocked' else '', 'output': {'result': words if state == 'done' else ''}})
        for t, task in enumerate(tasks):
            talk = ''.join(answer(f'{ident}-{t}-{step}', NOW - dt.timedelta(minutes=2 + step), 'claude-sonnet-5-6', 700, 6100, 41000 + 3000 * step, 640) for step in range(9))
            for ending, content in (('.meta.json', {'description': task}), ('.jsonl', talk)):
                os.utime(put(f'projects/-demo/{ident}/subagents/agent-{t}{ending}', content), (NOW.timestamp() - 60 * (3 + 4 * t),) * 2)
        lines = ''
        for day in range(40):
            for step in range(9 + (n * 5 + day * 3) % 14):
                number += 1
                model = 'claude-opus-5-6' if (n + step) % 4 else 'claude-sonnet-5-6'
                lines += answer(number, NOW - dt.timedelta(days=day, minutes=11 * step + n), model, 900 + 37 * step, 5200 + 400 * n, 96000 + 5100 * step, 780 + 60 * n)
        put(f'projects/-demo/{ident}.jsonl', lines)
    reset = '2026-12-26T17:00:00+00:00'
    put('.claude.json', {'cachedUsageUtilization': {'fetchedAtMs': (NOW.timestamp() - 180) * 1000, 'utilization': {
        'five_hour': {'utilization': 22, 'resets_at': '2026-12-23T21:00:00+00:00'}, 'seven_day': {'utilization': 58, 'resets_at': reset},
        'limits': [{'percent': 31, 'resets_at': reset, 'scope': {'model': {'display_name': 'Fable'}}}]}}, 'oauthAccount': {'hasExtraUsageEnabled': False, 'planDisplayName': 'Max'}})
    claude.listed = lambda: listed


def sample_mac():
    apps = (('Google Chrome', 4300, 9.0), ('claude', 2900, 88.0), ('Code Helper', 1800, 24.0), ('node', 1100, 62.0), ('ghostty', 420, 3.0), ('Finder', 160, 0.1))
    return {'iostat': ' us sy id   1m   5m   15m\n 5 5 90 2 2 2\n 17 7 76 2 2 2\n', 'ioreg': '"Device Utilization %"=9', 'ps': '\n'.join(f'{i} {cpu} /x/{name}' for i, (name, _, cpu) in enumerate(apps)),
            'top': '\n'.join(f'{i} {mb}M' for i, (_, mb, _) in enumerate(apps)), 'vm_stat': 'page size of 16384 bytes\nAnonymous pages: 520000.\nPages wired down: 140000.\nPages occupied by compressor: 21000.',
            'pmset': 'AC Power', 'level': '1', 'swap': 'used = 0.00M', 'memsize': str(16 * 2**30), 'cores': '10', 'free': 212 * 1024}


def sample_statusline():
    """What Claude Code sends to the status line, in a folder with the git branch `main`."""
    folder = HOME + '/shop'
    subprocess.run(['git', 'init', '-q', '-b', 'main', folder])
    subprocess.run(['git', '-C', folder, '-c', 'user.name=x', '-c', 'user.email=x@example.com', 'commit', '-q', '--allow-empty', '-m', 'x'])
    return look.statusline({'model': {'display_name': 'Opus 5.6'}, 'workspace': {'current_dir': folder}, 'cost': {'total_cost_usd': 1.2, 'total_lines_added': 128, 'total_lines_removed': 34},
                            'context_window': {'used_percentage': 31, 'total_input_tokens': 62027},
                            'rate_limits': {'five_hour': {'used_percentage': 22, 'resets_at': 1798059600}, 'seven_day': {'used_percentage': 58, 'resets_at': 1798304400}}})


# ---------- a terminal without a window ----------

def terminal(columns, lines, keys, seconds, *command):
    """The cells of the screen after some seconds. keys = [(second, text)]"""
    child, fd = pty.fork()
    if child == 0:
        os.environ.update(TERM='xterm-256color', COLORTERM='truecolor')
        os.chdir(HOME + '/shop')
        os.execv(command[0], command)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack('HHHH', lines, columns, 0, 0))
    screen = pyte.Screen(columns, lines)
    stream, start = pyte.ByteStream(screen), time.time()
    while time.time() - start < seconds:
        while keys and time.time() - start >= keys[0][0]:
            os.write(fd, keys.pop(0)[1])
        if select.select([fd], [], [], .1)[0]:
            stream.feed(os.read(fd, 65536))
    os.kill(child, signal.SIGTERM)
    return [[screen.buffer[y][x] for x in range(columns)] for y in range(lines)]


def of_text(page, columns):
    """The same cells for a page that is only text."""
    screen = pyte.Screen(columns, page.count('\n') + 1)
    pyte.Stream(screen).feed(page.replace('\n', '\r\n'))
    return [[screen.buffer[y][x] for x in range(columns)] for y in range(screen.lines)]


PALETTE = {'default': '#D7DAE0', 'black': '#5C6370', 'brightblack': '#7F848E', 'red': '#F0716B', 'green': '#8CC570', 'brown': '#E5C07B', 'yellow': '#E5C07B', 'blue': '#6CB2F7', 'magenta': '#C991E1',
           'cyan': '#5BC0CC', 'white': '#D7DAE0', 'brightwhite': '#FFFFFF'}


def picture(name, cells):
    """PNG of the cells, two pixels for one point."""
    out = []
    for line in cells:
        spans = []
        for c in line:
            if c.data == '':
                continue                                       # the second half of an emoji
            style = f'color:{PALETTE.get(c.fg, "#" + c.fg)}' + (';font-weight:700' if c.bold else '') + (';opacity:.62' if getattr(c, 'dim', False) else '')
            wide = text.width(c.data) == 2
            spans.append(f'<b style="{style}"{" class=w" if wide else ""}>{html.escape(c.data)}</b>')
        out.append('<div>' + ''.join(spans) + '</div>')
    width, height = round(len(cells[0]) * 8.4 + 48), len(cells) * 21 + 40
    page = put(f'../{name}.html', '<meta charset=utf-8><style>body{margin:0;background:transparent}main{background:#16181D;border-radius:10px;padding:20px 24px;height:%dpx}'
               'div{height:21px;white-space:pre;display:flex}b{font:400 14px/21px "JetBrains Mono",Menlo,monospace;width:8.4px;overflow:visible}b.w{width:16.8px}</style><main>%s</main>' % (height - 40, ''.join(out)))
    subprocess.run([CHROME, '--headless=new', '--disable-features=MacAppCodeSignClone', f'--user-data-dir={HOME}/chrome-{name}', '--disable-gpu', '--hide-scrollbars', '--no-first-run', '--force-device-scale-factor=2',
                    '--default-background-color=00000000', f'--window-size={width},{height}', f'--screenshot={HERE}/{name}.png', 'file://' + os.path.realpath(page)], capture_output=True, timeout=60)
    print(name, width, 'x', height)


def main():
    sample_data()
    text.screen = sessions.screen = tokens.screen = usage.screen = mac.screen = lambda: (93, 60)
    pages = {'usage': usage.usage(NOW), 'tokens': tokens.tokens(tokens.ledger(), NOW), 'total': tokens.total(tokens.ledger(), NOW), 'agents': tokens.agents(tokens.ledger(), sessions.sessions(), NOW),
             'summary': sessions.summary(sessions.sessions(), NOW), 'mac': mac.show(sample_mac(), NOW)}
    if 'text' in sys.argv:
        print('\n\n'.join(pages.values()))
        return
    # the real list: each row and each sample session is a small job that prints its text
    import shutil
    shutil.rmtree(HOME + '/.claude')
    os.makedirs(HOME + '/shop')
    put('.claude.json', {'hasCompletedOnboarding': True, 'theme': 'dark', 'projects': {HOME + '/shop': {'hasTrustDialogAccepted': True}}})
    names = {command.rsplit(' ', 1)[1].rstrip("'"): name for name, command in rows.config().items()}

    def job(name, words, end='sleep 300'):
        subprocess.run([CLAUDE, '--bg', '--name', name, '--exec', f'printf "%s\\n" {shlex.quote(words)}; {end}'], cwd=HOME + '/shop', capture_output=True, stdin=subprocess.DEVNULL)

    for page, name in names.items():
        job(name, pages[page].split('\n')[-1])
    pins = [r['id'] for r in json.loads(subprocess.run([CLAUDE, 'agents', '--json', '--all'], capture_output=True, text=True).stdout)]
    put('jobs/pins.json', pins)
    for state, name, words, _, _ in reversed(SESSIONS):
        job(name, words, 'sleep 300' if state == 'working' else 'exit 0')
    # a job that only prints a text never asks you something, so this one sample gets its state here
    asks = next(x for x in SESSIONS if x[0] == 'blocked')
    for place in glob.glob(HOME + '/.claude/jobs/*/state.json'):
        with open(place, encoding='utf-8') as f:
            d = json.load(f)
        if d.get('name') == asks[1]:
            put(place[len(HOME + '/.claude/'):], dict(d, state='blocked', tempo='blocked', needs=asks[2], detail=asks[2]))
    try:
        cells = terminal(122, 34, [], 7, CLAUDE, 'agents')
        shown = [''.join(c.data for c in line).rstrip() for line in cells]
        print('\n'.join(shown))
        first = next(i for i, x in enumerate(shown) if x.strip() == 'Pinned')
        last = next(i for i, x in enumerate(shown) if x.startswith('────')) - 1
        while not shown[last]:
            last -= 1
        with ThreadPoolExecutor() as pool:
            list(pool.map(picture, ('list', 'summary', 'tokens', 'statusline'),
                          (cells[first:last + 1], of_text(pages['summary'], 93), of_text(pages['tokens'], 93), of_text(sample_statusline(), 86))))
    finally:
        jobs = json.loads(subprocess.run([CLAUDE, 'agents', '--json', '--all'], capture_output=True, text=True).stdout)
        with ThreadPoolExecutor() as pool:
            list(pool.map(lambda r: subprocess.run([CLAUDE, 'rm', r['id']], capture_output=True), jobs))


main()
