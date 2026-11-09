"""Launch the qualified display replay and retain host load during migration."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def admitted(returncode, load):
    return returncode == 1 and load < 6


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def process_cpu():
    """Container-scoped ps lifetime CPU percentages, sampled every ten seconds."""
    command = ['docker', 'exec', '--user', 'root', 'xsim-display',
               'ps', '-eo', 'pid,comm,pcpu,args', '--sort=-pcpu']
    result = subprocess.run(command, capture_output=True, text=True)
    rows = []
    for line in result.stdout.splitlines()[1:]:
        parts = line.split(None, 3)
        if len(parts) != 4:
            continue
        pid, comm, cpu, args = parts
        if comm == 'mldr' or 'darlingserver' in args or '/Volumes/SystemRoot' in args:
            rows.append(dict(pid=int(pid), comm=comm, cpu_percent_lifetime=float(cpu), args=args))
    return dict(command=command, exit_code=result.returncode, stderr=result.stderr,
                darlingserver=[r for r in rows if 'darlingserver' in r['args']],
                top_five=[r for r in rows if 'darlingserver' not in r['args']][:5])


def qemu_cpu():
    command = ['ps', '-eo', 'pid,comm,pcpu,args', '--sort=-pcpu']
    result = subprocess.run(command, capture_output=True, text=True)
    rows = [line for line in result.stdout.splitlines()[1:]
            if len(line.split(None, 3)) == 4 and line.split(None, 3)[1].startswith('qemu')]
    return dict(command=command, exit_code=result.returncode, stderr=result.stderr, rows=rows)


def main(root, prefix):
    root, prefix = Path(root), Path(prefix)
    started = time.time()
    while True:
        census = subprocess.run(['pgrep', '-af', '[u]nittest|[m]easure_|[o]bserve_'], capture_output=True, text=True)
        load = os.getloadavg()
        row = dict(unix=time.time(), load=load, census=census.stdout,
                   census_stderr=census.stderr, census_returncode=census.returncode,
                   admitted=admitted(census.returncode, load[0]))
        with (root / 'load-gates.jsonl').open('a') as stream:
            stream.write(json.dumps(row) + '\n')
        if row['admitted']:
            break
        if time.time() - started >= 7200:
            save(root / 'launcher-result.json', dict(exit_code=1, reason='load-gate-deadline'))
            return 1
        time.sleep(120)
    subprocess.run(['python3', 'tools/disk_floor.py'], check=True,
                   stdout=(root / 'launch-disk-floor.stdout').open('w'))
    env = dict(os.environ, XSIM_RENDER_OUTPUT=str(root), XSIM_RENDER_PREFIX=str(prefix), XSIM_DISPLAY_SYSTEMSTATUS='1')
    cmd = ['setsid', 'nohup', 'python3', 'tools/measure_display_render_present.py', 'execute-passive']
    child = subprocess.Popen(cmd, env=env, stdout=(root / 'lifecycle.stdout').open('wb'), stderr=(root / 'lifecycle.stderr').open('wb'))
    save(root / 'launch.json', dict(command=cmd, environment={k: env[k] for k in env if k.startswith('XSIM_')}, pid=child.pid, unix=time.time()))
    cmd = ['setsid', 'nohup', 'docker', 'exec', '--user', 'root', 'xsim-display', 'env',
           *(['XSIM_DISPLAY_KEEP_SERVING=1'] if os.environ.get('XSIM_DISPLAY_KEEP_SERVING') == '1' else []),
           'XSIM_RENDER_OUTPUT=' + str(root / 'application-followup'), 'XSIM_RENDER_PREFIX=' + str(prefix),
           'XSIM_DISPLAY_SYSTEMSTATUS=1', 'python3', os.environ.get('XSIM_DISPLAY_OBSERVER', '/home/sal/dev/xsim-linux/tools/measure_display_threadpolicy.py')]
    observer = subprocess.Popen(cmd, stdout=(root / 'followup.stdout').open('wb'), stderr=(root / 'followup.stderr').open('wb'))
    save(root / 'followup-launch.json', dict(command=cmd, pid=observer.pid, unix=time.time()))
    clockstop = None
    if os.environ.get('XSIM_DISPLAY_CLOCKSTOP') == '1':
        from tools.measure_display_clockstop import ClockStop
        clockstop = ClockStop(root)
    while child.poll() is None:
        if clockstop is not None:
            reason = clockstop.check(time.time())
            if reason:
                save(root / 'clockstop-reason.json', dict(reason=reason, unix=time.time()))
                (root / 'finish').touch()
        with (root / 'host-load.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(unix=time.time(), load=os.getloadavg(), proc_loadavg=Path('/proc/loadavg').read_text(), process_cpu=process_cpu(), qemu_cpu=qemu_cpu() if os.environ.get('XSIM_DISPLAY_FRAME_CAPTURE') == '1' else None)) + '\n')
        time.sleep(10)
    save(root / 'launcher-result.json', dict(exit_code=child.returncode, elapsed_seconds=time.time()-started, unix=time.time(), observer_exit_code=observer.poll()))
    return child.returncode


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
