#!/usr/bin/env python3
"""Fixture-only signal groups, supervised from a different Linux session.

Run inside the owned container. The command must print a JSON readiness line
and block reading stdin. A command byte is sent only after a complete /proc
census proves the group contains exactly the three newly authored fixtures.
"""
import argparse
import ctypes
import hashlib
import json
import mmap
import os
from pathlib import Path
import signal
import time


def identity(pid):
    raw = Path(f'/proc/{pid}/stat').read_text()
    fields = raw[raw.rindex(')') + 2:].split()
    return dict(pid=pid, start_ticks=int(fields[19]), state=fields[0],
                ppid=int(fields[1]), pgid=int(fields[2]), sid=int(fields[3]), raw_stat=raw)


def group_members(pgid):
    found = []
    for path in Path('/proc').iterdir():
        if path.name.isdigit():
            try:
                item = identity(int(path.name))
            except (FileNotFoundError, ProcessLookupError):
                continue
            if item['pgid'] == pgid:
                found.append(item)
    return sorted(found, key=lambda item: item['pid'])


def validate_group(supervisor, parent, sibling, child, members):
    expected = {parent['pid'], sibling['pid'], child['pid']}
    if len(expected) != 3 or {p['pid'] for p in members} != expected:
        raise RuntimeError('signal group contains missing or unknown members')
    if supervisor['pgid'] == parent['pgid'] or supervisor['sid'] == parent['sid']:
        raise RuntimeError('supervisor must be outside fixture group and session')
    for saved in (parent, sibling, child):
        actual = next(p for p in members if p['pid'] == saved['pid'])
        if actual['start_ticks'] != saved['start_ticks']:
            raise RuntimeError('fixture PID was reused')
        if actual['pgid'] != parent['pid'] or actual['sid'] != parent['pid']:
            raise RuntimeError('fixture group/session differs')
        if actual['state'] in ('Z', 'T', 't'):
            raise RuntimeError('fixture is not live and runnable before delivery')
    if child['ppid'] != parent['pid'] or sibling['ppid'] != parent['pid']:
        raise RuntimeError('fixture parentage differs')
    return True


def wait_until(function, seconds=20):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = function()
        if value:
            return value
        time.sleep(.02)
    raise TimeoutError('fixture readiness or completion timed out')


