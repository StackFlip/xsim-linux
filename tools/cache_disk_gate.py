"""Gate cache-disk launches on measured device busy time, not terminal PSI."""
import json
from pathlib import Path
import subprocess
import time


def device():
    source = subprocess.check_output(['findmnt', '-n', '-o', 'MAJ:MIN', '--target', '/mnt/DATA'], text=True).strip()
    major, minor = map(int, source.split(':'))
    return major, minor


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
        row['container_pressure'] = Path('/sys/fs/cgroup' + group + '/io.pressure').read_text()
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
