import contextlib
import datetime as dt
import json
import os
import sqlite3
from unittest import mock

from pinrows import paths, prices, text, tokens
from tests.base import NOW, Case, bare, flat, row

M = 1_000_000


def line(ident, minutes=60, model='claude-opus-5-6', new=0, out=0, read=0, write5=0, hour=0, **more):
    """One line of a conversation file, with the token counts of one answer."""
    usage = dict({'input_tokens': new, 'output_tokens': out, 'cache_read_input_tokens': read, 'cache_creation_input_tokens': write5 + hour,
                  'cache_creation': {'ephemeral_5m_input_tokens': write5, 'ephemeral_1h_input_tokens': hour}, 'speed': 'standard'}, **more)
    at = (NOW - dt.timedelta(minutes=minutes)).strftime('%Y-%m-%dT%H:%M:%S.000Z')
    return json.dumps({'type': 'assistant', 'timestamp': at, 'message': {'id': ident, 'model': model, 'usage': usage}}, separators=(',', ':')) + '\n'


class Numbers(Case):
    def test_short_numbers(self):
        self.assertEqual([tokens.short(n) for n in (0, 950, 1500, 999_600, 24_210_000, 124_000_000, 999_999_999, 4_262_000_000)],
                         ['0', '950', '1.50K', '1.00M', '24.2M', '124M', '1.00B', '4.26B'])
        self.assertEqual([tokens.short(n, 2) for n in (0, 7, 999, 1000, 9940000, 9960000, 999.4e6, 999.6e6, 4.4412e9, 25.9e6)],
                         ['0', '7', '999', '1.0K', '9.9M', '10M', '999M', '1.0B', '4.4B', '26M'])
        self.assertEqual([tokens.money(x) for x in (0, 1.754, 99.99, 2017.6)], ['$0.00', '$1.75', '$99.99', '$2,018'])

    def test_model_names(self):
        self.table(prices.model_name, [(m, (m,), want) for m, want in (
            ('claude-opus-5-6', 'Opus 5.6'), ('claude-haiku-4-5-20251001', 'Haiku 4.5'), ('claude-fable-5', 'Fable 5'), ('claude-opus-5-6[1m]', 'Opus 5.6'),
            ('us.anthropic.claude-sonnet-4-5-20250929-v1:0', 'Sonnet 4.5'), ('claude-opus-4@20250514', 'Opus 4'), ('claude-opus-4-20250514', 'Opus 4'), ('claude-opus-4-0', 'Opus 4'),
            ('claude-3-5-haiku-20241022', 'Haiku 3.5'), ('anthropic.claude-3-7-sonnet-20250219-v1:0', 'Sonnet 3.7'), ('claude-3-opus-20240229', 'Opus 3'))])

    def test_prices(self):
        self.assertEqual([prices.price(m) for m in ('claude-opus-5-7', 'claude-opus-5', 'claude-opus-4-20250514')], [(4, 20, .20), (5, 25, .50), (15, 75, 1.50)])
        self.assertEqual([prices.rate(*x) for x in (('claude-haiku-5-5', 100_000, 'standard'), ('claude-haiku-5-5', 100_001, 'standard'), ('claude-opus-5-6', 5, 'fast'), ('claude-opus-5-6', M, None))],
                         [1, 5, 2, 1])

    def test_plan_week(self):
        reset = dt.datetime(2026, 12, 26, 18, tzinfo=dt.timezone.utc)
        self.table(tokens.week_start, [
            ('7 days before the reset', (NOW, reset), dt.datetime(2026, 12, 19, 18, tzinfo=dt.timezone.utc)),
            ('an old reset time', (NOW + dt.timedelta(16), reset), dt.datetime(2027, 1, 2, 18, tzinfo=dt.timezone.utc)),
            ('at the reset a new week begins', (reset, reset), reset), ('no reset time', (NOW, None), NOW - dt.timedelta(7))])


