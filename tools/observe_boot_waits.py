"""Cgroup-scoped scheduler observer. No ptrace and no Apple code changes."""
import argparse
import json
from pathlib import Path
import signal
import subprocess
import time


def script(group, tids):
    if not group.startswith('/') or group == '/' or '..' in group.split('/'):
        raise ValueError('specific cgroup required')
    if not tids or any(not isinstance(t, int) or t <= 0 for t in tids):
        raise ValueError('positive seed tids required')
    seed = ''.join(f'@member[{t}] = 1;' for t in tids)
    return r'''
BEGIN { SEED printf("READY\n"); }
tracepoint:sched:sched_process_fork /cgroup == cgroupid("GROUP")/ {
 @member[args->child_pid] = 1;
 printf("F %llu %d %d\n", nsecs, args->parent_pid, args->child_pid);
}
tracepoint:raw_syscalls:sys_enter /@member[tid]/ {
 @call[tid] = args->id; @enter[tid] = nsecs;
}
tracepoint:raw_syscalls:sys_exit /@member[tid]/ {
 if (@enter[tid] && nsecs - @enter[tid] > 5000000) {
 printf("C %llu %d %d %lld %llu\n", nsecs, tid, args->id, args->ret, nsecs - @enter[tid]);
 }
 delete(@enter[tid]); delete(@call[tid]);
}
tracepoint:sched:sched_switch /@member[args->prev_pid] || @member[args->next_pid]/ {
 if (@member[args->prev_pid]) {
 printf("O %llu %d %ld\n", nsecs, args->prev_pid, args->prev_state);
 if (args->prev_state != 0 && args->prev_state != 256) {
 @out[args->prev_pid] = nsecs; @kernel[args->prev_pid] = kstack(16);
 @user[args->prev_pid] = ustack(16); @sc[args->prev_pid] = @call[args->prev_pid];
 }
 }
 if (@member[args->next_pid]) { printf("I %llu %d\n", nsecs, args->next_pid); }
}
tracepoint:sched:sched_waking /@member[args->pid]/ {
 printf("W %llu %d %d %s\n", nsecs, args->pid, tid, comm);
 if (@out[args->pid] && nsecs - @out[args->pid] > 5000000) {
 printf("L %llu %d %d %s %llu %d\n", nsecs, args->pid, tid, comm, nsecs - @out[args->pid], @sc[args->pid]);
 printf("STACK %d %s %s\n", args->pid, @kernel[args->pid], @user[args->pid]);
 }
 delete(@out[args->pid]); delete(@kernel[args->pid]); delete(@user[args->pid]); delete(@sc[args->pid]);
}
tracepoint:sched:sched_process_exit /@member[tid]/ {
 printf("E %llu %d\n", nsecs, tid); delete(@member[tid]);
}
END { clear(@member); clear(@call); clear(@enter); clear(@out); clear(@kernel); clear(@user); clear(@sc); }
'''.replace('SEED', seed).replace('GROUP', '/sys/fs/cgroup' + group)


def collect(group, output, stop):
    root = Path('/sys/fs/cgroup' + group)
    tids = [int(t) for t in (root / 'cgroup.threads').read_text().split()]
    program = script(group, tids)
    Path(str(output) + '.bt').write_text(program)
    Path(str(output) + '.clock.json').write_text(json.dumps(dict(unix=time.time(), monotonic_ns=time.monotonic_ns(), tids=tids, group=group)))
    with Path(output).open('w') as out:
        child = subprocess.Popen(['bpftrace', '-q', '-e', program], stdout=out)
        try:
            while not Path(stop).exists():
                if child.poll() is not None:
                    raise RuntimeError(f'observer exited {child.returncode}')
                time.sleep(.2)
        finally:
            if child.poll() is None:
                child.send_signal(signal.SIGINT)
            code = child.wait(timeout=30)
    if code != 0:
        raise RuntimeError(f'bpftrace exit {code}')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('group'); p.add_argument('output'); p.add_argument('stop')
    a = p.parse_args(); collect(a.group, a.output, a.stop)
