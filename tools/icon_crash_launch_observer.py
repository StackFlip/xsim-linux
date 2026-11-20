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
# libxpc __xpc_shmem_create_with_prot (x86_64 slice at file offset 0x4000,
# __TEXT vmaddr 0, fileoff 0): entry, after each mach_make_memory_entry_64,
# and the common exit. Disassembly: round2/xpc_shmem_create_with_prot.asm.txt.
PROBES = [
    dict(name='shmem_entry', module='/usr/lib/system/libxpc.dylib', vm=0x18c86, map_register='rdi',
         qwords={'return_address': '$rsp'}),
    dict(name='make_entry_1', module='/usr/lib/system/libxpc.dylib', vm=0x18ce1, qwords={'size_out': '$rbp-0x38'}),
    dict(name='make_entry_2', module='/usr/lib/system/libxpc.dylib', vm=0x18d0a, qwords={'size_out': '$rbp-0x38'}),
    dict(name='shmem_exit', module='/usr/lib/system/libxpc.dylib', vm=0x18d7a),
]


def module_address(maps, suffix, vm, fat=0x4000):
    """Runtime address of slice VM `vm` (for a __TEXT at vmaddr 0, fileoff 0)."""
    for line in maps.splitlines():
        fields = line.split(maxsplit=5)
        if len(fields) != 6 or not fields[5].endswith(suffix) or 'x' not in fields[1]:
            continue
        lo, hi = (int(n, 16) for n in fields[0].split('-'))
        offset = int(fields[2], 16)
        if offset <= vm + fat < offset + hi - lo:
            return lo + vm + fat - offset
    return None


def resolve_probes(maps, probes=PROBES):
    rows = []
    for probe in probes:
        address = module_address(maps, probe['module'], probe['vm'])
        if address is None:
            return None
        rows.append(dict({k: v for k, v in probe.items() if k not in ('module', 'vm')}, address=address,
                         module=probe['module'], vm=probe['vm']))
    return rows


def pick(seen, rows, read_maps, probes=()):
    for row in rows:
        key = (row['pid'], row['starttime'])
        if key in seen or row['tracer_pid']:
            continue
        try:
            maps = read_maps(row['pid'])
        except OSError:
            continue
        address = breakpoint_address(maps)
        resolved = resolve_probes(maps, probes) if probes else []
        if address is not None and resolved is not None:
            return row, address, resolved
    return None


def run(root, count=3, seconds=1500, find=targets, gdb='gdb', probes=PROBES):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    end = time.monotonic() + seconds
    seen, done = set(), 0
    read_maps = lambda pid: Path('/proc/%d/maps' % pid).read_text()
    while done < count and time.monotonic() < end and not (root / 'stop').exists():
        chosen = pick(seen, find(AGENT), read_maps, probes)
        if not chosen:
            time.sleep(0.05)
            continue
        row, address, resolved = chosen
        seen.add((row['pid'], row['starttime']))
        done += 1
        out = root / ('capture-%d' % done)
        out.mkdir()
        (out / 'target.json').write_text(json.dumps(dict(row, breakpoint=address, unix=time.time()), indent=1))
        cfg = dict(starttime=row['starttime'], breakpoint=address, output=str(out / 'capture.json'), max_events=12,
                   probes=resolved, max_probe_hits=60)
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
