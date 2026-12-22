import contextlib
import io
import json
import os
import re
import subprocess
import sys

from pinrows import look, paths
from tests.base import ROOT, Case

OTHER = {'hooks': [{'type': 'command', 'command': 'say done'}]}
YOURS = {'model': 'opus', 'hooks': {'Stop': [OTHER], 'PreToolUse': [dict(OTHER, matcher='Bash')]}, 'permissions': {'allow': ['Bash(ls:*)']}}


class Settings(Case):
    def do(self, action):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            action()
        return out.getvalue()

    def now(self):
        with open(paths.SETTINGS, encoding='utf-8') as f:
            return json.load(f)

    def test_on_and_off_give_back_your_file(self):
        self.write('.claude/settings.json', YOURS)
        self.do(look.on)
        found = self.now()
        self.assertEqual((found['model'], found['permissions'], found['hooks']['PreToolUse'], found['hooks']['Stop'][0]), ('opus', YOURS['permissions'], YOURS['hooks']['PreToolUse'], OTHER))
        self.assertEqual([len(found['hooks'][x]) for x in ('Stop', 'Notification')], [2, 1])
        self.assertTrue(found['statusLine']['command'].endswith('/bin/pinrows statusline'))
        self.assertIn('is on already', self.do(look.on))
        self.assertEqual(self.now(), found)
        self.do(look.off)
        self.assertEqual(self.now(), YOURS)
        self.assertIn('is off already', self.do(look.off))

    def test_off_gives_back_the_same_bytes(self):
        yours = '{\t"model": "opus", "model":\t"sonnet",\r\n\t"permissions": {"allow": ["Bash(~/.pinrows/bin/pinrows:*)"]}, "hooks": {"Stop": []}, "statusLine": null}'
        self.write('.claude/settings.json', yours)
        for _ in range(2):
            self.do(look.on)
            self.assertNotIn('you changed it', self.do(look.off))
            with open(paths.SETTINGS, newline='') as f:
                self.assertEqual(f.read(), yours)
        self.assertEqual(os.listdir(paths.OWN), [])                       # the copy can hold keys, so it goes
        self.do(look.on)
        self.write('.claude/settings.json', dict(self.now(), theme='dark'))
        self.do(look.on)
        self.do(look.off)                                                  # you changed something since then, and that stays
        self.assertEqual((self.now()['theme'], self.now()['model'], 'pinrows banner' in json.dumps(self.now())), ('dark', 'sonnet', False))
        with open(paths.OWN + '/' + look.COPY, newline='') as f:
            self.assertEqual(f.read(), yours)

    def test_an_entry_that_you_changed(self):
        self.do(look.on)
        self.write('.claude/settings.json', json.dumps(self.now()).replace('pinrows banner', 'pinrows banner 2>/dev/null'))
        self.do(look.on)
        self.assertEqual([len(x) for x in self.now()['hooks'].values()], [1, 1])      # not two banners for one event
        self.assertIn('One entry with pinrows stays', self.do(look.off))

    def test_a_command_of_yours_that_calls_pinrows(self):
        """Only an entry exactly as pinrows writes it is from pinrows."""
        yours = {'statusLine': {'type': 'command', 'command': 'tee ~/last.json | ~/.pinrows/bin/pinrows statusline'},
                 'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': x}]} for x in ('~/log.sh; ~/.pinrows/bin/pinrows banner', 'say "/bin/pinrows banner')]}}
        self.write('.claude/settings.json', yours)
        self.do(look.off)
        self.assertEqual(self.now(), yours)
        self.do(look.on)
        self.assertEqual(self.now()['statusLine'], yours['statusLine'])
        self.assertEqual(self.now()['hooks']['Stop'][:2], yours['hooks']['Stop'])
        for command, ours in (('/x/bin/pinrows banner', True), ("'/x y/bin/pinrows' banner", True), ('/x/bin/pinrows  banner', False), ('/x/bin/pinrows banner # mine', False), ('/x/bin/pinrows statusline', False)):
            with self.subTest(command):
                self.assertEqual(look.is_ours({'command': command}, 'banner'), ours)

    def test_a_file_that_nobody_can_write(self):
        self.write('.claude/settings.json', YOURS)
        os.chmod(paths.SETTINGS, 0o444)
        with self.assertRaisesRegex(paths.Problem, 'I changed nothing: this file is read-only'):
            self.do(look.on)
        os.chmod(paths.SETTINGS, 0o644)
        self.write('.claude/settings.json', '{"name": "\\ud83d"}')
        with self.assertRaisesRegex(paths.Problem, 'I changed nothing: '):
            self.do(look.on)
        self.assertEqual((self.now(), sorted(os.listdir(paths.CONFIG))), ({'name': '\ud83d'}, ['jobs', 'pinrows', 'projects', 'settings.json']))

    def test_no_settings_file(self):
        self.do(look.on)
        self.assertEqual(sorted(self.now()), ['hooks', 'statusLine'])
        self.do(look.off)
        self.assertEqual(self.now(), {})

    def test_your_own_status_line_stays(self):
        yours = {'statusLine': {'type': 'command', 'command': '~/my-line.sh'}}
        self.write('.claude/settings.json', yours)
        self.assertIn('I keep it', self.do(look.on))
        self.assertEqual(self.now()['statusLine'], yours['statusLine'])
        self.do(look.off)
        self.assertEqual(self.now(), yours)

    def test_an_entry_from_an_older_folder_is_replaced(self):
        old = {'hooks': [{'type': 'command', 'command': "'/old place/bin/pinrows' banner", 'timeout': 10}]}
        self.write('.claude/settings.json', {'hooks': {'Stop': [old, {'matcher': '', 'hooks': OTHER['hooks'] + old['hooks']}]}})
        self.do(look.on)
        self.assertNotIn('old place', json.dumps(self.now()))
        self.assertEqual(self.now()['hooks']['Stop'][0], dict(OTHER, matcher=''))

    def test_a_broken_file_stays_as_it_is(self):
        for content in ('{"model": "opus",}', '[]', '{"hooks": []}', '{"hooks": {"Stop": [{"hooks": 5}]}}', '// a comment\n{}'):
            with self.subTest(content):
                self.write('.claude/settings.json', content)
                for action in (look.on, look.off):
                    with self.assertRaisesRegex(paths.Problem, 'I changed nothing'):
                        action()
                with open(paths.SETTINGS) as f:
                    self.assertEqual(f.read(), content)

    def test_link_mode_backup_and_letters(self):
        real = self.write('dotfiles/settings.json', '{"language": "日本語"}')
        os.chmod(real, 0o600)
        os.symlink(real, paths.SETTINGS)
        self.do(look.on)
        self.assertTrue(os.path.islink(paths.SETTINGS))
        self.assertEqual(oct(os.stat(real).st_mode)[-3:], '600')
        with open(real, encoding='utf-8') as f:
            self.assertIn('日本語', f.read())
        self.assertEqual(os.listdir(self.home + '/dotfiles'), ['settings.json'])          # the copy can hold keys, so it is not in the repository
        self.assertEqual(oct(os.stat(paths.OWN + '/' + look.COPY).st_mode)[-3:], '600')
        self.do(look.off)
        with open(real, encoding='utf-8') as f:
            self.assertEqual(f.read(), '{"language": "日本語"}')


