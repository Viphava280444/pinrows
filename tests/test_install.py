"""install.sh with a small false project as the source."""
import os
import subprocess

from tests.base import ROOT, Case


class Install(Case):
    def setUp(self):
        super().setUp()
        self.env = {'HOME': self.home, 'PATH': os.environ['PATH'], 'PINROWS_SOURCE': self.home + '/source', 'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_NOSYSTEM': '1',
                    **{f'GIT_{who}_{what}': 'test@example.com' for who in ('AUTHOR', 'COMMITTER') for what in ('NAME', 'EMAIL')}}
        self.git('init', '--quiet', self.home + '/source')
        for version in ('0.2.0', '0.10.0'):
            self.release(version)

    def git(self, *words):
        return subprocess.run(['git', *words], capture_output=True, text=True, check=True, env=self.env).stdout.strip()

    def release(self, version):
        self.program('../source/bin/pinrows', f'#!/bin/sh\necho "{version} $*"\n')
        self.git('-C', self.home + '/source', 'add', '.')
        self.git('-C', self.home + '/source', 'commit', '--quiet', '-m', version)
        self.git('-C', self.home + '/source', 'tag', 'v' + version)

    def install(self, code=0, script=None, **env):
        with open(ROOT + '/install.sh', encoding='utf-8') as f:
            r = subprocess.run(['bash'], input=script or f.read(), capture_output=True, text=True, env=dict(self.env, **env), timeout=60)      # as `curl | bash` does it
        self.assertEqual(r.returncode, code, r.stderr)
        return r.stdout + r.stderr

    def run_link(self):
        return subprocess.run([self.home + '/.local/bin/pinrows', 'page'], capture_output=True, text=True).stdout

    def test_the_newest_release(self):
        out = self.install()
        self.assertIn(f'pinrows 0.10.0 is in {self.home}/.pinrows\n\n  {self.home}/.pinrows/bin/pinrows up  ', out)
        self.assertIn('\n  export PATH="$HOME/.local/bin:$PATH"\n', out)
        self.assertEqual(self.run_link(), '0.10.0 page\n')

    def test_the_short_name(self):
        out = self.install(PATH=f'{self.home}/.local/bin:{self.env["PATH"]}')
        self.assertIn('\n  pinrows up  ', out)
        self.assertNotIn('export PATH', out)

    def test_an_update(self):
        self.install()
        self.write('.pinrows/.DS_Store', '')
        self.release('0.11.0')
        self.assertIn('pinrows 0.11.0 is in ', self.install())
        self.assertEqual(self.run_link(), '0.11.0 page\n')
        self.write('.claude/pinrows/rows.json', '{}')
        self.release('1.0.0')
        self.assertEqual(self.install(), f'pinrows 1.0.0 is in {self.home}/.pinrows\n\n1.0.0 up\n')      # your rows get the new version too

    def test_your_files_stay(self):
        self.install()
        self.release('0.11.0')
        place = self.write('.pinrows/bin/pinrows', '#!/bin/sh\necho mine\n')
        self.assertIn('You changed files in ', self.install(1))
        self.assertEqual(self.run_link(), 'mine\n')
        self.git('-C', self.home + '/.pinrows', 'checkout', '--quiet', place)
        os.remove(self.home + '/.local/bin/pinrows')
        self.program('../.local/bin/pinrows', '#!/bin/sh\necho another\n')
        out = self.install()
        self.assertIn('because it is another program', out)
        self.assertNotIn('export PATH', out)
        self.assertEqual(self.run_link(), 'another\n')

    def test_what_cannot_work_changes_nothing(self):
        self.write('.pinrows/notes.txt', 'mine')
        self.assertIn('it is not a clone of pinrows', self.install(1))
        self.assertEqual(os.listdir(self.home + '/.pinrows'), ['notes.txt'])
        os.rename(self.home + '/.pinrows', self.home + '/moved')
        with open(ROOT + '/install.sh', encoding='utf-8') as f:
            half = f.read().rsplit('main "$@"', 1)[0]
        self.assertEqual((self.install(script=half), os.path.exists(self.home + '/.pinrows')), ('', False))       # a download that broke off
        self.program('python3', '#!/bin/sh\nexit 1\n')
        self.assertIn('needs Python 3.9 or newer', self.install(1, PATH=f'{self.home}/bin:{self.env["PATH"]}'))
        self.git('init', '--quiet', self.home + '/empty')
        self.assertIn('I found no release in ', self.install(1, PINROWS_SOURCE=self.home + '/empty'))
