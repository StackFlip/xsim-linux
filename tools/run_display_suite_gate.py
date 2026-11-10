"""Wait for the exclusive suite before launching one detached display lifetime."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

COMMIT_PATHS = (
    'tests/observer_fixture.py', 'tests/test_bootstrap_group_reply_measurement.py',
    'tests/test_bootstrap_launchd_kernel_bridge.py', 'tests/test_bootstrap_launchd_port.py',
    'tests/test_display_backboardd_hid.py', 'tests/test_filesystem_identity_receiver.py',
    'tests/test_ls_context_lock_observer.py', 'tests/test_observer_fixture.py',
    'tools/observe_filesystem_identity_bootstrap.py',
)


def suite_processes(proc=Path('/proc')):
    found = []
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            args = (entry/'cmdline').read_bytes().split(b'\0')
        except OSError:
            continue
        unittest = args and Path(os.fsdecode(args[0])).name.startswith('python3') and b'-m' in args and b'unittest' in args
        hook = any(b'check_observers.py' in arg or b'.githooks/pre-commit' in arg for arg in args)
        if unittest or hook:
            found.append(int(entry.name))
    return sorted(found)


def committed(since):
    dirty = subprocess.check_output(['git', 'status', '--porcelain', '--', *COMMIT_PATHS], text=True)
    histories = {path: subprocess.check_output([
        'git', 'log', '-1', '--format=%H', '--since=@'+str(int(since)), '--', path], text=True).strip()
        for path in (COMMIT_PATHS[0], COMMIT_PATHS[-1])}
    return dict(ready=not dirty and all(histories.values()), dirty=dirty, histories=histories)


def eligible(stable, active, elapsed, commits_ready=True):
    # The later coordinator instruction forbids overlap even after 120 minutes.
    return commits_ready and not active and (stable or elapsed >= 7200)


def main(evidence):
    evidence = Path(evidence)
    environment = json.loads((evidence/'environment.json').read_text())
    started = json.loads((evidence/'gate-start.json').read_text())['unix']
    stable = evidence.parent/'test-suite-green-20261110/stable.json'
    while True:
        active = suite_processes()
        elapsed = time.time()-started
        exists = stable.exists()
        commits = committed(started)
        receipt = dict(unix=time.time(), elapsed=elapsed, stable_exists=exists,
                       unittest_or_hook_pids=active, commits=commits,
                       eligible=eligible(exists, active, elapsed, commits['ready']),
                       overlap=bool(active), timeout_override=elapsed >= 7200)
        (evidence/'gate.json').write_text(json.dumps(receipt, indent=2))
        if receipt['eligible']:
            break
        time.sleep(10)
    if exists:
        (evidence/'suite-stable.json').write_bytes(stable.read_bytes())
    command = [sys.executable, 'tools/disk_floor.py']
    start = time.time()
    result = subprocess.run(command, capture_output=True, text=True)
    (evidence/'disk.json').write_text(json.dumps(dict(command=command,
        exit_code=result.returncode, stdout=result.stdout, stderr=result.stderr,
        elapsed=time.time()-start), indent=2))
    result.check_returncode()
    command = [sys.executable, '-m', 'tools.run_display_fixedroot', 'detach']
    start = time.time()
    result = subprocess.run(command, env=dict(os.environ, **environment), capture_output=True, text=True)
    (evidence/'outer-launch.json').write_text(json.dumps(dict(command=command,
        environment=environment, exit_code=result.returncode, stdout=result.stdout,
        stderr=result.stderr, elapsed=time.time()-start), indent=2))
    result.check_returncode()


if __name__ == '__main__':
    main(sys.argv[1])
