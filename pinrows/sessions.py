"""The sessions of Claude Code: who needs you, who is done, who works.

The list itself comes from `claude agents --json --all`, the official interface. The short texts come from files
that Claude Code keeps for itself. They can change with any update, so every reader here works without them too.
"""
import datetime as dt
import glob
import json
import os
import re

from . import claude, paths
from .text import BACK, BOLD, DIM, END, ago, clean, cut, gist, one_line, page, screen, utc, wrap


def own_rows():
    """The ids of the rows that pinrows started."""
    try:
        with open(os.path.join(paths.OWN, 'rows.json'), encoding='utf-8') as f:
            return {r['id'] for r in json.load(f).values()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return set()


def texts(job):
    """The short texts that Claude Code keeps for a row. This file is not an official interface, so all may be missing."""
    try:
        with open(f'{paths.JOBS}/{job}/state.json', encoding='utf-8') as f:
            d = json.load(f)
        out = d.get('output')
        found = {'needs': d.get('needs'), 'detail': d.get('detail'), 'result': out.get('result') if isinstance(out, dict) else ''}
        return dict({k: v if isinstance(v, str) else '' for k, v in found.items()}, updated=utc(d.get('updatedAt')), shell=d.get('template') == 'exec')
    except (OSError, ValueError, AttributeError):
        return {}


def question(path):
    """The question at the end of a conversation, or no text. The list says "Done" also for a session that asks something."""
    try:
        with open(path, 'rb') as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - 400000))
            lines = f.read().split(b'\n')
    except OSError:
        return ''
    for line in reversed(lines):
        try:
            d = json.loads(line) if b'"assistant"' in line else {}
            said = '' if d.get('type') != 'assistant' or d.get('isSidechain') else \
                '\n'.join(b['text'] for b in d['message']['content'] if b.get('type') == 'text').strip()
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
            continue
        if said:
            kind, text = gist(said)
            return text if kind == 'needs' else ''
    return ''


def sessions():
    """All sessions from the official list, each with its short texts. The info rows, like this one, are programs and are left out."""
    rows, own = [], own_rows()
    for r in claude.listed():
        r = dict(r, **texts(r.get('id')))
        if r.get('shell') or r.get('id') in own:
            continue
        talk = glob.glob(f'{glob.escape(paths.PROJECTS)}/*/{glob.escape(str(r.get("sessionId")))}.jsonl')
        r['new'] = not talk
        if talk and group(r) == 'done':
            r['question'] = question(talk[0])
        if not r.get('id'):
            r['name'] = 'Terminal window in ' + place(r.get('cwd') or '?', 40)
        r['name'] = clean(r.get('name') or '')
        rows.append(r)
    return rows


def place(folder, room):
    """A folder with ~ for the home folder. Of a path that is too long, only the end."""
    if folder == paths.HOME or folder.startswith(paths.HOME + '/'):
        folder = '~' + folder[len(paths.HOME):]
    return folder if len(folder) <= room else '…' + folder[1 - room:]


WAITS = {'dialog open': 'A dialog is open in this window. Close it or answer it there.',
         'permission prompt': 'It asks for your permission. Open it to say yes or no.'}


TYPES = (('needs', 'need input'), ('failed', 'failed'), ('done', 'done'), ('working', 'working'), ('stopped', 'stopped'), ('new', 'new'))


def group(r):
    """The type of a session, with the words of the list. Only "new" is a word of pinrows: the list says "Needs input"
    also for a chat that waits for its first message."""
    if r.get('state') == 'failed':
        return 'failed'
    if r.get('state') == 'blocked' or r.get('status') == 'waiting':
        return 'new' if r.get('new') and not r.get('waitingFor') else 'needs'
    if r.get('state') == 'stopped':
        return 'stopped'
    if r.get('state') == 'done' or (not r.get('state') and r.get('status') == 'idle'):
        return 'done'
    return 'working'


