"""Run the display capture with passive load and signal-sender receipts."""
import argparse
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import threading
import time

REPO = Path(__file__).resolve().parents[1]
PATTERNS = ('[u]nittest', '[m]easure_containermanager_fate.py --execute',
            '[o]bserve_bootstrap_store_replace')
STOP_SIGNALS = {signal.SIGTERM, signal.SIGINT, signal.SIGHUP}


def append(path, value):
    with Path(path).open('a') as stream:
        stream.write(json.dumps(value) + '\n')
        stream.flush()


def sender(pid):
    result = dict(si_pid=pid, si_uid=None, cmdline=None)
    try:
        p = Path('/proc') / str(pid)
        result['cmdline'] = (p / 'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace')
        result['si_uid'] = int(next(x for x in (p / 'status').read_text().splitlines()
                                     if x.startswith('Uid:')).split()[1])
    except (OSError, StopIteration):
        result['sender_unavailable'] = True
    return result


def parse_trace(line):
    match = re.search(r'-(\d+)\s+\[.*?signal_generate: sig=(\d+).*?comm=(.*?) pid=(\d+) grp=(\d+) res=(\d+)', line)
    if not match:
        return None
    pid, sig, comm, target, group, result = match.groups()
    return dict(sender(int(pid)), signal=int(sig), target_pid=int(target),
                target_comm=comm, group=int(group), result=int(result),
                unix_time=time.time(), raw=line.rstrip())


def contention(output):
    checks = []
    for pattern in PATTERNS:
        args = ['pgrep', '-af', pattern]
        start = time.monotonic()
        p = subprocess.run(args, capture_output=True, text=True)
        checks.append(dict(command=args, exit_code=p.returncode, stdout=p.stdout,
                           stderr=p.stderr, elapsed_seconds=time.monotonic()-start))
    row = dict(unix_time=time.time(), load_1min=os.getloadavg()[0], checks=checks)
    append(output, row)
    return row['load_1min'] < 6 and all(c['exit_code'] == 1 for c in checks)


def trace_signals(root):
    """Separate tracefs instance; leave all other owners' tracing untouched."""
    root = Path(root)
    instance = Path('/sys/kernel/tracing/instances') / ('xsim-display-' + str(os.getpid()))
    instance.mkdir()
    try:
        (instance / 'events/signal/signal_generate/enable').write_text('1')
        (instance / 'tracing_on').write_text('1')
        with (instance / 'trace_pipe').open() as pipe:
            (root / 'signal-trace-ready').touch()
            while not (root / 'signal-trace-stop').exists():
                if select.select([pipe], [], [], .2)[0]:
                    line = pipe.readline()
                    if line:
                        print(line, end='', flush=True)
    finally:
        (instance / 'tracing_on').write_text('0')
        (instance / 'events/signal/signal_generate/enable').write_text('0')
        instance.rmdir()


def trace_reader(process, output):
    for line in process.stdout:
        row = parse_trace(line)
        if row:
            append(output, row)


def run(root, prefix):
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    while not contention(root / 'contention.jsonl'):
        time.sleep(60)
    floor = subprocess.run([sys.executable, str(REPO / 'tools/disk_floor.py')], capture_output=True, text=True)
    append(root / 'prelaunch.jsonl', dict(command=floor.args, exit_code=floor.returncode,
        stdout=floor.stdout, stderr=floor.stderr, unix_time=time.time()))
    if floor.returncode:
        return floor.returncode
    trace = subprocess.Popen(['docker', 'exec', '--privileged', '--user', 'root', 'xsim-display',
        'python3', str(Path(__file__).resolve()), 'trace', str(root)], stdout=subprocess.PIPE,
        stderr=(root / 'signal-trace.stderr').open('w'), text=True)
    reader = threading.Thread(target=trace_reader, args=(trace, root / 'signal-senders.jsonl'))
    child = None
    started = time.time()
    received = None
    try:
        deadline = time.monotonic()+20
        while not (root / 'signal-trace-ready').exists():
            if trace.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError('signal sender tracer failed to become ready')
            time.sleep(.1)
        oldmask = signal.pthread_sigmask(signal.SIG_BLOCK, STOP_SIGNALS)
        args = [sys.executable, str(REPO / 'tools/measure_display_render_present.py'), 'execute-passive']
        env = dict(os.environ, XSIM_RENDER_OUTPUT=str(root), XSIM_RENDER_PREFIX=str(prefix))
        # The child restores its mask before Python installs cleanup handlers.
        child = subprocess.Popen(args, env=env, stdout=(root/'lifecycle.stdout').open('w'),
            stderr=(root/'lifecycle.stderr').open('w'),
            preexec_fn=lambda: signal.pthread_sigmask(signal.SIG_SETMASK, oldmask))
        reader.start()
        next_check = time.monotonic()
        while child.poll() is None:
            info = signal.sigtimedwait(STOP_SIGNALS, .2)
            if info:
                append(root/'wrapper-signals.jsonl', dict(sender(info.si_pid),
                    si_uid=info.si_uid, signal=info.si_signo, unix_time=time.time()))
                received = info.si_signo
                child.send_signal(info.si_signo)
            if time.monotonic() >= next_check:
                contention(root/'contention.jsonl')
                next_check = time.monotonic()+60
            if trace.poll() is not None:
                (root/'finish').touch()
                raise RuntimeError('signal sender tracer exited during capture')
        result = dict(command=args, environment={k: env[k] for k in ('XSIM_RENDER_OUTPUT', 'XSIM_RENDER_PREFIX')},
            exit_code=child.returncode, started_unix=started, finished_unix=time.time(),
            elapsed_seconds=time.time()-started, wrapper_signal=received)
        (root/'external-lifecycle.json').write_text(json.dumps(result, indent=2)+'\n')
        return 128+received if received else child.returncode
    finally:
        (root/'signal-trace-stop').touch()
        trace.wait(timeout=15)
        if reader.ident is not None:
            reader.join(timeout=15)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['run', 'trace'])
    parser.add_argument('root')
    parser.add_argument('--prefix')
    options = parser.parse_args()
    if options.mode == 'trace':
        trace_signals(options.root)
    else:
        sys.exit(run(options.root, options.prefix))