def run(command, output, action, images=None, branch=None):
    output.mkdir(parents=True, exist_ok=False)
    if ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0):
        raise OSError('subreaper setup failed')
    shared = mmap.mmap(-1, 16)
    shared[:] = bytes(16)
    read_fd, write_fd = os.pipe()
    parent = os.fork()
    if parent == 0:
        try:
            os.close(write_fd)
            os.setsid()
            def count(_signum, _frame):
                shared[0] = min(255, shared[0] + 1)
            signal.signal(signal.SIGTERM, count)
            sibling = os.fork()
            if sibling == 0:
                os.close(read_fd)
                def sibling_count(_signum, _frame):
                    shared[1] = min(255, shared[1] + 1)
                signal.signal(signal.SIGTERM, sibling_count)
                (output / 'sibling.json').write_text(json.dumps(identity(os.getpid())))
                while not shared[2]:
                    time.sleep(.01)
                os._exit(0)
            child = os.fork()
            if child == 0:
                signal.signal(signal.SIGTERM, signal.SIG_DFL)
                os.dup2(read_fd, 0)
                os.close(read_fd)
                fd = os.open(output / 'child.stdout', os.O_CREAT | os.O_WRONLY, 0o644)
                os.dup2(fd, 1)
                os.close(fd)
                fd = os.open(output / 'child.stderr', os.O_CREAT | os.O_WRONLY, 0o644)
                os.dup2(fd, 2)
                os.close(fd)
                os.execvpe(command[0], command, os.environ)
            os.close(read_fd)
            (output / 'parent.json').write_text(json.dumps(dict(identity=identity(os.getpid()), child=child, sibling=sibling)))
            remaining = {child, sibling}
            while remaining:
                try:
                    pid, status = os.waitpid(-1, os.WNOHANG | os.WUNTRACED | os.WCONTINUED)
                except InterruptedError:
                    continue
                if pid:
                    with (output / 'waits.jsonl').open('a') as stream:
                        stream.write(json.dumps(dict(waiter=os.getpid(), pid=pid, raw_status=status,
                            signaled=os.WIFSIGNALED(status), signal=os.WTERMSIG(status) if os.WIFSIGNALED(status) else None,
                            exited=os.WIFEXITED(status), exit_code=os.WEXITSTATUS(status) if os.WIFEXITED(status) else None,
                            stopped=os.WIFSTOPPED(status), continued=os.WIFCONTINUED(status))) + '\n')
                    if os.WIFEXITED(status) or os.WIFSIGNALED(status):
                        remaining.discard(pid)
                time.sleep(.01)
            os._exit(0)
        except BaseException as error:
            (output / 'parent-error.txt').write_text(repr(error))
            os._exit(120)
    os.close(read_fd)
    result = dict(command=command, action=action, supervisor=identity(os.getpid()), reaped=[], delivery=False)
    known = {parent: identity(parent)}
    try:
        meta = wait_until(lambda: json.loads((output / 'parent.json').read_text()) if (output / 'parent.json').exists() else None)
        for pid in (meta['sibling'], meta['child']):
            known[pid] = identity(pid)
        wait_until(lambda: (output / 'sibling.json').exists())
        def readiness():
            path = output / 'child.stdout'
            if not path.exists():
                return None
            for line in path.read_text().splitlines():
                try:
                    item = json.loads(line)
                    if item.get('ready'):
                        return item
                except ValueError:
                    pass
            return None
        ready = wait_until(readiness, 45)
        result['child_ready'] = ready
        for pid in (meta['sibling'], meta['child']):
            known[pid] = identity(pid)
        members = group_members(parent)
        validate_group(result['supervisor'], identity(parent), known[meta['sibling']], known[meta['child']], members)
        result['before_delivery'] = members
        target = meta['child']
        if ready.get('linux_tgid', target) != target:
            raise RuntimeError('reported Linux TGID differs from supervised child')
        maps = Path(f'/proc/{target}/maps').read_text()
        (output / 'child.maps').write_text(maps)
        authenticated = {}
        for suffix, expected in (images or {}).items():
            line = next(line for line in maps.splitlines() if line.endswith(suffix) and line.split()[1] == 'r-xp')
            span = line.split()[0]
            path = Path(f'/proc/{target}/map_files/{span}')
            fd = os.open(path, os.O_RDONLY | os.O_NOATIME)
            with os.fdopen(fd, 'rb') as stream:
                actual = hashlib.sha256(stream.read()).hexdigest()
                metadata = os.fstat(stream.fileno())
            if actual != expected:
                raise RuntimeError('mapped image hash differs: ' + suffix)
            authenticated[suffix] = dict(sha256=actual, maps_line=line,
                inode=metadata.st_ino, device=metadata.st_dev)
        result['authenticated_images'] = authenticated
        if branch:
            line = authenticated[branch['image']]['maps_line']
            base = int(line.split()[0].split('-')[0], 16) - int(line.split()[2], 16)
            fd = os.open(f'/proc/{target}/mem', os.O_RDONLY)
            try:
                actual = os.pread(fd, len(bytes.fromhex(branch['hex'])), base + branch['vm']).hex()
            finally:
                os.close(fd)
            result['branch_memory'] = dict(address=base + branch['vm'], hex=actual)
            if actual != branch['hex']:
                raise RuntimeError('live branch bytes differ')
        # No shell, debugger, service or unknown process may be in this group.
        os.write(write_fd, action.encode())
        result['delivery'] = True
        if action == 'S':
            wait_until(lambda: identity(meta['child'])['state'] in ('T', 't'))
            time.sleep(.1)
            result['stopped_states'] = [identity(pid) for pid in known]
            for pid, saved in known.items():
                if identity(pid)['start_ticks'] != saved['start_ticks']:
                    raise RuntimeError('identity changed before positive-pid continue')
                os.kill(pid, signal.SIGCONT)
            os.write(write_fd, b'Q')
        wait_until(lambda: (output / 'waits.jsonl').exists() and any(
            p['pid'] == meta['child'] and (p['exited'] or p['signaled'])
            for p in map(json.loads, (output / 'waits.jsonl').read_text().splitlines())))
        time.sleep(.1)
        result['parent_sigterm_count'] = shared[0]
        result['sibling_sigterm_count'] = shared[1]
    except BaseException as error:
        result['error'] = repr(error)
    finally:
        shared[2] = 1
        os.close(write_fd)
        # Positive PID cleanup only, with birth identity checks. Never killpg.
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            try:
                pid, status = os.waitpid(-1, os.WNOHANG)
            except ChildProcessError:
                break
            if pid:
                result['reaped'].append(dict(pid=pid, raw_status=status))
            time.sleep(.02)
        else:
            for pid, saved in known.items():
                try:
                    current = identity(pid)
                    if current['start_ticks'] == saved['start_ticks'] and current['state'] != 'Z':
                        os.kill(pid, signal.SIGCONT)
                        os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            deadline = time.monotonic() + 4
            while time.monotonic() < deadline:
                try:
                    pid, status = os.waitpid(-1, os.WNOHANG)
                except ChildProcessError:
                    break
                if pid:
                    result['reaped'].append(dict(pid=pid, raw_status=status))
                time.sleep(.02)
        result['remaining_group'] = group_members(parent)
        result['finished'] = time.time()
        (output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--command-json', required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--action', choices=['T', 'L', 'S', 'F'], default='T')
    parser.add_argument('--images-json', default='{}')
    parser.add_argument('--branch-json', default='null')
    args = parser.parse_args()
    result = run(json.loads(args.command_json), args.output, args.action,
                 json.loads(args.images_json), json.loads(args.branch_json))
    print(json.dumps(result, indent=2))
    return int('error' in result or bool(result['remaining_group']))


if __name__ == '__main__':
    raise SystemExit(main())
