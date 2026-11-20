"""Attach the crash observer to successive icon agents, one at a time.

Runs inside the lifetime container as root. Selects targets by executable
mapping (never command text), waits until libobjc is mapped so the throw entry
can be found, refuses a target that already has a tracer, and writes one
directory per capture under ROOT: target.json, command.json, capture.json,
gdb.stdout/stderr and exit.json. Stops after COUNT captures, at the deadline,
or when the file ROOT/stop appears.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from tools.bootstrap_signal_target import targets
from tools.icon_exception_launch_observer import breakpoint_address

AGENT = '/System/Library/CoreServices/iconservicesagent'
HERE = Path(__file__).resolve().parent


def pick(seen, rows, read_maps):
    for row in rows:
        key = (row['pid'], row['starttime'])
        if key in seen or row['tracer_pid']:
            continue
        try:
            address = breakpoint_address(read_maps(row['pid']))
        except OSError:
            continue
        if address is not None:
            return row, address
    return None


def run(root, count=3, seconds=1500, find=targets, gdb='gdb'):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    end = time.monotonic() + seconds
    seen, done = set(), 0
    read_maps = lambda pid: Path('/proc/%d/maps' % pid).read_text()
    while done < count and time.monotonic() < end and not (root / 'stop').exists():
        chosen = pick(seen, find(AGENT), read_maps)
        if not chosen:
            time.sleep(0.05)
            continue
        row, address = chosen
        seen.add((row['pid'], row['starttime']))
        done += 1
        out = root / ('capture-%d' % done)
        out.mkdir()
        (out / 'target.json').write_text(json.dumps(dict(row, breakpoint=address, unix=time.time()), indent=1))
        cfg = dict(starttime=row['starttime'], breakpoint=address, output=str(out / 'capture.json'), max_events=12)
        argv = [gdb, '-q', '-nx', '-batch', '-p', str(row['pid']), '-x', str(HERE / 'icon_crash_observer.py')]
        env = dict(os.environ, XSIM_CRASH_CONFIG=json.dumps(cfg), PYTHONPATH=str(HERE.parent))
        start = time.time()
        (out / 'command.json').write_text(json.dumps(dict(command=argv, config=cfg, unix=start), indent=1))
        with (out / 'gdb.stdout').open('w') as stdout, (out / 'gdb.stderr').open('w') as stderr:
            proc = subprocess.Popen(argv, env=env, stdout=stdout, stderr=stderr)
            try:
                status = proc.wait(timeout=max(5, min(300, end - time.monotonic())))
            except subprocess.TimeoutExpired:
                proc.send_signal(2)
                status = proc.wait(timeout=30)
        (out / 'exit.json').write_text(json.dumps(dict(exit_code=status, elapsed=time.time() - start)))
    return done


if __name__ == '__main__':
    print(run(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 3))
