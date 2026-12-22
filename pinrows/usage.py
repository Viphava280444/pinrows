"""The weekly limit of your Claude plan.

Claude Code saves its last usage answer in its own file, and running sessions renew it. This page reads that answer
first, because it costs nothing. If it is older than 15 minutes, the page asks `/usage`, at most once in 10 minutes.
`/usage` calls no model, so it uses no tokens.
"""
import datetime as dt
import json
import re

from . import claude, paths
from .text import BACK, page, screen, utc, wrap

FRESH, PAUSE, WEEK = 15, 10, 7 * 24 * 60        # minutes


def reset_text(when, now):
    """Dec 26, 12pm. Today without the date: 3:59pm"""
    when, now = when.astimezone(), now.astimezone()
    hour = f'{when:%I:%M%p}'.lstrip('0').lower().replace(':00', '')
    return hour if when.date() == now.date() else f'{when:%b} {when.day}, {hour}'


def saved(now, minutes):
    """(time, limits) from the file of Claude Code, if that answer is at most `minutes` old. A limit is [name, percent, reset]."""
    limits = []

    def add(name, percent, reset):
        when = utc(reset)
        if percent is not None and when and when > now:       # after its reset, the number is wrong
            limits.append([name, int(percent), reset_text(when, now)])

    try:
        with open(paths.ACCOUNT, encoding='utf-8') as f:
            answer = json.load(f)['cachedUsageUtilization']
        read, usage = dt.datetime.fromtimestamp(answer['fetchedAtMs'] / 1000, dt.timezone.utc), answer['utilization']
        if now - read > dt.timedelta(minutes=minutes):
            return None
        add('week', usage['seven_day']['utilization'], usage['seven_day']['resets_at'])
        if usage.get('five_hour'):
            add('5-hour', usage['five_hour']['utilization'], usage['five_hour']['resets_at'])
        for x in usage.get('limits') or []:
            model = ((x.get('scope') or {}).get('model') or {}).get('display_name')
            if model:
                add(model, x['percent'], x['resets_at'])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return (read, limits) if limits and limits[0][0] == 'week' else None


def limits_in(text):
    """The limits in the text of `/usage`."""
    limits = []
    for line in text.split('\n'):
        m = re.match(r'Current (session|week)(?: \(([^)]*)\))?: (\d+)% used', line)
        if m:
            reset = re.search(r'resets ([^(]+)', line)
            name = '5-hour' if m[1] == 'session' else 'week' if m[2] in (None, 'all models') else m[2]
            limits.append([name, int(m[3]), reset[1].strip().replace(' at ', ', ') if reset else ''])
    return sorted(limits, key=lambda x: {'week': 0, '5-hour': 1}.get(x[0], 2)) if any(x[0] == 'week' for x in limits) else []


def asked(now):
    """(time, limits) from `/usage`. It needs some seconds and 160 MB of memory, so one answer stays for 10 minutes."""
    place = paths.own('usage.json')
    try:
        with open(place, encoding='utf-8') as f:
            d = json.load(f)
        at = dt.datetime.fromtimestamp(d['at'], dt.timezone.utc)
        if dt.timedelta() <= now - at < dt.timedelta(minutes=PAUSE):
            return at, d['limits']
    except (OSError, ValueError, KeyError, TypeError):
        pass
    ok, text = claude.run('--safe-mode', '--no-session-persistence', '-p', '/usage', timeout=120)
    limits = limits_in(text) if ok and 'last-known' not in text else []        # "Showing last-known usage": no new answer
    with open(place, 'w', encoding='utf-8') as f:
        json.dump({'at': now.timestamp(), 'limits': limits}, f)
    return now, limits


def gauge(percent):
    """Five squares: blue, yellow from 50%, red from 80%. The list drops color codes, but these symbols keep their color."""
    full = min(5, int(percent / 20 + .5))
    return ('🟥' if percent >= 80 else '🟨' if percent >= 50 else '🟦') * full + '⬛' * (5 - full)


def usage(now):
    found, old = saved(now, FRESH), False
    if not found:
        found = asked(now)
        if not found[1]:                                      # an old number with its time is better than no number
            found, old = saved(now, WEEK), True
    if not found:
        note = 'Claude Code gave no plan limit. An API key has no weekly limit, so this row stays empty then: take its line out of rows.conf. ' \
               'With a Claude plan, open `claude`, type /usage and look what it says.'
        return page(f'Plan usage · {BACK}', wrap(note, screen()[0]), f'⬛ no plan limit · {now.astimezone():%H:%M}')
    read, limits = found
    clock = f'{read.astimezone():%H:%M}' if read.astimezone().date() == now.astimezone().date() else reset_text(read, now)
    names = {'week': 'This week, all models', '5-hour': 'Last 5 hours'}
    body = [f'   {names.get(name, f"This week, {name}"):26}{percent:>4}%  {gauge(percent)}' + (f'  reset {reset}' if reset else '') for name, percent, reset in limits]
    body += [''] + wrap('Blue is below 50%, yellow is from 50%, red is from 80%.', screen()[0])
    _, percent, reset = limits[0]
    row = f'{gauge(percent)} {percent}%' + (f' reset {reset}' if reset else '') + ''.join(f' · {name} {n}%' for name, n, _ in limits[1:])
    return page(f'Plan usage, read at {clock}{" (old: no newer answer)" if old else ""} · {BACK}', body,
                f'OLD {clock} · {row}' if old else f'{row} · read {clock}', 80)
