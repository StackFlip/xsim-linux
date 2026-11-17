"""Passive one-second cgroup process and host CPU sampler; no attachments."""
import argparse
import json
import os
from pathlib import Path
import time


def stat(text):
    fields = text.rsplit(')', 1)[1].split()
    return dict(pid=int(text.split()[0]), comm=text.split('(', 1)[1].rsplit(')', 1)[0],
                state=fields[0], utime=int(fields[11]), stime=int(fields[12]),
                threads=int(fields[17]), start_ticks=int(fields[19]))


def scan(group, proc=Path('/proc')):
    rows, errors = [], []
    for directory in proc.iterdir():
        if not directory.name.isdigit():
            continue
        try:
            memberships = (directory/'cgroup').read_text().splitlines()
            if not any(line.split(':', 2)[2] == group or
                       line.split(':', 2)[2].startswith(group.rstrip('/')+'/') for line in memberships):
                continue
            row = stat((directory/'stat').read_text())
            row['argv'] = (directory/'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace').strip()
            row['namespace_pid'] = next((int(line.split()[-1]) for line in
                (directory/'status').read_text().splitlines() if line.startswith('NSpid:')), row['pid'])
            # Enumerate all tasks to retain short-lived SpringBoard worker identities.
            row['tasks'] = []
            for task in (directory/'task').iterdir():
                try:
                    row['tasks'].append(stat((task/'stat').read_text()))
                except (OSError, ValueError, IndexError):
                    pass
            if stat((directory/'stat').read_text())['start_ticks'] == row['start_ticks']:
                rows.append(row)
        except (OSError, ValueError, IndexError) as exc:
            errors.append([directory.name, str(exc)])
    return rows, errors


def monitor(group, output, stop):
    if not group.startswith('/') or group == '/':
        raise ValueError('a specific absolute cgroup is required')
    deadline = time.monotonic()
    with Path(output).open('w') as stream:
        while True:
            start = time.time()
            rows, errors = scan(group)
            row = dict(unix=start, monotonic=time.monotonic(), scan_end_unix=time.time(),
                       cgroup=group, hz=os.sysconf('SC_CLK_TCK'), processes=rows, errors=errors,
                       proc_stat=Path('/proc/stat').read_text(), loadavg=Path('/proc/loadavg').read_text(),
                       pressure_io=Path('/proc/pressure/io').read_text())
            stream.write(json.dumps(row)+'\n'); stream.flush()
            if Path(stop).exists():
                break
            deadline += 1
            time.sleep(max(0, deadline-time.monotonic()))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('group'); p.add_argument('output'); p.add_argument('stop')
    a = p.parse_args(); monitor(a.group, a.output, a.stop)
