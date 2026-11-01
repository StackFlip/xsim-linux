"""Capture actual server memory-copy iovecs with a qualified strace attachment."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import time
if __package__:
    from .run_display_owned_server import identity
else:
    from run_display_owned_server import identity


def tracers(pid):
    return {p.name: int(next(l.split()[1] for l in (p/'status').read_text().splitlines()
                            if l.startswith('TracerPid:')))
            for p in (Path('/proc')/str(pid)/'task').iterdir()}


class Capture:
    def __init__(self, pid, birth, output):
        self.pid, self.birth, self.output = pid, birth, Path(output)
        self.before = identity(pid)
        if self.before['birth'] != birth or any(tracers(pid).values()):
            raise ValueError('lifetime changed or already traced')
        self.output.mkdir(parents=True, exist_ok=False)
        self.command = ['strace', '-f', '-ttt', '-T', '-xx', '-s', '65536',
                        '-e', 'trace=process_vm_readv,process_vm_writev,recvmsg,recvmmsg,sendmsg,sendmmsg,read,write,recvfrom,sendto',
                        '-o', str(self.output/'copies.log'), '-p', str(pid)]
        self.started = time.time()
        self.stderr = (self.output/'stderr').open('wb')
        self.process = subprocess.Popen(self.command, stdout=subprocess.DEVNULL,
                                        stderr=self.stderr)
        try:
            deadline = time.monotonic()+10
            while time.monotonic()<deadline:
                if self.process.poll() is not None:
                    raise RuntimeError('tracer exited before readiness')
                rows = tracers(pid)
                if rows and all(rows.values()):
                    (self.output/'ready.json').write_text(json.dumps(dict(identity=self.before, tracers=rows, unix=time.time())))
                    return
                time.sleep(.01)
            raise RuntimeError('tracer did not attach all threads')
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.process.poll() is None:
            self.process.send_signal(signal.SIGINT)
        code = self.process.wait(timeout=15)
        self.stderr.close()
        try:
            after = identity(self.pid)
            if after['birth'] == self.birth and any(tracers(self.pid).values()):
                raise RuntimeError('target still traced')
        except FileNotFoundError:
            after = None
        try:
            os.waitpid(self.process.pid, os.WNOHANG)
        except ChildProcessError:
            echild = True
        else:
            raise RuntimeError('tracer wait status not consumed')
        row = dict(command=self.command, exit_code=code, before=self.before, after=after,
                   started_unix=self.started, finished_unix=time.time(),
                   elapsed_seconds=time.time()-self.started, echild=echild)
        (self.output/'receipt.json').write_text(json.dumps(row, indent=2))
        return row


def pending_registration(directory):
    for path in Path(directory).glob('*.json'):
        row=json.loads(path.read_text())
        if (row.get('outgoing_header') or {}).get('id')==1023:
            return str(path)
    return None


def arm_cancelled(output):
    return Path(output).with_suffix('.stop').exists()


def main():
    p=argparse.ArgumentParser();p.add_argument('--pid',type=int,required=True)
    p.add_argument('--birth',required=True);p.add_argument('--output',required=True);p.add_argument('--arm')
    a=p.parse_args()
    if a.arm:
        Path(a.output).with_suffix('.armed.json').write_text(json.dumps(dict(unix=time.time(),arm=a.arm)))
        deadline=time.monotonic()+300
        while not pending_registration(a.arm):
            if arm_cancelled(a.output):return
            if time.monotonic()>deadline:raise RuntimeError('registration arm timed out')
            time.sleep(.02)
    capture=Capture(a.pid,a.birth,a.output)
    try:
        deadline=time.monotonic()+900
        while time.monotonic()<deadline and not (Path(a.output)/'stop').exists():
            if capture.process.poll() is not None:raise RuntimeError('tracer exited during capture')
            time.sleep(.05)
    finally:capture.close()

if __name__=='__main__':main()
