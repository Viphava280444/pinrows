import contextlib
import io
import json
import os
import re
import shlex
import signal
import subprocess
import time
from unittest import mock

from pinrows import paths, rows
from tests.base import ROOT, Case, in_terminal

FAKE = r'''#!/usr/bin/env python3
"""A false Claude Code that keeps its list in a file and writes down each call."""
import json, os, sys
home, words = os.path.dirname(os.path.dirname(os.path.abspath(__file__))), sys.argv[1:]
place = home + '/list.json'
rows = json.load(open(place)) if os.path.exists(place) else []
if words[0] == 'agents':
    print(json.dumps(rows)); sys.exit()
with open(home + '/calls.txt', 'a') as f:
    f.write(json.dumps(words) + '\n')
if words[0] == '--bg':
    if 'untrusted' in os.getcwd():
        sys.exit('Workspace not trusted.')
    with open(home + '/ids.txt', 'a+') as f:
        f.seek(0); number = len(f.read()); f.write('x')
    rows.append({'id': f'{number:08x}', 'name': words[2], 'state': 'working', 'cwd': os.getcwd(), 'startedAt': len(rows)})
    print(f'backgrounded · {number:08x} · {words[2]}\n  claude agents    list sessions')
elif words[0] == 'respawn':
    for r in rows:
        r['state'] = 'working' if r.get('id') == words[1] else r['state']
elif words[0] == 'rm':
    rows = [r for r in rows if r.get('id') != words[1]]
json.dump(rows, open(place, 'w'))
'''


class Config(Case):
    def test_the_rows_of_the_project(self):
        self.use(rows.sys, platform='darwin')
        found = rows.config()
        self.assertEqual(list(found), ['⚡ WEEKLY USAGE', '💵 TOKENS THIS WEEK', '📚 TOKENS IN TOTAL', '🤖 AGENTS WORKING NOW', '📋 SUMMARY', '💻 MAC HEALTH'])
        self.assertTrue(found['📋 SUMMARY'].endswith("loop.sh --watch 60 'pinrows page summary'"))
        self.assertTrue(found['💻 MAC HEALTH'].endswith("loop.sh 60 'pinrows page mac'"))
        self.use(rows.sys, platform='linux')
        self.assertNotIn('💻 MAC HEALTH', rows.config())

    def test_your_own_file(self):
        self.write('.claude/pinrows/rows.conf', "# mine\n\n 30 | 🔀 A | echo 'it'\"'\"'s' | tr a-z A-Z\n")
        self.assertEqual(rows.config()['🔀 A'].count('| tr a-z A-Z'), 1)
        out = subprocess.run(['/bin/bash', '-c', rows.config()['🔀 A'].replace(rows.LOOP, 'printf "%s\\n"', 1)], capture_output=True, text=True).stdout
        self.assertEqual(out, "30\necho 'it'\"'\"'s' | tr a-z A-Z\n")            # the job gets your command as one word

    def test_a_bad_line_says_where(self):
        for line in ('60 | no command', 'x | NAME | echo', '0 | NAME | echo', ' | NAME | echo', '60 |  | echo', '60 | -rf | echo', '5 | A | echo\n5 | A | echo', '² | NAME | echo'):
            with self.subTest(line):
                self.write('.claude/pinrows/rows.conf', line)
                with self.assertRaisesRegex(paths.Problem, r'rows\.conf, line [12]: '):
                    rows.config()
        with open(paths.OWN + '/rows.conf', 'wb') as f:
            f.write(b'60 | caf\xe9 | echo')
        with self.assertRaisesRegex(paths.Problem, r'I cannot read .*rows\.conf'):
            rows.config()

    def test_files_from_other_editors(self):
        self.write('.claude/pinrows/rows.conf', '\ufeff060|two \t spaces|echo a\r\n\r\n')
        self.assertEqual(rows.config(), {'two spaces': f"{rows.LOOP} 60 'echo a'"})


