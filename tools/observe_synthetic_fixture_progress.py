#!/usr/bin/env python3
"""Read-only /proc sampling around an explicitly supplied synthetic command.

Never attaches, signals, retries, or changes the command's deadline. Use a fresh
unique marker in fixture paths to include container processes outside ancestry.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time


def context(pid):
    root = Path('/proc') / str(pid)
    row = {'pid': pid}
    for name in ('stat', 'status', 'wchan', 'syscall', 'cmdline'):
        try:
            row[name] = (root / name).read_text().replace('\0', ' ')
        except OSError as error:
            row[name] = {'error': str(error)}
    row['tasks'] = {}
    try:
        for task in (root / 'task').iterdir():
            detail = row['tasks'][task.name] = {}
            for name in ('stat', 'status', 'wchan', 'syscall'):
                try:
                    detail[name] = (task / name).read_text()
                except OSError as error:
                    detail[name] = {'error': str(error)}
    except OSError as error:
        row['task_error'] = str(error)
    row['fds'] = {}
    try:
        for fd in (root / 'fd').iterdir():
            try:
                row['fds'][fd.name] = dict(target=os.readlink(fd), info=(root / 'fdinfo' / fd.name).read_text())
            except OSError as error:
                row['fds'][fd.name] = {'error': str(error)}
    except OSError as error:
        row['fd_error'] = str(error)
    return row


def sample(pid, marker):
    selected = {pid}
    rows = {}
    for path in Path('/proc').iterdir():
        if not path.name.isdigit():
            continue
        try:
            stat = (path / 'stat').read_text().rsplit(') ', 1)[1].split()
            args = (path / 'cmdline').read_bytes()
            rows[int(path.name)] = (int(stat[1]), marker.encode() in args)
        except OSError:
            continue
    for _ in range(len(rows)):
        added = {p for p, (parent, matches) in rows.items() if parent in selected or matches}
        if added <= selected:
            break
        selected |= added
    selected.discard(os.getpid())
    return [context(p) for p in sorted(selected)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--marker', required=True)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    if not command or len(args.marker) < 8:
        parser.error('command and unique marker of at least eight characters required')
    args.output.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    with (args.output / 'stdout').open('wb') as out, (args.output / 'stderr').open('wb') as err, (args.output / 'processes.jsonl').open('w') as log:
        process = subprocess.Popen(command, stdout=out, stderr=err)
        while True:
            log.write(json.dumps(dict(monotonic_ns=time.monotonic_ns(), processes=sample(process.pid, args.marker))) + '\n')
            log.flush()
            if process.poll() is not None:
                break
            time.sleep(.1)
    (args.output / 'receipt.json').write_text(json.dumps(dict(command=command, cwd=os.getcwd(), environment=dict(os.environ), exit_code=process.returncode, elapsed_seconds=time.monotonic()-started, apple_image_sha256=None), indent=2)+'\n')
    return process.returncode


if __name__ == '__main__':
    raise SystemExit(main())
