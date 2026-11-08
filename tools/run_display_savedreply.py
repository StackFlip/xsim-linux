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
           'XSIM_RENDER_OUTPUT=' + str(root / 'application-followup'), 'XSIM_RENDER_PREFIX=' + str(prefix),
           'XSIM_DISPLAY_SYSTEMSTATUS=1', 'python3', '/home/sal/dev/xsim-linux/tools/measure_display_threadpolicy.py']
    observer = subprocess.Popen(cmd, stdout=(root / 'followup.stdout').open('wb'), stderr=(root / 'followup.stderr').open('wb'))
    save(root / 'followup-launch.json', dict(command=cmd, pid=observer.pid, unix=time.time()))
    while child.poll() is None:
        with (root / 'host-load.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(unix=time.time(), load=os.getloadavg(), proc_loadavg=Path('/proc/loadavg').read_text())) + '\n')
        time.sleep(10)
    save(root / 'launcher-result.json', dict(exit_code=child.returncode, elapsed_seconds=time.time()-started, unix=time.time(), observer_exit_code=observer.poll()))
    return child.returncode


if __name__ == '__main__':
    sys.exit(main(*sys.argv[1:]))
