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
import threading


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
            for name in ('stat', 'status', 'wchan', 'syscall', 'stack'):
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


class CleanupRetention:
    """Passive lifecycle journal; never holds a namespace FD or changes a wait."""

    def __init__(self, child, directory):
        self.child, self.directory = child, Path(directory)
        self.identities = []
        self.pipes = {name: os.readlink('/proc/self/fd/%d' % stream.fileno())
                      for name, stream in [('stdout', child.stdout), ('stderr', child.stderr)]}
        self.done = threading.Event()
        self.thread = None
        self.raw_waits = []
        original = child._try_wait

        def retained_wait(flags):
            result = original(flags)
            self.raw_waits.append(dict(monotonic_ns=time.monotonic_ns(), flags=flags,
                                       pid=result[0], raw_status=result[1]))
            return result
        child._try_wait = retained_wait

    def phase(self, name, **details):
        with (self.directory / 'cleanup-phases.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(phase=name, monotonic_ns=time.monotonic_ns(),
                original_pipes=self.pipes, original_identities=self.identities,
                raw_waits=self.raw_waits, **details)) + '\n')

    def census(self):
        rows = {p['pid']: p for p in sample(self.child.pid, str(self.directory))}
        for identity in self.identities:
            rows.setdefault(identity['pid'], context(identity['pid']))
        # Keep original pipe holders even after reparenting or argv changes.
        holders = []
        for proc in Path('/proc').iterdir():
            if not proc.name.isdigit():
                continue
            try:
                for fd in (proc / 'fd').iterdir():
                    try:
                        target = os.readlink(fd)
                        if target in self.pipes.values():
                            holders.append(dict(pid=int(proc.name), fd=fd.name, pipe=target))
                    except OSError:
                        pass
            except OSError:
                pass
        return dict(processes=list(rows.values()), pipe_holders=holders)

    def start(self):
        def monitor():
            with (self.directory / 'cleanup-processes.jsonl').open('a') as stream:
                while not self.done.is_set():
                    stream.write(json.dumps(dict(monotonic_ns=time.monotonic_ns(), **self.census()))+'\n')
                    stream.flush()
                    self.done.wait(.1)
        self.thread = threading.Thread(target=monitor, daemon=True)
        self.thread.start()

    def finish(self, phase, **details):
        self.done.set()
        if self.thread is not None:
            self.thread.join(timeout=.2)
        self.phase(phase, returncode=self.child.returncode, **self.census(), **details)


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
