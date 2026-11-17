"""Cgroup-only perf recording; refuses a host-wide or missing scope."""
import argparse
from pathlib import Path
import signal
import subprocess
import time


def record_command(group, output, perf='perf'):
    if not group.startswith('/') or group == '/' or '..' in group.split('/'):
        raise ValueError('a specific absolute cgroup is required')
    return [perf, 'record', '-a', '-e', 'cpu-clock', '--cgroup', group.lstrip('/'),
            '-F', '49', '-m', '8M', '--synth', 'no', '--no-bpf-event', '--call-graph', 'fp', '--namespaces', '-o', str(output)]


def record(group, output, stop, perf='perf'):
    if not (Path('/sys/fs/cgroup')/group.lstrip('/')).is_dir():
        raise ValueError('cgroup does not exist')
    child = subprocess.Popen(record_command(group, output, perf))
    try:
        while not Path(stop).exists():
            if child.poll() is not None:
                raise RuntimeError(f'perf exited early: {child.returncode}')
            time.sleep(.2)
    finally:
        if child.poll() is None:
            child.send_signal(signal.SIGINT)
        code = child.wait(timeout=30)
    if code not in (0, -signal.SIGINT):
        raise RuntimeError(f'perf failed: {code}')


if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('group');p.add_argument('output');p.add_argument('stop');p.add_argument('--perf',default='perf')
    a=p.parse_args();record(a.group,a.output,a.stop,a.perf)
