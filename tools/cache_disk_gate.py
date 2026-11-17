"""Gate cache-disk launches on measured device busy time, not terminal PSI."""
import json
from pathlib import Path
import subprocess
import time


def device():
    # Btrfs exposes an anonymous st_dev; resolve its actual block source.
    sources = subprocess.check_output(['findmnt', '-n', '-o', 'SOURCE', '--target', '/mnt/DATA'], text=True).splitlines()
    source = next(s.strip().split('[')[0] for s in reversed(sources) if s.strip().startswith('/dev/'))
    parent = subprocess.check_output(['lsblk', '-n', '-o', 'PKNAME', source], text=True).strip()
    block = '/dev/' + parent if parent else source
    number = subprocess.check_output(['lsblk', '-dn', '-o', 'MAJ:MIN', block], text=True).strip()
    return tuple(map(int, number.split(':')))


def busy_ms(text, dev):
    for line in text.splitlines():
        fields = line.split()
        if tuple(map(int, fields[:2])) == dev:
            return int(fields[12])
    raise ValueError(f'device {dev} absent from diskstats')


def reading(dev=None):
    dev = device() if dev is None else dev
    return dict(device=dev, monotonic=time.monotonic(), unix=time.time(),
                busy_ms=busy_ms(Path('/proc/diskstats').read_text(), dev))


def fraction(before, after):
    elapsed = after['monotonic'] - before['monotonic']
    if elapsed <= 0 or before['device'] != after['device']:
        raise ValueError('incompatible disk readings')
    return max(0, after['busy_ms'] - before['busy_ms']) / (elapsed * 1000)


def record(before, after, output, label, group=None):
    row = dict(label=label, before=before, after=after, busy_fraction=fraction(before, after),
               system_pressure=Path('/proc/pressure/io').read_text())
    if group:
        try:
            row['container_pressure'] = Path('/sys/fs/cgroup' + group + '/io.pressure').read_text()
        except FileNotFoundError:
            row['container_pressure'] = None
            row['container_pressure_status'] = 'cgroup removed after shutdown'
    with Path(output).open('a') as stream:
        stream.write(json.dumps(row) + '\n')
    return row


def gate(output, label, group=None):
    waiting = False
    while True:
        before = reading()
        time.sleep(30)
        after = reading(before['device'])
        row = record(before, after, output, label, group)
        if row['busy_fraction'] < (0.4 if waiting else 0.6):
            return row
        waiting = True