class Ledger(Case):
    def talk(self, name, content, mode='w'):
        return self.write('.claude/projects/-x-shop/' + name, content, mode)

    def counted(self):
        self.db = tokens.ledger()
        self.addCleanup(self.db.close)
        return tokens.used(self.db).get('', [0] * 8)

    def test_each_message_counts_once(self):
        self.talk('main.jsonl', line('a', new=M) * 3 + '{"type":"user","message":{"content":"the word \\"usage\\" and \\"assistant\\""}}\n' + 'broken "assistant" "usage"\n'
                  + line('s', model='<synthetic>', new=M))
        self.assertEqual(self.counted(), [M, 0, 0, 0, 4.0, 0, 0, 0])
        self.assertEqual(self.counted()[0], M)
        self.talk('main/subagents/agent-fork.jsonl', line('a', new=M) + line('b', out=M))
        self.assertEqual(self.counted(), [M, 0, 0, M, 4.0, 0, 0, 20.0])

    def test_half_a_line_waits(self):
        self.talk('main.jsonl', line('c', read=M)[:-20])
        self.assertEqual(self.counted()[2], 0)
        self.talk('main.jsonl', line('c', read=M)[-20:], 'a')
        self.assertEqual(self.counted()[2], M)

    def test_a_strange_line_stops_nothing(self):
        good = line('a', new=M)
        for old, new in (('"usage":{', '"usage":null,"x":{'), ('"id":"a"', '"id":null'), ('"id":"a"', '"id":7'), ('"speed"', '"iterations":["x"],"speed"'), ('"input_tokens":1000000', '"input_tokens":"many"'),
                         ('"input_tokens":1000000', '"input_tokens":' + '9' * 30), ('"input_tokens":1000000', '"input_tokens":-1'), ('"input_tokens":1000000', '"input_tokens":1e999'),
                         ('"timestamp":"2026', '"timestamp":"soon'), ('"cache_creation":{', '"cache_creation":["x"],"x":{'), ('"speed":"standard"', '"x":' + '[' * 99_999)):
            with self.subTest(new[:40]):
                self.assertIn(old, good)
                self.assertEqual(tokens.counts(good.replace(old, new).encode()), [])
        self.talk('main.jsonl', good + line('b').replace('"usage":{', '"usage":null,"x":{') + line('c', out=M))
        self.assertEqual(self.counted()[:4], [M, 0, 0, M])
        self.assertIn('TOO LOW: 1 conversation ', flat(tokens.total(self.db, NOW)))

    def test_a_stop_in_the_middle_of_the_first_reading(self):
        for i in range(210):
            self.talk(f'{i}.jsonl', line(str(i), new=1))
        read = tokens.read_file
        def stop(db, path, number, done, calls=[]):
            calls.append(path)
            if len(calls) == 205:
                db.close()                                                  # as if the program ended here
                raise KeyboardInterrupt
            read(db, path, number, done)
        with mock.patch.object(tokens, 'read_file', stop), self.assertRaises(KeyboardInterrupt):
            tokens.ledger()
        with contextlib.closing(sqlite3.connect(paths.OWN + '/tokens.sqlite')) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM message').fetchone()[0], 200)
        self.assertEqual(self.counted()[0], 210)

    def test_a_conversation_that_got_a_new_content(self):
        self.talk('main.jsonl', line('a', new=M) + line('b', new=M))
        self.counted()
        self.talk('main.jsonl', line('a', new=M)[:-1] + ' ' * 50 + '\n' + line('c', new=M) + line('d', new=M))
        self.assertEqual(self.counted()[0], 4 * M)

    def test_an_open_page_does_not_stop_the_next_one(self):
        self.talk('main.jsonl', line('a', new=M))
        self.counted()
        first = self.db
        self.assertEqual(tokens.used(first)[''][0], M)
        self.talk('main.jsonl', line('b', new=M), 'a')
        self.assertEqual(self.counted()[0], 2 * M)
        self.assertEqual(tokens.used(first)[''][0], M)                      # all numbers of a page come from one moment

    def test_numbers_stay_when_the_file_is_shorter_or_gone(self):
        place = self.talk('main.jsonl', line('a', new=M) + line('b', out=M))
        self.counted()
        self.talk('main.jsonl', line('a', new=M))
        self.assertEqual(self.counted()[:4], [M, 0, 0, M])
        os.remove(place)
        self.assertEqual(self.counted()[:4], [M, 0, 0, M])

    def test_dollars(self):
        def cost(*lines):
            before = sum(self.counted()[4:])
            self.talk('main.jsonl', ''.join(lines), 'a')
            return round(sum(self.counted()[4:]) - before, 6)
        self.assertEqual(cost(line('a', write5=M, hour=M)), 13.0)                                   # 1.25 and 2 times the input price
        self.assertEqual(cost(line('b', new=M, speed='fast')), 8.0)
        self.assertEqual(cost(line('c', model='claude-haiku-5-5', new=100_000), line('d', model='claude-haiku-5-5', new=100_001)), round(.01 + .0500005, 6))
        self.assertEqual(cost(line('e', iterations=[{'type': 'message', 'output_tokens': 5}, {'type': 'advisor_message', 'model': 'claude-fable-5-2', 'output_tokens': M}])), 40.0)
        self.assertEqual(cost(line('f', model='us.anthropic.claude-opus-5-6-v1:0', new=M)), 4.0)

    def test_answers_in_a_new_form_give_a_warning(self):
        self.talk('main.jsonl', line('a', minutes=5, new=M) + line('b', minutes=4, new=M).replace('"usage"', '"usage_2"') + line('c', minutes=3, new=M))
        os.utime(self.home + '/.claude/projects/-x-shop/main.jsonl', (NOW.timestamp(),) * 2)
        db = tokens.ledger()
        for page in (tokens.tokens(db, NOW), tokens.total(db, NOW)):
            self.assertTrue(row(page).startswith('⬛ too low · '))
            self.assertIn('TOO LOW: 1 conversation with answers that pinrows cannot read.', flat(page))
        self.assertNotIn('too low', tokens.tokens(db, NOW + dt.timedelta(30)))          # that week is over
        db.close()
        old = tokens.counts                                                             # a newer pinrows reads the new form, and counts what was lost
        self.use(tokens, __version__='newer', counts=lambda x: old(x.replace(b'"usage_2"', b'"usage"')))
        self.assertEqual(self.counted()[0], 3 * M)
        self.assertNotIn('too low', tokens.total(self.db, NOW))

    def test_nothing_to_read_is_not_a_zero(self):
        for page in (tokens.tokens, tokens.total):
            self.counted()
            with self.assertRaisesRegex(paths.Problem, 'I found no answer of Claude in '):
                page(self.db, NOW)
        os.rmdir(paths.PROJECTS)
        with self.assertRaisesRegex(paths.Problem, 'I cannot read the conversations of Claude Code: '):
            tokens.ledger()

    def test_only_you_can_read_it(self):
        self.counted()
        place = self.home + '/.claude/pinrows'
        self.assertEqual([oct(os.stat(x).st_mode)[-3:] for x in (place, place + '/tokens.sqlite')], ['700', '600'])


