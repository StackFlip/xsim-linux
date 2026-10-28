"""Passively record a synthetic command's descendants and gate publication.

No ptrace, signal delivery, fixture modification, or deadline substitution.
Outputs include process lifetime/start ticks, namespace links, syscall/wchan,
and gate inode transitions. Run as the synthetic fixture's existing owner.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time


def process(pid):
    base = Path('/proc') / str(pid)
    try:
        raw = (base / 'stat').read_text()
        fields = raw[raw.rindex(')') + 2:].split()
        row = dict(pid=pid, ppid=int(fields[1]), start=fields[19], state=fields[0])
    except (OSError, ValueError, IndexError):
        return None
    for name in ('status', 'wchan', 'syscall', 'cmdline'):
        try:
            row[name] = (base / name).read_bytes().replace(b'\0', b' ').decode(errors='replace')
        except OSError as error:
            row[name] = str(error)
    row['namespaces'] = {}
    for name in ('pid', 'mnt', 'user'):
        try:
            row['namespaces'][name] = os.readlink(base / 'ns' / name)
        except OSError as error:
            row['namespaces'][name] = str(error)
    return row


def gates(root):
    result = {}
    for name in ('.publishing', 'ready', 'go', 'abort', 'consumed'):
        for path in root.glob('*/caller/prelookup/' + name):
            try:
                st = path.lstat()
                result[str(path)] = dict(inode=st.st_ino, uid=st.st_uid, gid=st.st_gid,
                    mode=oct(st.st_mode), size=st.st_size, links=st.st_nlink,
                    mtime_ns=st.st_mtime_ns, ctime_ns=st.st_ctime_ns)
            except OSError:
                pass
    return result


def observe(command, output, watch_root, interval=.01, settle=35):
    output.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    known = {}
    previous = {}
    with (output / 'stdout').open('xb') as out, (output / 'stderr').open('xb') as err, (output / 'events.jsonl').open('x') as events:
        child = subprocess.Popen(command, stdout=out, stderr=err)
        known[child.pid] = None
        ended = None
        while True:
            rows = {}
            # Read only the PID/PPID/start tuple to discover descendants first.
            parents = {}
            for path in Path('/proc').iterdir():
                if not path.name.isdecimal():
                    continue
                try:
                    raw = (path / 'stat').read_text()
                    f = raw[raw.rindex(')') + 2:].split()
                    parents[int(path.name)] = (int(f[1]), f[19])
                except (OSError, ValueError, IndexError):
                    pass
            changed = True
            while changed:
                changed = False
                for pid, (parent, start) in parents.items():
                    if parent in known and pid not in known:
                        known[pid] = start
                        changed = True
            for pid, start in list(known.items()):
                row = process(pid)
                if row is not None and (start is None or row['start'] == start):
                    known[pid] = row['start']
                    rows[str(pid)] = row
            current = dict(processes=rows, gates=gates(watch_root))
            if current != previous:
                events.write(json.dumps(dict(elapsed=time.monotonic()-started, unix=time.time(), **current)) + '\n')
                previous = current
            code = child.poll()
            if code is not None:
                if ended is None:
                    ended = time.monotonic()
                live = [r for r in rows.values() if r['pid'] != child.pid and r['state'] != 'Z']
                if not live or time.monotonic()-ended >= settle:
                    break
            time.sleep(interval)
    receipt = dict(command=command, cwd=os.getcwd(), exit_code=code,
        elapsed_seconds=time.monotonic()-started, observed_lifetimes=known,
        remaining_live=live, observer_identity=process(os.getpid()),
        apple_execution=False, provider_execution=False,
        scope='Passive /proc observation of unchanged synthetic controls; no deadline changes')
    (output / 'receipt.json').write_text(json.dumps(receipt, indent=2)+'\n')
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--watch-root', type=Path, required=True)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ['--'] else args.command
    if not command:
        parser.error('a synthetic command is required')
    return observe(command, args.output, args.watch_root)


if __name__ == '__main__':
    raise SystemExit(main())
