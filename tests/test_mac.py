from pinrows import mac, text
from tests.base import NOW, Case, bare, flat, row

MAC_PS = '''  10  80.0 /Applications/Google Chrome.app/Contents/MacOS/Google Chrome
  11  40.0 /Applications/Google Chrome.app/Contents/Frameworks/Google Chrome Framework.framework/Helpers/Google Chrome Helper.app/Contents/MacOS/Google Chrome Helper
  12   8.0 /System/Library/Frameworks/Virtualization.framework/Versions/A/XPCServices/com.apple.Virtualization.VirtualMachine.xpc/Contents/MacOS/com.apple.Virtualization.VirtualMachine
  13   0.0 /Applications/Docker.app/Contents/MacOS/com.docker.backend
  14   0.0 claude bg-spare
  15 160.0 /Users/me/.local/share/claude/versions/bundles/2.1.354@b.6/claude.app/Contents/MacOS/claude
  16   0.0 /Applications/Claude.app/Contents/MacOS/Claude
  17   0.0 npm exec @playwright/mcp@0.0.79 --caps pdf
  18   4.0 node
'''
MAC_TOP = '''Processes: 9 total
PhysMem: 7480M used (2470M wired), 150M unused.

PID    MEM
10     4096M+
11     2G
12     3000M
13     72M-
14     300M
15     6G
16     240M
17     60M
18     424M
19     512K
999    9000M
'''
MAC_VM = '''Mach Virtual Memory Statistics: (page size of 16384 bytes)
Pages free:                                     3797.
Pages wired down:                             131072.
Pages purgeable:                                1000.
File-backed pages:                             73328.
Anonymous pages:                              132072.
Pages stored in compressor:                   403569.
Pages occupied by compressor:                 163840.
'''
MAC_IO = '      cpu    load average\n us sy id   1m   5m   15m\n 11 12 77  23.59 17.98 16.55\n 40 22 38  26.91 18.76 16.84\n'
MAC_GPU = '  | {\n  "PerformanceStatistics" = {"Tiler Utilization %"=31,"Renderer Utilization %"=30,"Device Utilization %"=57,"In use system memory"=2}\n'
MAC_AC = "Now drawing from 'AC Power'\n -InternalBattery-0 89%; charging;"
MAC_BATTERY = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t38%; discharging; 2:10 remaining"


def raw(free=50000, level='1', pmset=MAC_AC, ps=MAC_PS, top=MAC_TOP, vm_stat=MAC_VM, iostat=MAC_IO, ioreg=MAC_GPU):
    """What the programs of macOS print."""
    return {'iostat': iostat, 'ioreg': ioreg, 'ps': ps, 'top': top, 'vm_stat': vm_stat, 'pmset': pmset, 'level': level, 'free': free,
            'swap': 'total = 9216.00M  used = 6601.31M  free = 2614.69M  (encrypted)', 'memsize': '8589934592\n', 'cores': '8\n'}


small = MAC_TOP.replace('4096M', '96M').replace('2G', '200M').replace('6G', '645M')     # all programs together: 5037 MB
MAC_CASES = {
    'programs need twice the memory': (dict(level='2'), '🟨 RAM 200% CPU 62% GPU 57% · 8.0G over · disk 49G'),
    'everything is good': (dict(top=small), '🟦 RAM 61% CPU 62% GPU 57% · disk 49G'),
    'macOS calls the memory critical': (dict(level='4'), '🟥 RAM 200% CPU 62% GPU 57% · 8.0G over · disk 49G'),
    'a busy CPU is a warning': (dict(top=small, iostat=MAC_IO.replace('40 22 38', '61 30  9')), '🟨 RAM 61% CPU 91% GPU 57% · disk 49G'),
    'just below the CPU warning': (dict(top=small, iostat=MAC_IO.replace('40 22 38', '60 29 11')), '🟦 RAM 61% CPU 89% GPU 57% · disk 49G'),
    'a full CPU is 100%, not the 99 of two rounded parts': (dict(top=small, iostat=MAC_IO.replace('40 22 38', '66 33  0')), '🟨 RAM 61% CPU 100% GPU 57% · disk 49G'),
    'an idle GPU is 0, not unknown': (dict(top=small, ioreg=MAC_GPU.replace('=57', '=0')), '🟦 RAM 61% CPU 62% GPU 0% · disk 49G'),
    'disk just red comes first': (dict(level='2', free=5119), '🟥 disk 5.0G · RAM 200% CPU 62% GPU 57% · 8.0G over'),
    'disk just yellow': (dict(top=small, free=5120), '🟨 disk 5.0G · RAM 61% CPU 62% GPU 57%'),
    'disk still yellow': (dict(top=small, free=10239), '🟨 disk 10G · RAM 61% CPU 62% GPU 57%'),
    'disk just good': (dict(top=small, free=10240), '🟦 RAM 61% CPU 62% GPU 57% · disk 10G'),
    'on battery': (dict(top=small, pmset=MAC_BATTERY), '🟦 RAM 61% CPU 62% GPU 57% 🔋38% · disk 49G'),
    'top fails': (dict(level='2', top=''), '🟨 RAM ? CPU 62% GPU 57% · disk 49G'),
    'iostat fails': (dict(top=small, iostat=''), '⬛ RAM 61% CPU ? GPU 57% · disk 49G'),
    'iostat gives only the average since the start of the Mac': (dict(top=small, iostat=MAC_IO.rsplit('\n', 2)[0] + '\n'), '⬛ RAM 61% CPU ? GPU 57% · disk 49G'),
    'no GPU number': (dict(top=small, ioreg=''), '🟦 RAM 61% CPU 62% GPU ? · disk 49G'),
    'no disk answer': (dict(top=small, free=None), '⬛ RAM 61% CPU 62% GPU 57% · disk ?'),
    'unknown memory state': (dict(top=small, level=''), '⬛ RAM 61% CPU 62% GPU 57% · disk 49G'),
}


class Mac(Case):
    def test_rows(self):
        for name, (changes, want) in MAC_CASES.items():
            with self.subTest(name):
                self.assertEqual(row(mac.show(raw(**changes), NOW)), want)

    def test_page(self):
        p = flat(mac.show(raw(level='2'), NOW))
        for part in ('Mac health at 19:30', '81% in use: 6.5 of 8.0 GB', 'need 16.0 GB. That is 200% of the RAM, or 8.0 GB more', 'swap: 6.4 GB', 'programs 40%, macOS itself 22%', '48.8 GB free',
                     'last minute: Claude Code 20%, Chrome 15%, Docker 1%.', 'Chrome (2 processes) 6.0 GB 15%', 'Claude Code (2 processes) 6.3 GB 20%', 'Docker (2 processes) 3.0 GB 1%'):
            with self.subTest(part):
                self.assertIn(part, p)
        self.assertIn('so all of it fits', flat(mac.show(raw(top=small), NOW)))

    def test_nothing_answers(self):
        empty = {key: '' for key in raw()}
        self.assertEqual(row(mac.show(dict(empty, free=None), NOW)), '⬛ RAM ? CPU ? GPU ? · disk ?')

    def test_the_important_part_fits_a_small_window(self):
        for changes in (dict(level='2'), dict(top=small, iostat=MAC_IO.replace('40 22 38', '66 33  0'))):
            self.assertLessEqual(text.width(row(mac.show(raw(**changes), NOW)).split(' · ')[0]), text.ROW)
        self.window(60, 24)
        shown = bare(mac.show(raw(level='2'), NOW)).split('\n')
        self.assertLess(max(text.width(x) for x in shown), 60)
        self.assertLess(len(shown), 24)