class Banner(Case):
    def note(self, kind, message='x'):
        return look.banner({'hook_event_name': 'Notification', 'notification_type': kind, 'message': message, 'cwd': '/x/shop'})

    def stop(self, text, **more):
        return look.banner(dict({'hook_event_name': 'Stop', 'last_assistant_message': text, 'cwd': '/x/shop'}, **more))

    def test_events(self):
        self.table(lambda found: found, [
            ('a background session finished: only a sound', (self.note('agent_completed', 'fix login finished'),), ('✅', '', None)),
            ('a background session failed', (self.note('agent_completed', 'fix login failed'),), ('❌', '', None)),
            ('a question', (self.note('agent_needs_input'),), ('❓', '', None)), ('a permission', (self.note('permission_prompt'),), ('❓', '', None)),
            ('a reminder is silent', (self.note('idle_prompt'),), None), ('an unknown event is silent', (self.note('new_type'),), None),
            ('a turn ends', (self.stop('result: 2 files changed'),), ('✅', 'shop', '2 files changed')),
            ('a turn ends with a question', (self.stop('All built.\n\nWant me to push it?'),), ('❓', 'shop', 'Want me to push it?')),
            ('a helper still works', (self.stop('Waiting.', background_tasks=[{'type': 'subagent'}]),), None),
            ('a server that runs does not hide the end', (self.stop('Done now.', background_tasks=[{'type': 'shell'}]),), ('✅', 'shop', 'Done now.'))])

    def test_the_name_comes_from_the_conversation(self):
        place = self.write('talk.jsonl', '{"aiTitle":"First"}\n{"customTitle":"Fix the \\"login\\" page"}\n')
        self.assertEqual(self.stop('Done.', transcript_path=place)[1], 'Fix the "login" page')

    def test_a_banner_is_one_clean_sequence(self):
        evil = ('✅', 'a;b\x1b]52;c;x\x07', 'two\nlines \x1b[31mred\x07 ' + 'w' * 500)
        found = json.loads(look.send(evil, 'ghostty'))['terminalSequence']
        self.assertTrue(re.fullmatch(r'\x1b\]777;notify;[^;\x00-\x1f\x7f-\x9f]+;[^\x00-\x1f\x7f-\x9f]+\x07', found))
        self.assertLess(len(found.encode()), 1000)
        self.assertEqual(json.loads(look.send(('✅', 'a', 'b'), 'iTerm.app'))['terminalSequence'], '\x1b]9;✅ a: b\x07')

    def test_macos_gets_the_texts_as_arguments(self):
        calls = []
        self.use(look, background=lambda *words: calls.append(words))
        look.send(('✅', 'shop', 'He said "stop" & $(date).'), 'Apple_Terminal')
        self.assertEqual(calls[0][-2:], ('✅ shop', 'He said "stop" & $(date).'))

    def hook(self, event, **env):
        e = {k: v for k, v in os.environ.items() if k != 'CLAUDE_JOB_DIR'}
        e.update({'TERM_PROGRAM': 'ghostty', 'CLAUDE_CODE_ENTRYPOINT': 'cli', 'HOME': self.home}, **env)
        # the launcher itself, but without a sound
        code = "import sys; sys.path.insert(0, %r); from pinrows import look; look.background = lambda *w: None; look.banner_main()" % ROOT
        r = subprocess.run([sys.executable, '-B', '-c', code], input=event if isinstance(event, str) else json.dumps(event), capture_output=True, text=True, env=e)
        return r.returncode, r.stdout.strip(), r.stderr

    def test_the_hook(self):
        end = {'hook_event_name': 'Stop', 'last_assistant_message': 'He said "stop" & $(date).', 'cwd': '/x/shop'}
        code, out, err = self.hook(end)
        self.assertEqual((code, json.loads(out)['terminalSequence'], err), (0, '\x1b]777;notify;✅ shop;He said "stop" & $(date).\x07', ''))
        self.assertEqual(self.hook(end, CLAUDE_JOB_DIR='/x'), (0, '', ''))                       # a background session
        self.assertEqual(self.hook(end, CLAUDE_CODE_ENTRYPOINT='sdk-cli'), (0, '', ''))          # claude -p
        self.assertEqual(self.hook({'hook_event_name': 'Notification', 'notification_type': 'agent_completed', 'message': 'a finished'}), (0, '', ''))
        code, out, err = self.hook('{"broken": ')
        self.assertEqual((code, out, 'pinrows banner' in err), (0, '', True))                    # it never disturbs the session