class Pages(Case):
    def setUp(self):
        super().setUp()
        self.write('.claude.json', {'cachedUsageUtilization': {'utilization': {'seven_day': {'resets_at': '2026-12-26T18:00:00+00:00'}}},
                                    'oauthAccount': {'hasExtraUsageEnabled': False, 'planDisplayName': 'Max'}})
        folder = '.claude/projects/-x-shop/'
        self.write(folder + 'main.jsonl', line('a', new=M, out=M) + ''.join(line(f'n{i}', 2) for i in range(5)))
        self.write(folder + 'main/subagents/agent-b.jsonl', line('b', read=2 * M))
        self.write(folder + 'main/subagents/workflows/wf_1/agent-c.jsonl', line('c', write5=M))
        self.write(folder + 'test.jsonl', line('t', 2))
        self.write(folder + 'old.jsonl', ''.join(line(f'o{i}', 60 * 24 * 20, new=M) for i in range(5)))
        self.write('.claude/jobs/main/state.json', {'sessionId': 'main', 'name': 'checkout page'})
        self.db = tokens.ledger()
        self.addCleanup(self.db.close)

    def test_tokens(self):
        p = tokens.tokens(self.db, NOW)
        self.assertEqual(row(p), 'in 4.0M · out 1.0M · $29.40')
        for part in ('All = input + output 5.00M $29.40', 'since Sat 19 Dec 13:00', 'Your Max plan has a fixed price, and usage credits are off.', 'BY MODEL Opus 5.6 in 4.00M out 1.00M $29.40'):
            with self.subTest(part):
                self.assertIn(part, flat(p))

    def test_usage_credits(self):
        self.write('.claude.json', {'oauthAccount': {'hasExtraUsageEnabled': True}})
        self.assertIn('plus usage credits if you use them', flat(tokens.tokens(self.db, NOW)))

    def test_a_model_without_a_price_is_named(self):
        self.db.execute("INSERT INTO message VALUES (1, ?, 1, 'claude-opus-9', 1, 0, 0, 0, 0, 5)", (int(NOW.timestamp()),))
        self.assertIn('No price is known for Opus 9', tokens.tokens(self.db, NOW))

    def test_total(self):
        p = tokens.total(self.db, NOW)
        self.assertEqual(row(p), '10.0M · $49.40 since 1 Dec')
        self.assertIn('From that day on, this page keeps every number.', flat(p))

    def test_agents(self):
        rows = [dict(state='working', name='checkout page', sessionId='main'), dict(state='blocked', name='asks', sessionId='x'), dict(state='stopped', name='half', sessionId='y')]
        p = tokens.agents(self.db, rows, NOW)
        self.assertEqual(row(p), '1 session + 0 subagents')
        for part in ('WORKING NOW: 1 session + 0 subagents • checkout page', ': 1 session + 2 subagents Finished ones count too', '1 very short session is left out',
                     'TOTAL SINCE 1 DEC 2026: 2 sessions + 2 subagents', 'checkout page 2 5.00M $29.40 100%'):
            with self.subTest(part):
                self.assertIn(part, flat(p))
        self.assertNotIn('half', p)

    def test_all_sizes_and_large_numbers(self):
        self.db.execute("INSERT INTO message VALUES (2, ?, 1, 'claude-opus-5-6', 1, 0, 0, 0, 124000000000, 960000000)", (int(NOW.timestamp()),))
        crowd = [dict(state='working', name=f'a session with a rather long name, number {i}', sessionId='main') for i in range(30)]
        for columns, lines in ((93, 50), (80, 32), (60, 24)):
            self.window(columns, lines)
            for name, p in (('tokens', tokens.tokens(self.db, NOW)), ('total', tokens.total(self.db, NOW)), ('agents', tokens.agents(self.db, crowd, NOW))):
                with self.subTest(f'{name} in {columns} x {lines}'):
                    shown = bare(p).split('\n')
                    self.assertLess(len(shown), lines)
                    self.assertLess(max(text.width(x) for x in shown), columns)
                    self.assertLessEqual(text.width(row(p)), text.ROW)
                    self.assertNotIn('…', row(p))

    def test_an_empty_computer(self):
        self.use(tokens.paths, PROJECTS=self.home + '/.claude', OWN=self.home + '/new')
        db = tokens.ledger()
        self.addCleanup(db.close)
        self.assertEqual(row(tokens.agents(db, [], NOW)), '0 sessions + 0 subagents')
