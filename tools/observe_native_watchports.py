#!/usr/bin/env python3
"""Passive Linux task wait sampler. Never attaches, signals, or hashes mapped files."""
import json
import os
from pathlib import Path
import time


def read(path):
    try:
        return path.read_text()
    except OSError as error:
        return 'ERROR ' + str(error)


def birth(path):
    stat = (path / 'stat').read_text()
    return stat[stat.rindex(')') + 2:].split()[19]


def memory(pid, address, size):
    try:
        fd = os.open(str(pid / 'mem'), os.O_RDONLY)
        try:
            return os.pread(fd, min(size, 512), address).hex()
        finally:
            os.close(fd)
    except (OSError, OverflowError) as error:
        return 'ERROR ' + str(error)


def task_sample(pid, task):
    before = birth(task)
    result = dict(tid=int(task.name), birth=before,
                  syscall=read(task / 'syscall').strip(),
                  wchan=read(task / 'wchan').strip(), stack=read(task / 'stack'),
                  status=read(task / 'status'))
    fields = result['syscall'].split()
    if len(fields) == 9 and fields[0].lstrip('-').isdigit():
        number = int(fields[0])
        args = [int(x, 0) for x in fields[1:7]]
        result['pc'] = int(fields[8], 0)
        if number in (0, 1, 17, 18, 44, 45, 46, 47, 72, 74, 217):
            result['fd'] = args[0]
            try:
                result['fd_target'] = os.readlink(pid / 'fd' / str(args[0]))
            except OSError as error:
                result['fd_target'] = 'ERROR ' + str(error)
            result['fdinfo'] = read(pid / 'fdinfo' / str(args[0]))
        # Capture the actual pointed-to pathname, or current transport buffer.
        if number in (2, 257):
            result['pathname_hex'] = memory(pid, args[0 if number == 2 else 1], 512)
        if number in (0, 1, 17, 18, 44, 45):
            result['buffer_hex'] = memory(pid, args[1], args[2])
        if number in (46, 47):
            result['msghdr_hex'] = memory(pid, args[1], 56)
    if birth(task) != before:
        raise ProcessLookupError('task lifetime changed')
    return result


def observe(output, stop, interval=.1, proc=Path('/proc')):
    identities = {}
    with Path(output).open('x') as stream:
        while not stop.is_set():
            for pid in proc.iterdir():
                if not pid.name.isdigit():
                    continue
                try:
                    comm = (pid / 'comm').read_text().strip()
                    if comm not in ('mldr', 'darlingserver', 'apfs-fuse'):
                        continue
                    start = birth(pid)
                    key = (pid.name, start)
                    now = time.monotonic()
                    record = dict(monotonic_ns=time.monotonic_ns(), pid=int(pid.name),
                                  birth=start, comm=comm)
                    if key not in identities or now - identities[key] >= 1:
                        record.update(argv=(pid / 'cmdline').read_bytes().hex(),
                                      maps=read(pid / 'maps'), exe=os.readlink(pid / 'exe'))
                        identities[key] = now
                    record['tasks'] = []
                    for task in (pid / 'task').iterdir():
                        try:
                            record['tasks'].append(task_sample(pid, task))
                        except (OSError, ValueError):
                            continue
                    if birth(pid) == start:
                        stream.write(json.dumps(record) + '\n')
                        stream.flush()
                except (OSError, ValueError):
                    continue
            stop.wait(interval)
