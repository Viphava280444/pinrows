import datetime as dt
import json
import os
import re

from pinrows import paths, sessions
from tests.base import NOW, Case, bare, flat, row


def s(state, name, minutes=5, **more):
    return dict({'id': name, 'name': name, 'state': state, 'updated': NOW - dt.timedelta(minutes=minutes)}, **more)


def said(text, **more):
    return json.dumps(dict({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': text}]}}, **more), separators=(',', ':')) + '\n'


class Summary(Case):
    def page(self, *rows):
        return sessions.summary(list(rows), NOW)

    def test_each_type_has_its_part(self):
        p = self.page(s('blocked', 'plan', needs='say yes or no to 1) and 2)', cwd=self.home + '/shop'), s('done', 'lag', result='The cache is **big**'),
                      s('done', 'old', 3000, result='old news'), s('working', 'api', detail='3 reviewers run'), s('stopped', 'half'), s('blocked', 'chat', new=True))
        self.assertEqual(row(p), '6: 1 needs input, 2 done, 1 working, 1 stopped, 1 new')
        for part in ('TOTAL: 6 SESSIONS 1 needs input · 0 failed · 2 done · 1 working · 1 stopped · 1 new', 'NEEDS INPUT (1)', 'DONE (2)', 'WORKING (1)', 'STOPPED (1): half',
                     'NEW (1): chat', 'say yes or no to 1) and 2)', 'Its folder is ~/shop.', 'The cache is big', 'old · 2 days ago', 'api: 3 reviewers run',
                     'The top line of the list counts them as "working".', 'Write only when you want to.'):
            with self.subTest(part):
                self.assertIn(part, flat(p))
        self.assertNotIn('old news', p)

    def test_rows(self):
        self.table(lambda *rows: row(self.page(*rows)), [
            ('no session', (), '0: 0 need input, 0 done, 0 working'),
            ('one works', (s('working', 'a'),), '1: 0 need input, 0 done, 1 working'),
            ('failed, also an old one', (s('failed', 'a'), s('failed', 'b', 3000)), '2: 0 need input, 2 failed, 0 done, 0 working')])

    def test_missing_texts(self):
        self.assertIn('NEEDS INPUT (1)', self.page({'state': 'blocked', 'waitingFor': 'dialog open'}))

    def test_folder(self):
        self.table(sessions.place, [
            ('home', (self.home, 50), '~'), ('in the home folder', (self.home + '/shop', 50), '~/shop'), ('a longer name than the home folder', (self.home + '2', 500), self.home + '2'),
            ('long', ('/one/two/three', 8), '…o/three'), ('fits', ('/one/two', 8), '/one/two')])
        self.assertIn('/deep/shop.\n', self.page(s('blocked', 'plan', cwd='/very/long' * 12 + '/deep/shop')))

    def test_a_finished_session_that_asks(self):
        p = self.page(s('done', 'a', question='Shall I push?', result='All built.'), s('done', 'b', 3000, question='Old one?'))
        self.assertIn('DONE (2), 1 ASKS YOU SOMETHING', p)
        self.assertIn('   All built.\n   Question: Shall I push?\n', p)
        self.assertNotIn('Old one', p)

    def test_a_busy_day_fits(self):
        many = [s('blocked', f'n{i}', 5 + i, needs='word ' * 60) for i in range(12)] + [s('done', f'd{i}', result='word ' * 60, question='word ' * 60) for i in range(12)] \
            + [s('working', f'w{i}', detail='word ' * 60) for i in range(12)]
        rest = [s('stopped', 'x')] * 10 + [s('failed', 'y')] * 10 + [s('blocked', 'z', new=True)] * 10
        self.assertEqual(row(self.page(*many, *rest)), '66: 12 need input, 10 failed, 12 done, 12 working, 10 stopped, 10 new')
        for columns, lines in ((93, 50), (80, 32), (60, 24)):
            self.window(columns, lines)
            p = bare(self.page(*many, *rest)).split('\n')
            self.assertLess(len(p), lines)
            self.assertLess(max(sessions.cut.__globals__['width'](x) for x in p), columns)

    def test_the_newest_results_stay(self):
        day = [dict(s('done', f'd{i}', 5 + i, result='word ' * 60), **({'question': 'Shall I? ' * 20} if i in (0, 12) else {})) for i in range(14)] \
            + [s('working', f'w{i}', detail='word ' * 60) for i in range(8)] + [s('stopped', 'x'), s('blocked', 'chat', new=True)]
        p = bare(self.page(*day))
        self.assertTrue(all(f'd{i} ·' in p for i in range(14)))
        self.assertEqual(p.count('Question: Shall I?'), 2)
        self.assertIn('d0 · 5 min ago\n   word', p)
        self.assertNotIn('d13 · 18 min ago\n   word', p)
        self.assertNotIn('more than one screen', p)


class Reading(Case):
    def test_types(self):
        self.table(sessions.group, [(str(r), (r,), want) for r, want in (
            ({'state': 'working'}, 'working'), ({'state': 'blocked'}, 'needs'), ({'state': 'done'}, 'done'), ({'state': 'failed'}, 'failed'), ({'state': 'stopped'}, 'stopped'),
            ({'status': 'waiting'}, 'needs'), ({'status': 'idle'}, 'done'), ({'state': 'blocked', 'new': True}, 'new'),
            ({'state': 'blocked', 'new': True, 'waitingFor': 'dialog open'}, 'needs'))])

    def test_question(self):
        tool = '{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Bash"}]}}\n{"type":"user","message":{"content":"the word \\"assistant\\""}}\nbroken "assistant"\n'
        self.table(lambda text: sessions.question(self.write('talk.jsonl', text)), [
            ('at the end', (said('Old question?') + said('It is built.\n\nresult: built\n\nShall I **push** it?') + tool,), 'Shall I push it?'),
            ('an older one', (said('Shall I?') + said('Done.'),), ''), ('of a helper', (said('Done.') + said('Go on?', isSidechain=True),), '')])
        self.assertEqual(sessions.question(self.home + '/missing'), '')

    def test_which_sessions_count(self):
        listed = [('row', 'working', 'x'), ('own', 'working', 'x'), ('chat', 'blocked', 'nothing'), ('waits', 'blocked', 'waits'), ('asks', 'done', 'asks'), ('cleaned', 'done', 'deleted')]
        answer = [{'id': i, 'name': i, 'state': state, 'sessionId': session, 'cwd': '/x'} for i, state, session in listed] + [{'cwd': self.home + '/shop', 'status': 'idle'}]
        self.use(paths, claude=lambda: self.program('claude', "#!/bin/sh\ncat <<'X'\n" + json.dumps(answer) + '\nX\n'))
        self.write('.claude/jobs/row/state.json', {'template': 'exec', 'name': 'row'})
        self.write('.claude/pinrows/rows.json', {'a row without a state file': {'id': 'own', 'command': 'x'}})
        self.write('.claude/projects/-x/asks.jsonl', said('Done.\n\nShall I push it?'))
        self.write('.claude/projects/-x/waits.jsonl', said('Yes?'))
        self.assertEqual([(r['name'], r.get('question'), sessions.group(r)) for r in sessions.sessions()],
                         [('chat', None, 'new'), ('waits', None, 'needs'), ('asks', 'Shall I push it?', 'done'), ('cleaned', None, 'done'), ('Terminal window in ~/shop', None, 'done')])

    def test_strange_texts(self):
        self.write('.claude/jobs/a/state.json', {'needs': 5, 'detail': 'works', 'output': 'done', 'updatedAt': 7})
        self.assertEqual(sessions.texts('a'), {'needs': '', 'detail': 'works', 'result': '', 'updated': None, 'shell': False})
        self.write('.claude/jobs/a/state.json', '[1]')
        self.assertEqual(sessions.texts('a'), {})
        self.assertEqual(sessions.question(self.write('talk.jsonl', said('Go on?') + '{"type":"assistant","x":' + '[' * 99_999 + '\n')), 'Go on?')

    def test_no_list(self):
        for answer in ('null', '{"rows": []}', 'Please sign in'):
            self.use(paths, claude=lambda: self.program('claude', f"#!/bin/sh\necho '{answer}'\n"))
            with self.assertRaisesRegex(paths.Problem, 'Claude Code gives no list of its sessions.*' + re.escape(answer)):
                sessions.sessions()
        self.use(paths, claude=lambda: self.program('claude', '#!/bin/sh\necho "unknown option --json" >&2\nexit 1\n'))
        with self.assertRaisesRegex(paths.Problem, 'unknown option --json'):
            sessions.sessions()

    def test_subagents_that_work_now(self):
        def helper(ident, start=60, quiet=1, folder='', text=None, **more):
            base = f'.claude/projects/-x/main/subagents/{folder}agent-{ident}'
            for place, minutes in ((self.write(base + '.meta.json', text or dict({'description': f'task {ident}'}, **more)), start), (self.write(base + '.jsonl', ''), quiet)):
                os.utime(place, (NOW.timestamp() - 60 * minutes,) * 2)
        helper('runs', 90, 59)
        helper('ended', finished=True)
        helper('killed', 300, 61)
        helper('broken', text='{"description"')
        helper('flow', 3, 4, folder='workflows/wf_2/')
        helper('flowended', 30, 6, folder='workflows/wf_2/')
        self.assertEqual([task for task, _ in sessions.helpers('main', NOW)], ['task runs', 'task flow'])
        self.assertEqual(sessions.helpers('nobody', NOW), [])
