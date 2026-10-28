"""Trace transport of a fresh original parent, without instruction breakpoints."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import time
from observe_display_send import Capture
from run_display_owned_server import identity


def find_target(target):
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():
            continue
        try:
            argv0 = (proc/'cmdline').read_bytes().split(b'\0')[0]
            exact = argv0 == os.fsencode(target)
            mapped = False
            if not exact and argv0 == os.fsencode(Path(target).name):
                canonical = Path(target.removeprefix('/Volumes/SystemRoot'))
                st = canonical.stat()
                for line in (proc/'maps').read_text().splitlines():
                    fields = line.split()
                    major, minor = (int(x,16) for x in fields[3].split(':'))
                    if int(fields[4]) == st.st_ino and os.makedev(major,minor) == st.st_dev:
                        mapped = True
                        break
            if exact or mapped:
                row = identity(int(proc.name))
                if row['state'] not in ('Z', 'X'):
                    return row
        except (FileNotFoundError, ProcessLookupError):
            pass
    return None


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--target', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--arm-log')
    a = p.parse_args()
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=False)
    started = time.time()
    (out/'armed.json').write_text(json.dumps(dict(unix=started, target=a.target)))
    cap = None
    try:
        while time.time()-started < 390 and not (out/'stop').exists():
            if a.arm_log:
                arm = Path(a.arm_log)
                if not arm.exists() or b'client_main_enter' not in arm.read_bytes():
                    time.sleep(.01)
                    continue
            row = find_target(a.target)
            if row:
                # Canonical main-image hash is joined to mapped/live witnesses
                # by the independent controller; argv alone is not authentication.
                canonical = Path(a.target.removeprefix('/Volumes/SystemRoot'))
                (out/'selected.json').write_text(json.dumps(dict(identity=row,
                    unix=time.time(), canonical=str(canonical),
                    sha256=hashlib.sha256(canonical.read_bytes()).hexdigest(),
                    maps=(Path('/proc')/str(row['pid'])/'maps').read_text())))
                cap = Capture(row['pid'], row['birth'], out/'transport')
                break
            time.sleep(.01)
        if cap:
            while time.time()-started < 390 and not (out/'stop').exists():
                if cap.process.poll() is not None:
                    raise RuntimeError('parent tracer exited before stop')
                time.sleep(.05)
    finally:
        if cap:
            cap.close()
        (out/'receipt.json').write_text(json.dumps(dict(started_unix=started,
            finished_unix=time.time(), selected=cap is not None,
            scope='Linux transport syscall requests and returns; no upper instruction observation')))


if __name__ == '__main__':
    main()