class StatusLine(Case):
    def test_all_fields(self):
        found = re.sub(r'\x1b\[\d*m', '', look.statusline({
            'model': {'display_name': 'Opus 5.6'}, 'workspace': {'current_dir': self.home}, 'cost': {'total_cost_usd': 1.2, 'total_lines_added': 10, 'total_lines_removed': 2},
            'context_window': {'used_percentage': 31, 'total_input_tokens': 62027}, 'rate_limits': {'five_hour': {'used_percentage': 42.4, 'resets_at': 1797999600},
                                                                                                   'seven_day': {'used_percentage': 74, 'resets_at': 1798304400}}}))
        self.assertEqual(found, f'Opus 5.6 │ {os.path.basename(self.home)} │ $1.20 │ +10/-2 │ ctx 31% 62k\n'
                                '5-hour limit 42% used, resets 23:20 │ weekly limit 74% used, resets Sat 26 Dec 12:00')

    def test_missing_fields_and_colors(self):
        self.assertIn('Claude', look.statusline({}))
        self.assertNotIn('limit', look.statusline({'rate_limits': {'five_hour': None}, 'context_window': {'used_percentage': None}}))
        self.assertEqual([look.level(x) for x in (49, 50, 79, 80)], [look.GREEN, look.YELLOW, look.YELLOW, look.RED])

    def test_the_command(self):
        for text in ('{}', 'broken', '[]', ''):
            r = subprocess.run([ROOT + '/bin/pinrows', 'statusline'], input=text, capture_output=True, text=True, cwd=self.home)
            self.assertEqual((r.returncode, r.stderr, 'Claude' in r.stdout), (0, '', True))
