"""The health of this Mac: memory, CPU, GPU, disk, and the programs that need the most memory.

RAM is the memory that all programs need, in percent of the memory of this Mac. The part above 100% is the overload:
macOS compresses it or writes it to the disk (swap). "Memory in use" hides that overload, so it is only on the page.
"""
import os
import re
import shutil
import subprocess
import time

from . import paths
from .text import BACK, page, screen, width, wrap

LOW_DISK, NO_DISK, FULL_CPU = 10240, 5120, 90           # MB, MB, percent
GOOD, MISSING, WARNING, CRITICAL = range(4)
SQUARE = '🟦⬛🟨🟥'


def tool(*command, timeout=30):
    """The text of a macOS program, or no text if it fails."""
    env = dict(os.environ, PATH='/usr/bin:/bin:/usr/sbin:/sbin', LC_ALL='en_US.UTF-8')       # numbers with a point, not with a comma
    try:
        return subprocess.run(command, capture_output=True, text=True, errors='replace', timeout=timeout, env=env).stdout
    except (OSError, subprocess.SubprocessError):
        return ''


def read():
    """The raw texts. CPU and GPU are averages of 5 seconds. They come first, because `top` makes the CPU busy."""
    gpu = []
    try:
        iostat = subprocess.Popen(['/usr/sbin/iostat', '-n', '0', '-w', '5', '-c', '2'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        for _ in range(5):
            time.sleep(1)
            gpu.append(tool('ioreg', '-r', '-d', '1', '-w', '0', '-c', 'IOAccelerator'))
        cpu = iostat.communicate(timeout=10)[0]
    except (OSError, subprocess.SubprocessError):
        cpu = ''
    try:
        free = shutil.disk_usage(paths.HOME).free // 1048576
    except OSError:
        free = None
    return {'iostat': cpu, 'ioreg': '\n'.join(gpu), 'ps': tool('ps', '-axo', 'pid=,pcpu=,comm='), 'top': tool('top', '-l', '1', '-stats', 'pid,mem'),
            'vm_stat': tool('vm_stat'), 'pmset': tool('pmset', '-g', 'batt'), 'level': tool('sysctl', '-n', 'kern.memorystatus_vm_pressure_level'),
            'swap': tool('sysctl', '-n', 'vm.swapusage'), 'memsize': tool('sysctl', '-n', 'hw.memsize'), 'cores': tool('sysctl', '-n', 'hw.ncpu'), 'free': free}


def busy(iostat, ioreg):
    """((CPU, its part for programs, its part for macOS), GPU) in percent. None = no answer."""
    lines = [x.split() for x in iostat.split('\n')]
    lines = [x for x in lines if len(x) == 6 and x[0].isdigit()]
    cpu = None
    if len(lines) == 2:                                   # line 1 is the average since the start of the Mac
        programs, macos, idle = map(int, lines[1][:3])
        cpu = 100 - idle, programs, macos
    gpu = [int(x) for x in re.findall(r'"Device Utilization %"=(\d+)', ioreg)]
    return cpu, round(sum(gpu) / len(gpu)) if gpu else None


def app_name(path):
    if path.endswith('VirtualMachine'):
        name = 'virtual machine'
    elif re.search(r'(^|/)claude( |$)', path):
        name = 'Claude Code'
    elif path.startswith('npm exec'):
        name = 'node'
    else:
        app = re.search(r'/([^/]+)\.app/', path)
        name = app[1] if app else path.rsplit('/', 1)[-1]
    name = re.sub(r'^Google ', '', name)
    return 'Claude app' if name == 'Claude' else name


def programs(ps, top, cores):
    """[[MB, processes, CPU percent of the whole Mac, name]], biggest first. All processes of one app count together.
    `top` also counts compressed and swapped memory, so the sum shows the overload."""
    app, sums = {}, {}
    for line in ps.split('\n'):
        m = re.match(r'\s*(\d+)\s+([\d.]+)\s+(.+?)\s*$', line)
        if m:
            app[m[1]] = name = app_name(m[3])
            sums.setdefault(name, [0, 0, 0.0, name])[2] += float(m[2]) / max(1, cores)
    for line in top.split('\n'):
        m = re.match(r'(\d+)\s+([\d.]+)([BKMG])', line)
        if m and m[1] in app:
            s = sums[app[m[1]]]
            s[0] += float(m[2]) * {'B': 0, 'K': 1 / 1024, 'M': 1, 'G': 1024}[m[3]]
            s[1] += 1
    if '/Docker.app/' in ps and 'virtual machine' in sums:      # Docker runs its containers in a virtual machine
        machine, docker = sums.pop('virtual machine'), sums.setdefault('Docker', [0, 0, 0.0, 'Docker'])
        for i in range(3):
            docker[i] += machine[i]
    return sorted((s for s in sums.values() if s[1]), key=lambda s: -s[0])


def in_use(vm_stat):
    """The memory in use in MB, counted like "Memory Used" in Activity Monitor: programs + wired + compressed."""
    def number(name):
        m = re.search(r'(?m)^' + name + r':\s+(\d+)\.', vm_stat)
        return int(m[1]) if m else 0
    size = re.search(r'page size of (\d+)', vm_stat)
    wired = number('Pages wired down')
    if not size or not wired:
        return None
    return (number('Anonymous pages') - number('Pages purgeable') + wired + number('Pages occupied by compressor')) * int(size[1]) // 1048576


def gb(mb):
    return '?' if mb is None else f'{mb / 1024:.1f} GB'


def short(mb):
    return f'{mb / 1024:.1f}G' if mb / 1024 < 9.95 else f'{mb / 1024:.0f}G'


def sign(percent):
    return '?' if percent is None else f'{percent:.0f}%'


def show(raw, now):
    """The page for the raw texts of `read`."""
    cores = int(raw['cores']) if raw['cores'].strip().isdigit() else 1
    ram = int(raw['memsize']) // 1048576 if raw['memsize'].strip().isdigit() else None
    cpu, gpu = busy(raw['iostat'], raw['ioreg'])
    apps = programs(raw['ps'], raw['top'], cores)
    need, used, free = int(sum(a[0] for a in apps)), in_use(raw['vm_stat']), raw['free']
    over = need - ram if ram else 0
    swap = re.search(r'used = ([\d.]+)M', raw['swap'])
    battery = re.search(r'(\d+)%', raw['pmset']) if 'Battery Power' in raw['pmset'] else None
    called, state = {'1': ('enough', GOOD), '2': ('low', WARNING), '4': ('critical', CRITICAL)}.get(raw['level'].strip(), ('unknown', MISSING))
    state = max(state, MISSING if cpu is None or not need or ram is None or free is None else GOOD, WARNING if cpu and cpu[0] >= FULL_CPU else GOOD)
    ram_percent = sign(100 * need / ram) if need and ram else '?'

    row = f'RAM {ram_percent} CPU {sign(cpu and cpu[0])} GPU {sign(gpu)}' + (f' 🔋{battery[1]}%' if battery else '')
    if over >= 52:                                        # below 52 MB it would show as "0.0G over"
        row += f' · {short(over)} over'
    disk = f'disk {"?" if free is None else short(free)}'
    if free is not None and free < LOW_DISK:              # a full disk stops every session, so this warning comes first
        state = max(state, CRITICAL if free < NO_DISK else WARNING)
        row = f'{disk} · {row}'
    else:
        row = f'{row} · {disk}'

    body = [f'RAM   {sign(100 * used / ram) if used and ram else "?"} in use: {gb(used).replace(" GB", "")} of {gb(ram)}. macOS says: free memory is {called}.']
    if over >= 52:
        body += wrap(f'Your programs need {gb(need)}. That is {ram_percent} of the RAM, or {gb(over)} more than this Mac has. '
                     f'macOS compresses that part or writes it to the disk (swap: {gb(float(swap[1])) if swap else "?"}). This makes the Mac slow.', screen()[0], ' ' * 6)
    elif need and ram:
        body += [f'      Your programs need {gb(need)}. That is {ram_percent} of the RAM, so all of it fits.']
    body += [f'CPU   {sign(cpu and cpu[0])} busy: programs {sign(cpu and cpu[1])}, macOS itself {sign(cpu and cpu[2])} (all {cores} cores, average of 5 seconds)',
             f'GPU   {sign(gpu)} busy (average of the same 5 seconds)', f'Disk  {gb(free)} free']
    if battery:
        body += [f'On battery ({battery[1]}%). Sleep stops all sessions until the Mac wakes up.']
    body += ['', f'{"Programs that need the most memory":34} {"memory":>8} {"CPU":>6}']
    for mb, count, use, name in apps[:6]:
        name = f'{name} ({count} processes)' if count > 1 else name
        body.append(f'  {name}{" " * max(0, 32 - width(name))} {gb(mb):>8} {use:>5.0f}%')
    most = [f'{name} {use:.0f}%' for _, _, use, name in sorted(apps, key=lambda a: -a[2])[:3] if round(use)]
    body += [f'Most CPU in the last minute: {", ".join(most) or "no answer"}.', 'To free memory, quit one of them, or stop a session that you do not need.']
    return page(f'Mac health at {now.astimezone():%H:%M} · {BACK}', body, f'{SQUARE[state]} {row}', 70)
