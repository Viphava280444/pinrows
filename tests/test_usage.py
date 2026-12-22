import datetime as dt
import json
import os

from pinrows import claude, text, usage
from tests.base import NOW, Case, flat, row

WEEK = 'Current week (all models): {} used · day 3 of 7 · resets {} (America/New_York)'
MODEL = 'Current week (Fable): 57% used · resets Dec 26 at 12pm (America/New_York)'


class Usage(Case):
    def answer(self, minutes_old, week=88, reset_in_hours=100, session=None):
        """The usage answer that Claude Code saved."""
        when = (NOW + dt.timedelta(hours=reset_in_hours)).replace(minute=0).isoformat()
        self.write('.claude.json', {'cachedUsageUtilization': {'fetchedAtMs': (NOW.timestamp() - 60 * minutes_old) * 1000, 'utilization': {
            'five_hour': session and {'utilization': session, 'resets_at': when}, 'seven_day': {'utilization': week, 'resets_at': when},
            'limits': [{'kind': 'weekly_all', 'percent': week, 'resets_at': when}, {'percent': 57, 'resets_at': when, 'scope': {'model': {'display_name': 'Fable'}}}]}}})

    def lookup(self, text):
        """What `/usage` says. No text = it fails."""
        self.asked = []
        self.use(claude, run=lambda *words, **more: (self.asked.append(words), (bool(text), text or 'not signed in'))[1])

    def test_a_fresh_saved_answer_needs_no_lookup(self):
        self.answer(5)
        self.lookup(None)
        self.assertEqual((row(usage.usage(NOW)), self.asked), ('🟥🟥🟥🟥⬛ 88% reset Dec 25, 11pm · Fable 57% · read 19:25', []))

    def test_the_5_hour_limit(self):
        self.answer(1, week=60, session=12, reset_in_hours=2)
        self.assertEqual(row(usage.usage(NOW)), '🟨🟨🟨⬛⬛ 60% reset 9pm · 5-hour 12% · Fable 57% · read 19:29')

    def test_an_old_answer_starts_one_lookup_in_10_minutes(self):
        self.answer(40)
        self.lookup('Text before\n' + WEEK.format('91%', 'Dec 26 at 12pm') + '\n' + MODEL + '\n\n  84%  Start fresh')
        for minutes in (0, 9):
            self.assertEqual(row(usage.usage(NOW + dt.timedelta(minutes=minutes))), '🟥🟥🟥🟥🟥 91% reset Dec 26, 12pm · Fable 57% · read 19:30')
        self.assertEqual(len(self.asked), 1)
        usage.usage(NOW + dt.timedelta(minutes=10))
        self.assertEqual(len(self.asked), 2)

    def test_no_answer_shows_the_old_number_with_its_time(self):
        self.answer(40)
        self.lookup(None)
        self.assertEqual(row(usage.usage(NOW)), 'OLD 18:50 · 🟥🟥🟥🟥⬛ 88% reset Dec 25, 11pm · Fable 57%')
        self.answer(60 * 24)
        self.lookup("Couldn't refresh usage data · Showing last-known usage\n" + WEEK.format('91%', 'Dec 26 at 12pm'))
        self.assertEqual(row(usage.usage(NOW + dt.timedelta(minutes=10))), 'OLD Dec 20, 7:30pm · 🟥🟥🟥🟥⬛ 88% reset Dec 25, 11pm · Fable 57%')

    def test_no_plan(self):
        self.lookup('Total cost: $0.00')
        broken = {'no file': None, 'a broken file': '{"cachedUsageUtilization": ', 'no answer inside': '{}', 'a list': '[]'}
        for name, content in broken.items():
            with self.subTest(name):
                if content is not None:
                    self.write('.claude.json', content)
                p = usage.usage(NOW)
                self.assertEqual(row(p), '⬛ no plan limit · 19:30')
                self.assertIn('An API key has no weekly limit', flat(p))
        self.answer(3, reset_in_hours=-2)
        self.assertEqual(row(usage.usage(NOW)), '⬛ no plan limit · 19:30')          # that week is over

    def test_the_text_of_usage(self):
        self.table(usage.limits_in, [
            ('three limits', ('Current session: 12% used · resets 3:59pm (America/New_York)\n' + WEEK.format('60%', 'Jan 2 at 11:59am') + '\n' + MODEL,),
             [['week', 60, 'Jan 2, 11:59am'], ['5-hour', 12, '3:59pm'], ['Fable', 57, 'Dec 26, 12pm']]),
            ('no reset', ('Current week (all models): 0% used',), [['week', 0, '']]), ('only a session', ('Current session: 12% used',), []), ('nothing', ('Not logged in',), [])])

    def test_gauge(self):
        self.assertEqual([usage.gauge(x) for x in (0, 9, 10, 49, 50, 79, 80, 100, 140)],
                         ['⬛⬛⬛⬛⬛', '⬛⬛⬛⬛⬛', '🟦⬛⬛⬛⬛', '🟦🟦⬛⬛⬛', '🟨🟨🟨⬛⬛', '🟨🟨🟨🟨⬛', '🟥🟥🟥🟥⬛', '🟥🟥🟥🟥🟥', '🟥🟥🟥🟥🟥'])
        self.assertEqual(text.width('🟥🟥🟥🟥🟥 100% reset Dec 26'), text.ROW)

    def test_the_saved_lookup_is_private(self):
        self.lookup(None)
        usage.usage(NOW)
        with open(self.home + '/.claude/pinrows/usage.json', encoding='utf-8') as f:
            self.assertEqual(json.load(f)['limits'], [])
        self.assertEqual(oct(os.stat(self.home + '/.claude/pinrows').st_mode)[-3:], '700')
