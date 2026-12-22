"""Asks the Claude Code program. Every command here is in its official documentation."""
import json
import subprocess

from . import paths


def run(*words, folder=None, timeout=60):
    """(True if it worked, its text)"""
    try:
        r = subprocess.run([paths.claude(), *words], capture_output=True, text=True, timeout=timeout, cwd=folder, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return False, f'`claude {words[0]}` gave no answer in {timeout} seconds'
    except OSError as e:
        return False, str(e)
    return r.returncode == 0, (r.stdout if r.returncode == 0 else r.stderr + r.stdout).strip()


def listed():
    """The official list of all sessions and background jobs."""
    ok, text = run('agents', '--json', '--all', timeout=30)
    try:
        rows = json.loads(text) if ok else None
        if isinstance(rows, list):
            return [r for r in rows if isinstance(r, dict)]
    except ValueError:
        pass
    raise paths.Problem('Claude Code gives no list of its sessions. Run `claude agents --json --all` to see why. It said: ' + text[:300])
