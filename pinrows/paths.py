"""Where Claude Code keeps its files, and where pinrows keeps its own.

Other modules read these names at the moment of use (`paths.JOBS`), so a test can point them to a false folder.
"""
import os
import shutil

HOME = os.path.expanduser('~')
ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
PROGRAM = os.path.join(ROOT, 'bin', 'pinrows')

_other = os.environ.get('CLAUDE_CONFIG_DIR')            # Claude Code moves all its files when this is set
CONFIG = _other or os.path.join(HOME, '.claude')
ACCOUNT = os.path.join(_other or HOME, '.claude.json')  # plan and last usage answer. Not an official interface
SETTINGS = os.path.join(CONFIG, 'settings.json')
JOBS = os.path.join(CONFIG, 'jobs')                     # short texts of background sessions. Not an official interface
PROJECTS = os.path.join(CONFIG, 'projects')             # the conversations
OWN = os.path.join(CONFIG, 'pinrows')                   # everything that pinrows writes, except two entries in settings.json


class Problem(Exception):
    """Something that the user can fix. The text says how."""


def claude():
    """The Claude Code program. PINROWS_CLAUDE can name another one."""
    places = (os.environ.get('PINROWS_CLAUDE'), shutil.which('claude'), HOME + '/.local/bin/claude', '/opt/homebrew/bin/claude', '/usr/local/bin/claude')
    for place in places:
        if place and os.path.exists(place):
            return place
    raise Problem('I cannot find the program `claude`. Install Claude Code, or put the program on your PATH.')


def own(name):
    """A file in the folder of pinrows. Only you can read that folder."""
    os.makedirs(OWN, mode=0o700, exist_ok=True)
    return os.path.join(OWN, name)
