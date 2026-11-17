"""Run the scheduler observer on isolated synthetic processes before a lifetime."""
import json
from pathlib import Path
import subprocess
import time
from tools.qualify_container_perf import group

REPO = Path(__file__).resolve().parents[1]
EVIDENCE = REPO / '.cache/evidence/performance/20261117-boot-waits-r6'


def helper(name):
    return ['docker', 'run', '--rm', '--name', name, '--user', 'root', '--privileged', '--pid=host', '--cgroupns=host',
            '-v', '/sys/kernel/tracing:/sys/kernel/tracing:ro', '-v', '/sys/fs/cgroup:/sys/fs/cgroup:ro',
            '-v', '/usr/lib:/usr/lib:ro', '-v', '/usr/bin/bpftrace:/usr/bin/bpftrace:ro',
            '-v', f'{REPO}:{REPO}', '-v', '/tmp:/tmp', '-w', str(REPO), 'xsim-pf1:patched']


def qualify():
    gate = Path('/tmp/xsim-r6-synthetic-go'); gate.unlink(missing_ok=True)
    stop = Path('/tmp/xsim-r6-synthetic-stop'); stop.unlink(missing_ok=True)
    output = Path(f'/tmp/xsim-r6-synthetic-{time.time_ns()}.trace')
    names = []
    child = None
    start = time.time()
    try:
        for name in ['xsim-pf6-synthetic', 'xsim-pf6-outside']:
            subprocess.run(['docker', 'run', '-d', '--rm', '--name', name, '-v', f'{REPO}:{REPO}:ro', '-v', '/tmp:/tmp',
                            'xsim-pf1:patched', 'python3', str(REPO/'tests/fixtures/boot_waits_fixture.py')], check=True)
            names.append(name)
        scope = group(names[0])
        outside = json.loads(subprocess.check_output(['docker', 'inspect', names[1]]))[0]['State']['Pid']
        cmd = helper('xsim-pf6-observer') + ['python3', '-m', 'tools.observe_boot_waits', scope, str(output), str(stop)]
        with (EVIDENCE/'synthetic-stderr.log').open('w') as err:
            child = subprocess.Popen(cmd, stderr=err)
            deadline = time.monotonic() + 45
            while not output.exists() or 'READY' not in output.read_text():
                if child.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError('synthetic observer did not become ready')
                time.sleep(.2)
            gate.touch(); time.sleep(3)
            stop.touch(); code = child.wait(timeout=40)
        text = output.read_text()
        lines = [line.split() for line in text.splitlines() if line.startswith(('O ', 'I ', 'W ', 'L ', 'F ', 'C '))]
        if code or any(str(outside) == row[2] for row in lines):
            raise RuntimeError('scope failure')
        # Actual returns: read/socket returns one byte; nanosleep completes successfully.
        calls = [row for row in lines if row[0] == 'C']
        if not any(row[3:5] == ['0', '1'] for row in calls):
            raise RuntimeError('blocked file read not recorded')
        if not any(row[3] in ('45', '47') for row in calls):
            raise RuntimeError('socket wait not recorded')
        if not all(any(row[0] == 'L' and row[4] == 'r6-waker' and row[6] == call for row in lines) for call in ('0', '45')):
            raise RuntimeError('socket/file waker not recorded')
        if not any(row[0] == 'L' and row[4].startswith('swapper') and row[6] == '230' and int(row[5]) > 700000000 for row in lines):
            raise RuntimeError('timer expiration not attributed')
        targets = {int(t) for t in json.loads(Path(str(output)+'.clock.json').read_text())['tids']}
        targets.update(int(row[3]) for row in lines if row[0] == 'F')
        if any(int(row[2]) not in targets for row in lines):
            raise RuntimeError('event target outside cgroup')
        result = dict(command=cmd, exit_code=code, elapsed=time.time()-start, outside_pid=outside, trace=str(output), bytes=output.stat().st_size)
        (EVIDENCE/'synthetic-qualified.json').write_text(json.dumps(result, indent=2))
    finally:
        stop.touch()
        if child is not None and child.poll() is None:
            child.wait(timeout=40)
        for name in names:
            subprocess.run(['docker', 'stop', '-t', '1', name], capture_output=True)


if __name__ == '__main__':
    qualify()