class Rows(Case):
    def setUp(self):
        super().setUp()
        self.use(paths, claude=lambda: self.home + '/bin/claude')
        self.program('claude', FAKE)
        self.use(rows, loops=lambda: {' '.join(shlex.split(x)) for x in rows.config().values()})       # each row has its loop
        for name in ('trusted', 'untrusted'):
            os.makedirs(f'{self.home}/{name}')
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.home + '/trusted')
        self.conf('10 | A | echo a', '10 | B | echo b', '10 | C | echo c')

    def conf(self, *lines):
        self.write('.claude/pinrows/rows.conf', '\n'.join(lines) + '\n')

    def do(self, action, *words):
        """(what it printed, the calls that it made)"""
        calls = self.write('calls.txt', '')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            action(*words)
        with open(calls) as f:
            return out.getvalue(), [json.loads(x) for x in f]

    def listed(self, change=None):
        with open(self.home + '/list.json') as f:
            found = json.load(f)
        if change is not None:
            self.write('list.json', change(found))
        return [r['name'] for r in found]

    def test_up_twice(self):
        out, calls = self.do(rows.up)
        self.assertEqual((out.count('started  '), 'ctrl+t' in out, self.listed()), (3, True, ['A', 'B', 'C']))
        self.assertEqual(calls[0], ['--bg', '--name', 'A', '--exec', f"{rows.LOOP} 10 'echo a'"])
        out, calls = self.do(rows.up)
        self.assertEqual((out.count('runs already'), 'ctrl+t' in out, calls), (3, False, []))

    def test_a_stopped_row_keeps_its_place_and_a_lost_one_is_new(self):
        self.do(rows.up)
        self.listed(lambda found: [dict(found[0], state='stopped'), found[2]])
        out, calls = self.do(rows.up)
        self.assertEqual([c[0] for c in calls], ['respawn', '--bg'])
        self.assertEqual(calls[0], ['respawn', '00000000'])
        self.assertEqual(calls[1][2], 'B')

    def test_an_update_starts_the_rows_again_in_their_place(self):
        self.do(rows.up)
        with open(self.home + '/.claude/pinrows/rows.json') as f:
            before = f.read()
        self.write('.claude/pinrows/rows.json', before.replace('"loop": "', '"loop": "old'))
        out, calls = self.do(rows.up)
        self.assertEqual((out.count('started again'), calls), (3, [['respawn', '00000000'], ['respawn', '00000001'], ['respawn', '00000002']]))
        self.assertEqual(self.do(rows.up)[1], [])

    def test_a_row_that_cannot_start_again_is_not_there_two_times(self):
        self.do(rows.up)
        self.listed(lambda found: [dict(r, state='failed') for r in found])
        self.program('claude', FAKE.replace("words[0] == 'respawn'", "words[0] == 'respawn' and sys.exit(1)"))
        out, calls = self.do(rows.up)
        self.assertEqual([c[0] for c in calls], ['respawn', 'rm', '--bg'] * 3)
        self.assertEqual(self.listed(), ['A', 'B', 'C'])

    def test_a_dead_row_that_the_list_calls_working(self):
        self.do(rows.up)
        self.use(rows, loops=lambda: {f'{rows.LOOP} 10 echo b'})
        self.assertEqual(self.do(rows.up)[1], [['respawn', '00000000'], ['respawn', '00000002']])

    def test_your_job_with_the_same_name_at_the_same_time(self):
        """Your job appears in the list between the start of the row and the look into the list."""
        self.program('claude', FAKE.replace("json.dump(rows,", "if words[0] == '--bg': rows.insert(0, dict(rows[-1], id='yours' + rows[-1]['id']))\njson.dump(rows,"))
        self.do(rows.up)
        self.do(rows.down)
        self.assertEqual(sorted(self.listed()), ['A', 'B', 'C'])
        with open(self.home + '/list.json') as f:
            self.assertEqual(sorted(r['id'] for r in json.load(f)), ['yours00000000', 'yours00000001', 'yours00000002'])

    def test_an_answer_in_another_form(self):
        self.program('claude', FAKE.replace("'backgrounded · {number:08x} · {words[2]}", "'Started {words[2]} as {number:08x}"))
        self.do(rows.up)
        self.assertEqual([r['id'] for r in rows.started().values()], ['00000000', '00000001', '00000002'])

    def test_an_answer_without_an_id_stops_at_once(self):
        self.program('claude', FAKE.replace('· {number:08x} ·', '· ·'))
        with self.assertRaisesRegex(paths.Problem, 'I do not find its id'):
            self.do(rows.up)
        self.assertEqual(self.listed(), ['A'])

    def test_a_row_that_cannot_go_is_not_forgotten(self):
        self.do(rows.up)
        self.program('claude', FAKE.replace("words[0] == 'rm'", "words[0] == 'rm' and sys.exit('busy')"))
        self.conf('10 | A | echo a')
        for action in (rows.up, rows.down):
            with self.assertRaisesRegex(paths.Problem, 'did not remove the row .*busy'):
                self.do(action)
            self.assertEqual(sorted(rows.started()), ['A', 'B', 'C'])

    def test_a_changed_line_and_a_deleted_line(self):
        self.do(rows.up)
        self.conf('10 | A | echo a', '99 | B | echo b')
        out, calls = self.do(rows.up)
        self.assertEqual([c[:2] for c in calls], [['rm', '00000001'], ['rm', '00000002'], ['--bg', '--name']])
        self.assertIn('removed         C', out)
        self.assertEqual(self.listed(), ['A', 'B'])

    def test_down_never_touches_another_job(self):
        self.write('list.json', [{'id': 'yours', 'name': 'A', 'state': 'working', 'cwd': self.home + '/trusted'}])
        self.do(rows.up)
        self.assertEqual(self.listed(), ['A', 'A', 'B', 'C'])                 # your own job has the same name
        out, calls = self.do(rows.down)
        self.assertEqual([c[0] for c in calls], ['rm'] * 3)
        self.assertNotIn(['rm', 'yours'], calls)
        self.assertEqual(self.listed(), ['A'])
        self.assertEqual(self.do(rows.down), ('No row of pinrows runs.\n', []))

    def test_the_folder(self):
        os.chdir(self.home + '/untrusted')
        with self.assertRaisesRegex(paths.Problem, 'Workspace not trusted.*\n\n.*in a folder that you trust'):
            self.do(rows.up)
        os.chdir(self.home)
        with self.assertRaisesRegex(paths.Problem, 'This is your home folder'):
            self.do(rows.up)
        with self.assertRaisesRegex(paths.Problem, 'There is no folder .*/typo'):
            self.do(rows.up, self.home + '/typo')
        self.do(rows.up, self.home + '/trusted')
        self.do(rows.down)
        self.write('list.json', [{'id': 'yours', 'name': 'x', 'state': 'done', 'cwd': self.home + '/trusted'}])
        self.do(rows.up)                                                      # the folder of your last background session
        with open(self.home + '/list.json') as f:
            self.assertEqual({r['cwd'] for r in json.load(f)}, {self.home + '/trusted'})

    def test_a_folder_that_you_trust(self):
        os.chdir(self.home)
        self.write('.claude.json', {'projects': {self.home + '/untrusted': {}, self.home + '/gone': {'hasTrustDialogAccepted': True}, self.home: {'hasTrustDialogAccepted': True},
                                                 self.home + '/trusted': {'hasTrustDialogAccepted': True}}})
        self.assertIn(f'The rows run in {self.home}/trusted, because', self.do(rows.up)[0])
        for content in ('{', '[]', '{"projects": [1]}', '{"projects": {"/": null}}'):
            self.write('.claude.json', content)
            self.assertEqual(rows.folders(None, []), [])

    def edit(self, script):
        with mock.patch.dict(os.environ, VISUAL='', EDITOR=self.program('my editor', '#!/bin/sh\n' + script + '\n').replace(' ', '\\ ') + ' --wait'):
            return self.do(rows.edit)

    def test_edit(self):
        out, calls = self.edit('[ "$1" = --wait ] && echo "10 | D | echo d" >> "$2"')
        self.assertEqual(self.listed(), ['A', 'B', 'C', 'D'])
        with self.assertRaisesRegex(paths.Problem, 'rows.conf, line 5: write `seconds'):
            self.edit('echo "10 , E" >> "$2"')
        self.assertEqual(self.listed(), ['A', 'B', 'C', 'D'])

    def test_edit_the_first_time(self):
        os.remove(paths.OWN + '/rows.conf')
        self.use(rows, DEFAULT=self.write('default.conf', '10 | A | echo a\n'))
        for script in ('true', 'exit 3'):                                     # you only looked, or the editor broke
            with contextlib.suppress(paths.Problem):
                self.edit(script)
            self.assertNotIn('rows.conf', os.listdir(paths.OWN))
        with self.assertRaisesRegex(paths.Problem, 'ended with an error, so I did not change the rows'):
            self.edit('echo "10 | B | echo b" >> "$2"; exit 1')
        self.assertEqual(self.listed(), ['A'])
        self.edit('true')
        self.assertEqual(self.listed(), ['A', 'B'])

    def test_broken_memory_file(self):
        for content in ('{', '[]', '{"A": 1}', '{"A": {"id": ""}}'):
            with self.subTest(content):
                self.write('.claude/pinrows/rows.json', content)
                for action in (rows.up, rows.down):
                    with self.assertRaisesRegex(paths.Problem, 'I do not know which rows are from pinrows'):
                        self.do(action)


