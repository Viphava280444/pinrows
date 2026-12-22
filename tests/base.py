"""A false home folder for each test, so no test reads or writes your own files."""
import datetime as dt
import fcntl
import json
import os
import pty
import re
import select
import signal
import struct
import sys
import tempfile
import termios
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.dont_write_bytecode = True
from pinrows import paths, text  # noqa: E402

ROOT = paths.ROOT
NOW = dt.datetime(2026, 12, 22, 0, 30, tzinfo=dt.timezone.utc)
ZONE = 'America/New_York'           # NOW is Monday 21 December 19:30 there


def row(page):
    return page.split('\n')[-1]


def bare(page):
    return re.sub(r'\x1b\[\d*m', '', page)


def flat(page):
    return ' '.join(bare(page).split())


def in_terminal(words, env, *steps, columns=100):
    """The text that a program prints in a real terminal. A step is a text to wait for (at most 15 seconds), a new number of
    columns, bytes to type, or a float: seconds to wait."""
    child, fd = pty.fork()
    if child == 0:
        os.execvpe(words[0], words, env)
    out, seen = '', 0
    try:
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack('HHHH', 40, columns, 0, 0))
        for step in steps:
            if isinstance(step, bytes):
                os.write(fd, step)
            elif isinstance(step, int):
                fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack('HHHH', 40, step, 0, 0))
            else:
                end, step = (time.time() + 15, step) if isinstance(step, str) else (time.time() + step, '\0')
                while step not in out[seen:] and time.time() < end:
                    if select.select([fd], [], [], .1)[0]:
                        try:
                            out += os.read(fd, 65536).decode(errors='replace').replace('\r', '')
                        except OSError:
                            break
                seen = out.find(step, seen) + len(step) if step in out[seen:] else len(out)
    finally:
        os.kill(child, signal.SIGTERM)
        os.waitpid(child, 0)
        os.close(fd)
    return out


class Case(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = os.path.realpath(folder.name)
        config = self.home + '/.claude'
        for name in ('jobs', 'projects'):
            os.makedirs(f'{config}/{name}')
        self.use(paths, HOME=self.home, CONFIG=config, ACCOUNT=self.home + '/.claude.json', SETTINGS=config + '/settings.json', JOBS=config + '/jobs',
                 PROJECTS=config + '/projects', OWN=config + '/pinrows')
        self.window(93, 50)
        zone = mock.patch.dict(os.environ, {'TZ': ZONE})
        zone.start()
        time.tzset()
        self.addCleanup(time.tzset)
        self.addCleanup(zone.stop)

    def use(self, module, **names):
        for name, value in names.items():
            patch = mock.patch.object(module, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def window(self, columns, lines):
        from pinrows import sessions, tokens, usage, mac
        for module in (text, sessions, tokens, usage, mac):
            self.use(module, screen=lambda: (columns, lines))

    def write(self, name, content, mode='w'):
        """A file in the false home folder."""
        place = os.path.join(self.home, name)
        os.makedirs(os.path.dirname(place), exist_ok=True)
        with open(place, mode, encoding='utf-8') as f:
            f.write(content if isinstance(content, str) else json.dumps(content))
        return place

    def program(self, name, script):
        """A false program. Its text comes from a shell script."""
        place = self.write('bin/' + name, script)
        os.chmod(place, 0o755)
        return place

    def table(self, function, cases):
        """Each case is (name, arguments, result that we want)."""
        for name, arguments, want in cases:
            with self.subTest(name):
                self.assertEqual(function(*arguments), want)