def summary(rows, now):
    """The numbers follow the words of the list ("Needs input", "Working", "Done"), so the user can count the rows there."""
    columns, lines = screen()
    old = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
    by = {k: sorted((r for r in rows if group(r) == k), key=lambda r: r.get('updated') or old, reverse=True) for k, _ in TYPES}

    def numbers(kinds):
        return [f'{len(by[k])} {"needs input" if k == "needs" and len(by[k]) == 1 else word}' for k, word in TYPES if k in kinds]

    def fresh(r):
        return bool(r.get('updated')) and (now - r['updated']).days < 1

    def name(r):
        return r.get('name') or 'no name'

    asks = [r for r in by['done'] if fresh(r) and r.get('question')]

    def build(most, results):
        """The page with at most `most` lines for each text, and with the text of the newest `results` finished sessions."""
        body = [f'{BOLD}TOTAL: {len(rows)} SESSION{"" if len(rows) == 1 else "S"}{END}'] + wrap(' · '.join(numbers(by)), columns)
        body += wrap('Not counted: the info rows. The top line of the list counts them as "working".', columns) + ['']

        def part(title, items, texts):
            if items:
                body.append(f'{BOLD}{title}{END}')
            for r in items:
                when = f' · {ago(r["updated"], now)} ago' if r.get('updated') else ''
                body.append(f'• {BOLD}{cut(name(r), columns - 20)}{END}{DIM}{when}{END}')
                for text, size in texts(r):
                    body.extend(wrap(one_line(text), columns, lines=size))
            if items:
                body.append('')

        part(f'NEEDS INPUT ({len(by["needs"])})', by['needs'], lambda r: [
            (r.get('needs') or WAITS.get(r.get('waitingFor')) or r.get('waitingFor') or r.get('detail'), 4),
            (f'Its folder is {place(r["cwd"], columns - 19)}.' if r.get('id') and r.get('cwd') else '', 1)])
        part(f'FAILED ({len(by["failed"])})', by['failed'], lambda r: [(r.get('result') or r.get('detail'), most)] if fresh(r) else [])
        part(f'DONE ({len(by["done"])})' + (f', {len(asks)} ASK{"S" if len(asks) == 1 else ""} YOU SOMETHING' if asks else ''), by['done'], lambda r: [
            (r.get('result') or r.get('detail') if r in by['done'][:results] else '', most),
            ('Question: ' + r['question'] if r.get('question') else '', max(2, most))] if fresh(r) else [])
        end = []
        for title, items, more in (('STOPPED', by['stopped'], ''),
                                   ('NEW', by['new'], 'The list says "Needs input", because it waits for a first message. Write only when you want to.')):
            if items:
                title = f'{title} ({len(items)}):'
                end += [x.replace(title, f'{BOLD}{title}{END}') for x in wrap(' '.join([title, ' · '.join(name(r) for r in items)]), columns, '', 2)] + wrap(more, columns) + ['']
        if by['working']:
            body.append(f'{BOLD}WORKING ({len(by["working"])}){END}')
            now_doing = [f'• {cut(name(r), 48)}: {one_line(r.get("detail") or "starting")}' for r in by['working']]
            full = [x for line in now_doing for x in wrap(line, columns, '', 3, hang='   ')]
            body.extend((full if len(body) + len(full) + len(end) < lines - 5 else [cut(line, columns - 1) for line in now_doing]) + [''])
        return (body + end)[:-1]

    pages = [build(*x) for x in [(3, 99), (2, 99), (1, 99)] + [(1, n) for n in range(len(by['done']) - 1, -1, -1)]]
    body = next((x for x in pages if len(x) <= lines - 5), pages[-1])
    # the row: the total, then each type, the most important first, because a small window cuts the end
    row = f'{len(rows)}: ' + ', '.join(numbers([k for k in by if by[k] or k in ('needs', 'done', 'working')]))
    return page(f'All Claude sessions at {now.astimezone():%H:%M} · {BACK}', body, row, 70)


def session_names():
    """{session id: name} of the sessions in the list."""
    names = {}
    for p in glob.glob(glob.escape(paths.JOBS) + '/*/state.json'):
        try:
            with open(p, encoding='utf-8') as f:
                d = json.load(f)
            names[d.get('sessionId')] = clean(d.get('name') or '')
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    return names


def helpers(session, now):
    """[(task, start)] of the subagents that work for this session now. At the end of a subagent, Claude Code adds "finished" to its small file.
    It does not do that inside a workflow, so there an answer in the last 5 minutes counts."""
    found = []
    for path in glob.glob(f'{glob.escape(paths.PROJECTS)}/*/{glob.escape(str(session))}/subagents/**/agent-*.meta.json', recursive=True):
        try:
            quiet = now.timestamp() - os.path.getmtime(path[:-len('.meta.json')] + '.jsonl')
            if quiet > (300 if '/workflows/' in path else 3600):        # ended from outside, for example by a restart of the Mac
                continue
            with open(path, encoding='utf-8') as f:
                d = json.load(f)
            if not d.get('finished'):
                found.append((d.get('description') or 'no name', dt.datetime.fromtimestamp(os.path.getmtime(path), dt.timezone.utc)))
        except (OSError, ValueError, AttributeError):
            continue
    return sorted(found, key=lambda x: x[1])


def session_name(event):
    """Name of a session in a terminal window: its title in the transcript, else its folder."""
    name = event.get('session_title') or ''
    try:
        with open(os.path.expanduser(event.get('transcript_path') or ''), 'rb') as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - 400000))
            found = re.findall(rb'"(?:aiTitle|customTitle)":"((?:[^"\\]|\\.)*)"', f.read())
        name = name or json.loads(b'"' + found[-1] + b'"')
    except (OSError, IndexError, ValueError):
        pass
    return clean(name or os.path.basename(event.get('cwd') or '')) or 'Claude Code'
