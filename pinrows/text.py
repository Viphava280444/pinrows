"""Text for a terminal: widths, short forms, and the shape of a page.

A page is a title, a body and one last line. Claude Code shows the last printed line of a background job
in its list, so the last line of a page is the text of the row.
"""
import datetime as dt
import os
import re
import unicodedata

ROW = 28            # columns of a row that you see in a window of 93 columns. A window of 122 columns shows 56
BACK = 'ctrl+z goes back to the list'
BOLD, DIM, END = '\033[1m', '\033[2m', '\033[0m'


def width(s):
    """Columns that a terminal needs for s. An emoji or a Chinese character needs 2, an accent on a letter needs none."""
    return sum(0 if c == '\u200d' or unicodedata.category(c) in ('Mn', 'Me') else 2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in s)


def clean(s, codes=False):
    """s without the characters that steer a terminal or turn the direction of the text, and without half emojis. A name or a
    question can hold text from a web page or from another person. With codes=True, the codes of a page stay: bold, dim, normal."""
    return ''.join(x if codes and x in (BOLD, DIM, END) else ''.join(c for c in x if c == '\u200d' or unicodedata.category(c) not in ('Cc', 'Cf', 'Cs', 'Zl', 'Zp'))
                   for x in (re.split(r'(\033\[[012]m)', s) if codes else [s]))


def head(s, n):
    """The longest start of s that needs at most n columns."""
    used = 0
    for i, c in enumerate(s):
        used += width(c)
        if used > n:
            return s[:i]
    return s


def cut(s, n):
    """s with at most n columns."""
    return s if width(s) <= n else head(s, n - 1).rstrip(' ·,;:') + '…'


def without_code(s):
    return re.sub(r'```.*?(```|\Z)', ' ', s, flags=re.S)


def plain(s):
    """Markdown to plain words, without control characters."""
    s = re.sub(r'\[([^\[\]]+)\]\([^()\n]+\)', r'\1', without_code(s))
    s = re.sub(r'\*\*|__|`', '', s)
    s = re.sub(r'(?m)^[ \t]*(#{1,6}|[-*])[ \t]+', '', s)
    return '\n'.join(clean(x) for x in s.split('\n'))


def one_line(s):
    return ' '.join(plain(s or '').split())


def gist(message, limit=220):
    """(kind, text) of a final message. kind: needs, failed or done.

    A background session of Claude Code ends its work with a line `result:`, `needs input:` or `failed:`, always in small
    letters at the start of a line. So "**Failed:** 0" in a test report is no failure. A question in the last paragraph wins,
    because then the session waits for you."""
    def line(word):
        m = re.search(r'(?m)^' + word + r':[ \t]*(\S.*)$', without_code(message))
        return m and cut(one_line(m[1]), limit)

    parts = [' '.join(p.split()) for p in re.split(r'\n\s*\n', plain(message).strip()) if p.strip()]
    if not parts:
        return 'done', ''
    if line('needs input'):
        return 'needs', line('needs input')
    if parts[-1].endswith('?'):
        return 'needs', cut(parts[-1], limit)
    for kind, word in (('failed', 'failed'), ('done', 'result')):
        if line(word):
            return kind, line(word)
    sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"“])', parts[0])
    first = sentences[0]
    if len(sentences) > 1 and width(first + ' ' + sentences[1]) <= limit:
        first += ' ' + sentences[1]
    return 'done', cut(first, limit)


def ago(when, now):
    minutes = max(0, int((now - when).total_seconds() // 60))
    if minutes < 60:
        return f'{minutes} min'
    return f'{minutes // 60} h' if minutes < 48 * 60 else f'{minutes // 1440} days'


def utc(s):
    """A time like 2026-01-31T12:00:00Z, or None."""
    try:
        when = dt.datetime.fromisoformat(re.sub(r'\.\d+', '', s).replace('Z', '+00:00'))
        return when if when.tzinfo else when.replace(tzinfo=dt.timezone.utc)
    except (AttributeError, TypeError, ValueError):
        return None


def screen():
    """(columns, lines) of the window that shows the page."""
    try:
        size = os.get_terminal_size(0)
        if size.columns > 20 and size.lines > 5:
            return min(size.columns, 110), size.lines
    except OSError:
        pass
    return 93, 50


def wrap(s, columns, indent='   ', lines=4, hang=None):
    """s in at most `lines` lines for a window with `columns` columns. `hang` is the indent from the second line on.
    A word that is too long for one line breaks anywhere: a link, or a text in Chinese, which has no spaces."""
    room, hang, out, line, empty = columns - 1, indent if hang is None else hang, [], indent, True
    for word in s.split():
        while word:
            space = '' if empty else ' '
            left = room - width(line + space)
            if width(word) <= left:
                line, word, empty = line + space + word, '', False
                continue
            if width(word) > room - width(hang):
                part = head(word, left) or (word[0] if empty else '')
                line, word = line + space * bool(part) + part, word[len(part):]
            out.append(line)
            line, empty = hang, True
    out += [] if empty else [line]
    if len(out) > lines:
        last = out[lines - 1]
        while width(last) > room - 2:
            last = last.rsplit(' ', 1)[0] if ' ' in last.strip() else last[:-1]
        out = out[:lines - 1] + [last + ' …']
    return out


def page(title, body, row, room_in_list=ROW):
    """Title, body and, as the last line, the row text. The body never pushes the title off the screen."""
    columns, lines = screen()
    room = lines - 5
    title, row, body = clean(title), clean(row), [clean(x, codes=True) for x in body]
    bare_lines = [re.sub(r'\033\[\d*m', '', x) for x in body]
    body = [x if width(b) < columns or '://' in b else cut(b, columns - 1) for x, b in zip(body, bare_lines)]
    if len(body) > room:
        body = body[:room - 1] + [f'{DIM}   … more than one screen{END}']
    return '\n'.join([BOLD + cut(title, columns - 1) + END, ''] + body + ['', cut(row, min(room_in_list, columns - 1))])
