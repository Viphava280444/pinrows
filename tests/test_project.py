"""The examples, the command line and the files of the project."""
import os
import re
import subprocess
import sys

from pinrows import __version__, cli
from tests.base import ROOT, Case, row


class Examples(Case):
    def run_example(self, name, *words):
        env = dict(os.environ, HOME=self.home, PATH=f'{self.home}/bin:/usr/bin:/bin')
        r = subprocess.run([f'{ROOT}/examples/{name}', *words], capture_output=True, text=True, env=env, timeout=20)
        self.assertEqual((r.returncode, r.stderr), (0, ''))
        return r.stdout.rstrip('\n')

    def test_pull_requests(self):
        for script, want in (('printf "• shop: Fix login\\n  https://x\\n• api: Add a test\\n  https://y\\n"', '🟨 2 to review'), ('true', '🟦 nothing to review'),
                             ('echo "not signed in" >&2; exit 4', '⬛ no answer from gh')):
            self.program('gh', '#!/bin/sh\n' + script + '\n')
            self.assertEqual(row(self.run_example('pull-requests.sh')), want)

    def test_todo(self):
        place = self.write('todo.md', '# Monday\n- [ ] Write the *test*\n- [x] Old\n  - [ ] Call the bank\n')
        self.assertEqual(row(self.run_example('todo.sh', place)), '🟨 2 open: Write the *test*')
        self.write('todo.md', '- [x] Old\n')
        self.assertEqual(row(self.run_example('todo.sh')), '🟦 all done')
        self.write('todo.md', '\t- [ ] a\n* [ ] b\n+ [ ] c\n1. [ ] d\n2) [ ] e\r\nnot - [ ] f\n')
        self.assertTrue(row(self.run_example('todo.sh')).startswith('🟨 5 open: a'))
        for place in ('/missing', self.home):
            self.assertEqual(row(self.run_example('todo.sh', place)), '⬛ no task file')

    def test_website(self):
        for answer, want in (('200 0.231', '🟦 up · 0.231s'), ('503 0.1', '🟥 error 503 · '), ('curl: (6) Could not resolve host\\n000 0.0', '🟥 no answer · ')):
            self.program('curl', f'#!/bin/sh\nprintf "{answer}"\n')
            self.assertTrue(row(self.run_example('website.sh', 'https://example.com')).startswith(want))


class CommandLine(Case):
    def test_words(self):
        for words, code, part in ((['--version'], 0, __version__), ([], 0, 'pinrows up [FOLDER]'), (['page', 'nothing'], 1, 'does not know this: page nothing'), (['look'], 1, 'does not know this'),
                                  (['up', '--help'], 1, 'pinrows down'), (['up', '/no such folder'], 1, 'There is no folder /no such folder')):
            with self.subTest(str(words)):
                env = {k: v for k, v in os.environ.items() if k != 'CLAUDE_CONFIG_DIR'}
                r = subprocess.run([ROOT + '/bin/pinrows', *words], capture_output=True, text=True, env=dict(env, HOME=self.home, PINROWS_CLAUDE=self.program('claude', '#!/bin/sh\necho "[]"\n')))
                self.assertEqual(r.returncode, code)
                self.assertIn(part, r.stdout + r.stderr)
                self.assertNotIn('Traceback', r.stderr)

    def test_a_page_that_cannot_read_says_so(self):
        env = dict(os.environ, HOME=self.home, PINROWS_CLAUDE=self.program('claude', '#!/bin/sh\necho "old version" >&2; exit 1\n'))
        env.pop('CLAUDE_CONFIG_DIR', None)
        out = subprocess.run([ROOT + '/bin/pinrows', 'page', 'summary'], capture_output=True, text=True, env=env).stdout.rstrip('\n')
        self.assertIn('old version', out)
        self.assertRegex(row(out), r'^⬛ no answer · tried \d\d:\d\d$')

    def test_every_page_has_a_test_row(self):
        with open(ROOT + '/rows.conf', encoding='utf-8') as f:
            self.assertEqual(sorted(re.findall(r'(?m)^ *\d+ .*pinrows page (\w+)', f.read())), sorted(cli.PAGES))


class Project(Case):
    def read(self, name):
        with open(f'{ROOT}/{name}', encoding='utf-8') as f:
            return f.read()

    def test_version(self):
        self.assertEqual(re.search(r'(?m)^## (\d+\.\d+\.\d+)', self.read('CHANGELOG.md'))[1], __version__)

    def test_links_in_the_documents(self):
        for name in ('README.md', 'CONTRIBUTING.md', 'SECURITY.md'):
            for link in re.findall(r'(?:\]\(|src="|srcset="|href=")(?!https?:|#|mailto:|\.\./\.\./)([^)"#]+)', self.read(name)):
                with self.subTest(f'{name}: {link}'):
                    self.assertTrue(os.path.exists(f'{ROOT}/{link}'))

    def test_commands_in_the_documents(self):
        known = set(re.findall(r'(?m)^  pinrows (\w+)', cli.HELP))
        for name in ('README.md', 'CONTRIBUTING.md', 'SECURITY.md'):
            with self.subTest(name):
                code = ' '.join(re.findall(r'(?s)```.*?```|`[^`\n]+`', self.read(name)))
                self.assertEqual(set(re.findall(r'\bpinrows (\w+)', code)) - known, set())

    def test_only_the_standard_library(self):
        for name in os.listdir(ROOT + '/pinrows'):
            if name.endswith('.py') and hasattr(sys, 'stdlib_module_names'):
                for module in re.findall(r'(?m)^(?:import|from) (\w+)', self.read('pinrows/' + name)):
                    with self.subTest(f'{name}: {module}'):
                        self.assertIn(module, sys.stdlib_module_names)