class Loop(Case):
    def test_a_running_loop_is_found(self):
        self.write('.claude/pinrows/rows.conf', '61 | A | echo "é 🟦"; echo \'a  b\' | cat')
        words = shlex.split(rows.config()['A'])
        self.assertNotIn(' '.join(words), rows.loops())
        job = subprocess.Popen(words, start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            job.stdout.readline()
            self.assertIn(' '.join(words), rows.loops())
        finally:
            os.killpg(job.pid, signal.SIGKILL)
            job.communicate()

    def loop(self, command, *steps, **env):
        """The last two lines that the row prints."""
        env = dict(os.environ, TERM='xterm', HOME=self.home, **env)
        out = re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '\n', in_terminal([rows.LOOP, '30', command], env, *steps))
        return [x for x in out.split('\n') if x.strip()][-2:]

    def test_the_last_line_is_the_row(self):
        found = self.loop('printf "a page\\n\\n"; type -p pinrows; echo "the row"', 'the row\n', b'typed\x03', 1.5)
        self.assertEqual(found, [ROOT + '/bin/pinrows', 'the row'])                 # keys do not print, and a command can say `pinrows`

    def test_the_page_knows_its_window(self):
        size = "python3 -c 'import os; print(os.get_terminal_size(0).columns, \"columns\")'"
        self.assertEqual(self.loop(size, '100 columns\n', 80, '80 columns\n'), ['100 columns', '80 columns'])

    def left(self, name):
        time.sleep(.5)
        return name in subprocess.run(['ps', '-axww', '-o', 'command='], capture_output=True, text=True, errors='replace').stdout.split('\n')

    def test_a_command_that_does_not_end(self):
        for command in ('echo old; sleep 71.123', 'echo old; cat'):                        # `cat` waits for a key
            self.assertEqual(self.loop(command, 'stopped after 1 s\n', PINROWS_LIMIT='1'), ['old', '⬛ stopped after 1 s'])
        self.assertEqual(self.loop('sleep 72.123 & echo fast', 'fast\n')[-1], 'fast')       # a program that stays does not hold the page
        self.assertEqual([self.left(x) for x in ('sleep 71.123', 'sleep 72.123')], [False, False])

    def test_the_command_ends_with_its_row(self):
        self.loop('sleep 73.123', 2.0, PINROWS_LIMIT='7412')
        self.assertEqual([self.left(x) for x in ('sleep 73.123', 'sleep 7412')], [False, False])
