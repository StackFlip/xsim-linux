#!/usr/bin/env python3
"""Fault-only capture. No breakpoints and no suppressed target signals."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time


def capture_gdb():
    import gdb
    out = Path(os.environ['XSIM_FAULT_OUTPUT'])
    gdb.execute('set pagination off')
    gdb.execute('set confirm off')
    gdb.execute('handle SIG35 nostop noprint pass')
    gdb.execute('handle SIGTRAP nostop noprint pass')
    gdb.execute('handle SIGILL stop print pass')
    gdb.execute('handle SIGSEGV stop print pass')
    (out / 'attached.json').write_text(json.dumps({'pid': gdb.selected_inferior().pid, 'unix': time.time()}))
    gdb.execute('continue')
    if not gdb.selected_inferior().pid:
        return
    pid = gdb.selected_inferior().pid
    proc = Path('/proc') / str(pid)
    for name in ('maps', 'status', 'stat', 'cmdline', 'environ', 'mountinfo'):
        (out / ('fault-' + name)).write_bytes((proc / name).read_bytes())
    for command in ('p $_siginfo', 'info registers', 'x/16bx $pc', 'x/12i $pc-16', 'info threads', 'thread apply all bt', 'thread apply all info registers', 'thread apply all x/128gx $sp'):
        try:
            print('XSIM_CAPTURE ' + command + '\n' + gdb.execute(command, to_string=True), flush=True)
        except gdb.error as error:
            print(str(error), flush=True)
    (out / 'fault.json').write_text(json.dumps({'pid': pid, 'pc': int(gdb.parse_and_eval('$pc')), 'unix': time.time()}))
    # Continue delivers the pending fault to the original handler/default action.
    gdb.execute('continue')
    if gdb.selected_inferior().pid:
        gdb.execute('detach')


def attach(pid, output):
    output = Path(output); output.mkdir(parents=True, exist_ok=True)
    proc = Path('/proc') / str(pid)
    (output / 'before-stat').write_bytes((proc / 'stat').read_bytes())
    (output / 'before-cmdline').write_bytes((proc / 'cmdline').read_bytes())
    env = dict(os.environ, XSIM_FAULT_OUTPUT=str(output))
    argv = ['gdb', '-q', '-nx', '-batch', '-p', str(pid), '-ex', 'source ' + str(Path(__file__).resolve())]
    start = time.time()
    with (output / 'stdout').open('wb') as stdout, (output / 'stderr').open('wb') as stderr:
        result = subprocess.run(argv, env=env, stdout=stdout, stderr=stderr, timeout=100)
    (output / 'command.json').write_text(json.dumps(dict(command=argv, exit_code=result.returncode, started_unix=start, elapsed_seconds=time.time()-start)))
    return result.returncode


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--pid', type=int)
    parser.add_argument('--target')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    out = Path(args.output); out.mkdir(parents=True, exist_ok=True)
    if args.pid:
        raise SystemExit(attach(args.pid, out))
    (out / 'ready.json').write_text(json.dumps({'unix': time.time(), 'target': args.target}))
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        for proc in Path('/proc').iterdir():
            if not proc.name.isdigit():
                continue
            try:
                if (proc / 'cmdline').read_bytes().split(b'\0')[0] == os.fsencode(args.target):
                    raise SystemExit(attach(int(proc.name), out))
            except (OSError, ValueError):
                continue
        time.sleep(.01)
    raise TimeoutError('target not observed')


try:
    import gdb
except ImportError:
    if __name__ == '__main__':
        main()
else:
    capture_gdb()
