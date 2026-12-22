"""Tokens, dollars and agents, from the conversations that Claude Code keeps on this computer.

A conversation file repeats a message on several lines, and a forked agent copies old messages. So each message id counts once.
"""
import datetime as dt
import fcntl
import glob
import hashlib
import json
import os
import sqlite3

from . import __version__, paths
from .paths import Problem
from .prices import PRICE, PRICE_DAY, bare, model_name, price, rate
from .sessions import group, helpers, session_name, session_names
from .text import BACK, BOLD, DIM, END, ago, clean, cut, page, plain, screen, utc, width, wrap


def short(n, digits=3):
    """4262000000 -> 4.26B, or 4.3B with two digits"""
    for size, letter in ((1e9, 'B'), (1e6, 'M'), (1e3, 'K')):
        if n >= size * .9995:
            x = n / size
            return f'{x:.{next((k for k in (2, 1) if k < digits and round(x, k) < 10 ** (digits - k)), 0)}f}{letter}'
    return str(int(n))


def money(x):
    return f'${x:,.0f}' if x >= 100 else f'${x:.2f}'


def day(d):
    return f'{d.day} {d:%b %Y}'


def counts(line):
    """[a row for the ledger] from one line of a conversation file, or []. An advisor that Claude asked has its own model, so it
    is a row of its own."""
    rows = []
    try:
        r = json.loads(line)
        m = r['message']
        u, at = m['usage'], int(utc(r['timestamp']).timestamp())
        if r['type'] != 'assistant' or 'claude' not in m['model']:
            return []
        parts = [(m['id'], m['model'], u)]
        parts += [(f'{m["id"]}#{n}', x.get('model') or m['model'], x) for n, x in enumerate(u.get('iterations') or []) if x.get('type') == 'advisor_message']
        for name, model, x in parts:
            new, writes, read, output = (x.get(k) or 0 for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens', 'output_tokens'))
            hour = (x.get('cache_creation') or {}).get('ephemeral_1h_input_tokens') or 0
            number = int.from_bytes(hashlib.blake2b(name.encode(), digest_size=8).digest(), 'big', signed=True)
            numbers = rate(model, new + writes + read, x.get('speed')), new, writes - hour, hour, read, output
            if not all(isinstance(n, int) and 0 <= n < 2 ** 50 for n in numbers):
                raise ValueError('not a token count')
            rows.append((number, at, clean(model), *numbers))
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        return []
    return rows


def ledger():
    """Adds the new lines of all conversations to the ledger and returns it. The ledger holds only numbers, model names and
    file names. It keeps them when Claude Code deletes an old conversation. The first time can take some minutes."""
    try:
        os.listdir(paths.PROJECTS)
    except OSError as e:
        raise Problem(f'I cannot read the conversations of Claude Code: {e}')
    with open(paths.own('tokens.lock'), 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)       # one page reads the conversations at a time, another one waits here
        place = paths.own('tokens.sqlite')
        db = sqlite3.connect(place, timeout=90, isolation_level=None)
        os.chmod(place, 0o600)
        db.execute('PRAGMA journal_mode=WAL')  # a page that is still open does not stop the next reading
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS made (at INTEGER, version TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS file (id INTEGER PRIMARY KEY, path TEXT UNIQUE, done INTEGER, lost INTEGER, lost_at INTEGER)')
        db.execute('CREATE TABLE IF NOT EXISTS message (id INTEGER PRIMARY KEY, at INTEGER, file INTEGER, model TEXT, rate INTEGER, '
                   'new INTEGER, write5 INTEGER, write60 INTEGER, read INTEGER, output INTEGER)')
        db.execute('CREATE INDEX IF NOT EXISTS message_at ON message (at)')
        made = db.execute('SELECT version FROM made').fetchone()
        if not made:
            db.execute('INSERT INTO made VALUES (?, ?)', (int(dt.datetime.now().timestamp()), __version__))
        elif made[0] != __version__:           # perhaps this version can read the answers that the other one could not
            db.execute('UPDATE file SET done = lost, lost = NULL WHERE lost IS NOT NULL')
            db.execute('UPDATE made SET version = ?', (__version__,))
        for n, (path, number, done) in enumerate(unread(db), 1):
            read_file(db, path, number, done)
            if n % 200 == 0:                   # so a stop in the middle of the first reading loses little
                db.execute('COMMIT')
                db.execute('BEGIN IMMEDIATE')
        db.execute('COMMIT')
    db.execute('BEGIN')                        # all numbers of one page come from the same moment
    return db


def unread(db):
    """[(path, its number in the ledger, the bytes that are read already)] of each conversation with a new size, the oldest first.
    So a copied message counts for the original."""
    known = {path: (number, done) for number, path, done in db.execute('SELECT id, path, done FROM file')}
    found = []
    for path in glob.iglob(glob.escape(paths.PROJECTS) + '/*/**/*.jsonl', recursive=True):
        try:
            s = os.stat(path)
        except OSError:
            continue
        number, done = known.get(path[len(paths.PROJECTS) + 1:], (None, 0))
        if s.st_size != done:
            found.append((getattr(s, 'st_birthtime', s.st_mtime), path, number, done if s.st_size > done else 0))      # Linux has no time of birth
    return [x[1:] for x in sorted(found, key=lambda x: x[:2])]


def read_file(db, path, number, done):
    if number is None:
        number = db.execute('INSERT INTO file (path, done) VALUES (?, 0)', (path[len(paths.PROJECTS) + 1:],)).lastrowid
    try:
        with open(path, 'rb') as f:
            f.seek(max(0, done - 1))
            if done and f.read(1) != b'\n':    # another text stands here now, so read all of it. An answer never counts twice
                done = f.seek(0)
            for line in f:
                if not line.endswith(b'\n'):
                    break                      # Claude Code still writes this line
                found = counts(line) if b'"assistant"' in line else []
                for answer, at, *rest in found:
                    db.execute('INSERT INTO message VALUES (?,?,?,?,?,?,?,?,?,?) ON CONFLICT (id) DO UPDATE SET new = excluded.new, '
                               'write5 = excluded.write5, write60 = excluded.write60, read = excluded.read, output = excluded.output '
                               'WHERE excluded.output > output', (answer, at, number, *rest))
                if not found and b'"type":"assistant"' in line and b'"model":"claude' in line:      # an answer in a form that is new
                    db.execute('UPDATE file SET lost = ?, lost_at = ? WHERE id = ? AND lost IS NULL', (done, int(os.path.getmtime(path)), number))
                done += len(line)
    except OSError:
        pass
    db.execute('UPDATE file SET done = ? WHERE id = ?', (done, number))


KINDS = ('New input', 'Input saved in the cache', 'Input read again from the cache', 'Output')


def used(db, start=0, by="''"):
    """{group: [4 token counts, 4 dollar amounts]} in the order of KINDS. `by` is the SQL of the group."""
    groups = {}
    for name, model, times, new, write5, write60, read, output in db.execute(
            f'SELECT {by}, model, rate, SUM(new), SUM(write5), SUM(write60), SUM(read), SUM(output) FROM message WHERE at >= ? GROUP BY 1, 2, 3', (start,)):
        i, o, r = (times * x / 1e6 for x in price(model))
        row = (new, write5 + write60, read, output, new * i, (write5 * 1.25 + write60 * 2) * i, read * r, output * o)
        groups[name] = [a + b for a, b in zip(groups.get(name, [0] * 8), row)]
    return groups


def plan():
    """What Claude Code keeps about your plan: the time of the next weekly reset, and the account."""
    try:
        with open(paths.ACCOUNT, encoding='utf-8') as f:
            d = json.load(f)
        week = ((d.get('cachedUsageUtilization') or {}).get('utilization') or {}).get('seven_day') or {}
        return utc(week.get('resets_at')), d.get('oauthAccount') or {}
    except (OSError, ValueError, AttributeError):
        return None, {}


def week_start(now, reset):
    """Start of the plan week: the week of the limits on the usage row. Without a reset time: 7 days ago."""
    week = dt.timedelta(7)
    return reset + (now - reset) // week * week if reset else now - week


def by_kind(row):
    lines = [f'{BOLD}{"":36}{"TOKENS":>9}{"DOLLARS":>12}{END}']
    lines += [f'   {name:33}{short(row[n]):>9}{money(row[n + 4]):>12}' for n, name in enumerate(KINDS)]
    return lines + [f'   {BOLD}{"All = input + output":33}{short(sum(row[:4])):>9}{money(sum(row[4:])):>12}{END}']


def by_group(title, groups):
    return ['', f'{BOLD}{title}{END}'] + [f'   {cut(name, 20):20}in {short(sum(r[:3])):>6}   out {short(r[3]):>6}{money(sum(r[4:])):>12}' for name, r in groups]


def dollars_note(models, account):
    if account.get('hasExtraUsageEnabled') is False:
        bill = f'Your {account.get("planDisplayName") or "Claude"} plan has a fixed price, and usage credits are off.'
    else:
        bill = 'You pay your plan, plus usage credits if you use them.'
    notes = [f'They are the price of these tokens on the Claude API (price list of {PRICE_DAY}).', 'This is not your bill. ' + bill]
    guess = sorted(model_name(m) for m in models if bare(m) not in PRICE)
    if guess:
        notes.append(f'No price is known for {", ".join(guess)}, so the price of a similar model counts. A new line in pinrows/prices.py corrects this.')
    notes.append('Only Claude Code on this computer counts here. claude.ai and the phone are not included.')
    return ['', f'{BOLD}WHAT THE DOLLARS MEAN{END}'] + [x for note in notes for x in wrap(note, screen()[0])]


def too_low(db, since=0):
    """A warning if Claude Code writes answers in a form that this version cannot read. No answer at all is a problem too:
    a row with 0 tokens would look like a number that somebody counted."""
    if not db.execute('SELECT COUNT(*) FROM message').fetchone()[0]:
        raise Problem(f'I found no answer of Claude in {paths.PROJECTS}. If you use Claude Code on this computer, look for a newer pinrows.')
    files = db.execute('SELECT COUNT(*) FROM file WHERE lost IS NOT NULL AND lost_at >= ?', (since,)).fetchone()[0]
    return files and wrap(f'TOO LOW: {files} conversation{"" if files == 1 else "s"} with answers that pinrows cannot read. Claude Code probably changed its files. '
                          'A newer pinrows can count them later.', screen()[0]) + ['']


def tokens(db, now):
    reset, account = plan()
    start = week_start(now, reset)
    since = int(start.timestamp())
    models, days = used(db, since, 'model'), used(db, since, "date(at, 'unixepoch', 'localtime')")
    row, low = used(db, since).get('', [0] * 8), too_low(db, since)
    body = (low or []) + by_kind(row)
    if row[2]:
        steps = db.execute('SELECT COUNT(*) FROM message WHERE at >= ?', (since,)).fetchone()[0]
        body += [''] + wrap(f'Claude keeps no memory between two steps, so each step sends the whole conversation again. One step sends about '
                            f'{short(sum(row[:3]) / steps)} tokens and gets about {short(row[3] / steps, 2)} back. So {100 * row[2] / sum(row[:3]):.0f}% of the input '
                            'is old text. Claude reads it again from the cache, for 10 to 40 times less money than new input.', screen()[0])
    body += by_group('BY MODEL', [(model_name(m), r) for m, r in sorted(models.items(), key=lambda x: -sum(x[1][4:]))])
    body += by_group('BY DAY', [(f'{dt.date.fromisoformat(d):%a %d %b}', r) for d, r in sorted(days.items())])
    body += dollars_note(models, account)
    name = 'this plan week' if reset else 'in the last 7 days'
    return page(f'Claude tokens {name}, since {start.astimezone():%a %d %b %H:%M} · {BACK}', body,
                '⬛ too low · ' * bool(low) + f'in {short(sum(row[:3]), 2)} · out {short(row[3], 2)} · {money(sum(row[4:]))}')      # the page has the exact numbers


def total(db, now):
    row, low = used(db).get('', [0] * 8), too_low(db)
    first = dt.datetime.fromtimestamp(db.execute('SELECT MIN(at) FROM message').fetchone()[0] or now.timestamp())
    models, months = used(db, 0, 'model'), used(db, 0, "strftime('%Y-%m-01', at, 'unixepoch', 'localtime')")
    body = (low or []) + by_kind(row)
    body += by_group('BY MONTH', [(f'{dt.date.fromisoformat(d):%B %Y}', r) for d, r in sorted(months.items())])
    body += by_group('BY MODEL', [(model_name(m), r) for m, r in sorted(models.items(), key=lambda x: -sum(x[1][4:]))])
    made = dt.datetime.fromtimestamp(db.execute('SELECT at FROM made').fetchone()[0])
    note = ('Claude Code deletes old conversations, normally after 30 days. So the time before pinrows started '
            f'({day(made)}) can have gaps. From that day on, this page keeps every number.')
    body += ['', f'{BOLD}HOW FAR BACK{END}'] + wrap(note, screen()[0]) + dollars_note(models, plan()[1])
    return page(f'All Claude tokens since {day(first)} · {BACK}', body, '⬛ too low · ' * bool(low) + f'{short(sum(row[:4]))} · {money(sum(row[4:]))} since {first.day} {first:%b}')


def agents(db, rows, now):
    """Row: who works now. Page: the same with names, then the totals of this week and since the first saved day."""
    columns, lines = screen()
    start = week_start(now, plan()[0])
    # PROJECT/SESSION.jsonl is a session. PROJECT/SESSION/subagents/.../agent-ID.jsonl is a subagent.
    files = dict(db.execute('SELECT id, path FROM file'))
    session = {n: path.split('/')[1].replace('.jsonl', '') for n, path in files.items()}

    def count(since):
        """(sessions, subagents, very short sessions) with an answer after `since`. A test or a script gives fewer than 5 answers."""
        answers = dict(db.execute('SELECT file, COUNT(*) FROM message WHERE at >= ? GROUP BY file', (since,)))
        everything = dict(db.execute('SELECT file, COUNT(*) FROM message GROUP BY file'))
        own = {n: everything[n] for n in answers if '/subagents/' not in files[n]}
        return sum(n >= 5 for n in own.values()), len(answers) - len(own), sum(n < 5 for n in own.values())

    def text(sessions, subagents):
        return f'{sessions:,} session{"" if sessions == 1 else "s"} + {subagents:,} subagent{"" if subagents == 1 else "s"}'

    busy = [(r, helpers(r.get('sessionId'), now) if group(r) in ('working', 'needs', 'done') else []) for r in rows]
    busy = sorted(((r, tasks) for r, tasks in busy if tasks or group(r) == 'working'), key=lambda x: -len(x[1]))
    row = text(sum(group(r) == 'working' for r, _ in busy), sum(len(tasks) for _, tasks in busy))
    week, ever = count(int(start.timestamp())), count(0)
    first = dt.datetime.fromtimestamp(db.execute('SELECT MIN(at) FROM message').fetchone()[0] or now.timestamp())
    body = [f'{BOLD}WORKING NOW: {row}{END}']
    names_only = len(busy) + sum(len(tasks) for _, tasks in busy) > lines - 24      # keep room for the totals and for the table
    for r, tasks in busy:
        body.append(f'• {cut(r.get("name") or "no name", columns - 40)}' + {'needs': ' (needs input)', 'done': ' (done)'}.get(group(r), '') + (f' · {len(tasks)} subagent{"" if len(tasks) == 1 else "s"}' if tasks else ''))
        body += [] if names_only else [f'{DIM}      {cut(plain(task), columns - 20)} · {ago(when, now)}{END}' for task, when in tasks]
    body += ['', f'{BOLD}TOTAL OF THIS WEEK, since {start.astimezone():%a %d %b %H:%M}: {text(*week[:2])}{END}']
    body += wrap('Finished ones count too, each one once. A session is one row in the list. A subagent is a helper that a session starts for a part of its work.'
                 + (f' {week[2]:,} very short session{" is" if week[2] == 1 else "s are"} left out: tests and scripts with fewer than 5 answers.' if week[2] else ''), columns)
    body += ['', f'{BOLD}TOTAL SINCE {day(first).upper()}: {text(*ever[:2])}{END}', '']
    by = {}
    for number, r in used(db, int(start.timestamp()), 'file').items():
        g = by.setdefault(session[number], [0, 0, 0.0, files[number].split('/')[0]])
        g[0] += '/subagents/' in files[number]
        g[1] += sum(r[:4])
        g[2] += sum(r[4:])
    everything, names, table = sum(g[2] for g in by.values()) or 1, session_names(), {}
    for key, (number, amount, cost, folder) in sorted(by.items(), key=lambda x: -x[1][2])[:30]:
        name = names.get(key) or session_name({'transcript_path': f'{paths.PROJECTS}/{folder}/{key}.jsonl', 'cwd': folder})
        table[name] = [a + b for a, b in zip(table.get(name, [0, 0, 0.0]), (number, amount, cost))]     # a new start of a session keeps its name
    space = max(12, min(44, screen()[0] - 42))
    body.append(f'{BOLD}{cut("WHO USED THE MOST THIS WEEK", space + 3):{space + 3}}{"SUBAGENTS":>10}{"TOKENS":>9}{"DOLLARS":>10}{"SHARE":>8}{END}')
    for name, (number, amount, cost) in sorted(table.items(), key=lambda x: -x[1][2])[:max(3, min(12, lines - 5 - len(body)))]:
        name = cut(name, space)
        body.append(f'   {name}{" " * (space - width(name))}{number:>10}{short(amount):>9}{money(cost):>10}{100 * cost / everything:>7.0f}%')
    return page(f'Claude agents at {now.astimezone():%H:%M} · {BACK}', body, row)
