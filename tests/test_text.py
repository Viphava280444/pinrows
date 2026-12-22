import datetime as dt
import re
import time

from pinrows import text
from tests.base import NOW, Case


class Text(Case):
    def test_width_and_cut(self):
        self.assertEqual([text.width(x) for x in ('🟨 a', '日本', 'e\u0301', '👩\u200d💻')], [4, 4, 1, 4])
        self.table(text.cut, [('short text stays', ('abc', 3), 'abc'), ('an emoji needs 2 columns', ('🟨 abcdef', 6), '🟨 ab…'),
                              ('no dot before the end mark', ('one · two', 6), 'one…'), ('Japanese', ('日本語です', 6), '日本…')])

    def test_wrap(self):
        self.table(text.wrap, [
            ('words', ('one two three', 11), ['   one two', '   three']), ('nothing', ('', 20), []), ('more than the lines', ('a b c d e f', 8, '', 2), ['a b c d', 'e f']),
            ('the end mark', ('aa bb cc dd ee', 7, '', 2), ['aa bb', 'cc …']), ('a hanging indent', ('one two three', 9, '', 4, '  '), ['one two', '  three']),
            ('Japanese has no spaces', ('日本語です', 8, ' '), [' 日本語', ' です']), ('a long link', ('see http://x.com/abc', 10, ''), ['see http:', '//x.com/a', 'bc'])])
        for s in ('漢字と かな ' * 40, 'x' * 500, 'word ' * 90 + 'ü' * 90, '👩\u200d💻' * 60):
            for columns in (12, 40, 93):
                found = text.wrap(s, columns, lines=999)
                self.assertLess(max(text.width(x) for x in found), columns)
                self.assertEqual(''.join(''.join(found).split()), ''.join(s.split()))       # no character is lost

    def test_plain(self):
        self.table(text.plain, [('markdown', ('## Title\n- **a** [b](http://x) `c`',), 'Title\na b c'), ('control characters', ('a\x1b]0;x\x07b',), 'a]0;xb'),
                                ('a code block', ('a ```\nx\n``` b',), 'a   b')])
        begin = time.process_time()
        for s in ('[' * 50_000, ' ' * 50_000 + 'x', '\n' * 50_000, '[a](' * 20_000, '`' * 50_000):
            text.gist(s)
        self.assertLess(time.process_time() - begin, 5)                    # a strange text cannot stop the page

    def test_a_text_cannot_steer_the_terminal(self):
        evil = 'a\x1b]52;c;eA==\x07\x1b[2J\x9b31m\u202eb\r\nc\u2028d 👩\u200d💻'
        self.assertEqual(text.clean(evil), 'a]52;c;eA==[2J31mbcd 👩\u200d💻')
        self.assertEqual(text.clean('\x1b[1ma\x1b[0m'), '[1ma[0m')                 # a text never brings its own codes
        text.page('half an emoji \ud83d', ['\ud83d'], '\ud83d').encode()
        page = text.page(evil, [f'{text.BOLD}{evil}{text.END}', evil], evil)
        self.assertEqual(sorted(set(re.findall('[\x00-\x1f\x7f-\x9f\u202e\u2028]', page))), ['\n', '\x1b'])
        self.assertEqual(set(re.findall(r'\x1b..?.?', page)), {'\x1b[1m', '\x1b[0m'})
        self.assertEqual(page.count('\n'), 5)

    def test_gist(self):
        self.table(text.gist, [
            ('a result line', ('Long story.\n\nresult: 3 of 3 checks passed',), ('done', '3 of 3 checks passed')),
            ('a last question wins', ('result: rows built\n\nWant me to pin them?',), ('needs', 'Want me to pin them?')),
            ('needs input', ('needs input: sign in to the shop',), ('needs', 'sign in to the shop')),
            ('failed', ('It broke.\n\nfailed: the disk is full',), ('failed', 'the disk is full')),
            ('first two sentences', ('The disk is full. Docker uses 3.0 GB. A third one.',), ('done', 'The disk is full. Docker uses 3.0 GB.')),
            ('a question in the middle', ('Why so slow?\n\nThe disk was full.',), ('done', 'Why so slow?')),
            ('no failure in a report', ('- Passed: 9\n- **Failed:** 0\n\nShall I push?',), ('needs', 'Shall I push?')),
            ('a word with a capital letter is no result line', ('Result: see below.\n\nFine.',), ('done', 'Result: see below.')),
            ('a result inside a code block', ('All good here.\n\n```\nresult: no\n```',), ('done', 'All good here.')),
            ('an empty message', ('',), ('done', ''))])
        self.assertLessEqual(text.width(text.gist('result: ' + 'word ' * 100)[1]), 220)

    def test_times(self):
        self.assertEqual([text.ago(NOW - dt.timedelta(minutes=m), NOW) for m in (0, 59, 60, 2879, 2880)], ['0 min', '59 min', '1 h', '47 h', '2 days'])
        self.assertEqual([text.utc(x) for x in ('2026-12-22T00:30:00Z', '2026-12-22T00:30:00.1234567+00:00', '2026-12-22T00:30:00')], [NOW] * 3)
        self.assertEqual([text.utc(x) for x in (None, '', 'soon', 5)], [None] * 4)

    def test_page(self):
        link = 'https://' + 'x' * 100
        page = text.page('Title', ['   ' + link, 'y' * 200], 'the row').split('\n')
        self.assertEqual((page[0], page[-2:]), ('\x1b[1mTitle\x1b[0m', ['', 'the row']))
        self.assertIn('   ' + link, page)                                   # a link is never cut
        self.assertEqual(text.width(page[3]), 92)
        long = text.page('t', ['x'] * 99, 'r').split('\n')
        self.assertLess(len(long), 50)
        self.assertIn('more than one screen', long[-3])
