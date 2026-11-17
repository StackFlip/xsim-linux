"""Run the bounded v1 qualification using the packaged lifetime controller."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from tools import cache_disk_gate, run_image_cache_lifetime as common
from tools.qualify_container_perf import helper, group

REPO = Path('/home/sal/dev/xsim-linux')
EVIDENCE = REPO / '.cache/evidence/clean-build/20261117-v1-base-r1'
BASE = Path('/mnt/DATA/xsim-linux-cache/v1')
BUILD = BASE / 'b1'
CONTAINER = 'xsim-rebase-v1-boot'
IMAGE = 'xsim-v1:base-r1'


def environment(root):
    template = json.loads((REPO / '.cache/evidence/rebase/20261117-rebase-r2c/lifetime3-command.json').read_text())['environment']
    return dict(os.environ, **{**template, 'XSIM_BUILD_OUTPUT': str(BUILD),
        'XSIM_DISPLAY_CONTAINER': CONTAINER, 'XSIM_RENDER_OUTPUT': str(root),
        'XSIM_RENDER_PREFIX': str(root / 'prefix'),
        'XSIM_DISPLAY_HOST_PROVIDER': str(BUILD / 'display'),
        'PYTHONPATH': str(BUILD / 'controller')})


def initializers(root):
    rows = {}
    for name in ('runningboardd', 'backboardd', 'SpringBoard'):
        lines = []
        for stream in ('stdout', 'stderr'):
            path = root / ('ui-logs/com.apple.' + name + '.' + stream + '.log')
            if path.exists():
                lines.extend(path.read_text(errors='replace').splitlines())
        rows[name] = [line for line in lines if 'ready_mask=7' in line]
    return rows


def classify(result, ready, fatal, empty):
    if fatal:
        return 'fail'
    if empty:
        return 'empty'
    if result.get('reason') == 'second-boot Settings first frame' and result.get('exit_code') == 0 and all(ready.values()):
        return 'pass'
    return 'fail'


def sampler_command():
    args = helper('xsim-v1-cpu')
    args[-1:-1] = ['-v', str(REPO) + ':' + str(REPO)]
    return args


def run(name):
    common.EVIDENCE = EVIDENCE
    root = BASE / name
    if root.exists():
        raise ValueError('fresh tree required')
    starts = [p for p in EVIDENCE.glob('r*-launch.json')
              if json.loads(p.read_text()).get('command') ==
              ['python3', '-B', '-m', 'tools.run_display_fixedroot', 'detach']]
    if len(starts) >= 6:
        raise ValueError('six controller starts exhausted')
    env = environment(root)
    def command(label, args, **kwargs):
        return common.command(name + '-' + label, args, **kwargs)
    cache_disk_gate.gate(EVIDENCE / 'disk-gates.jsonl', name + '-prepare')
    command('floor', [sys.executable, 'tools/disk_floor.py'])
    state = subprocess.run(['docker', 'inspect', CONTAINER], capture_output=True)
    if state.returncode == 0:
        prior = json.loads(state.stdout)[0]
        if prior['State']['Running']:
            raise RuntimeError('owned container still running')
        command('remove', ['docker', 'rm', CONTAINER])
    spec = json.loads(subprocess.check_output(['docker', 'inspect', 'xsim-display']))[0]
    args = ['docker', 'create', '--name', CONTAINER, '--cap-add', 'SYS_ADMIN', '--cap-add', 'SYS_PTRACE', '--device', '/dev/fuse', '--security-opt', 'seccomp=unconfined', '--security-opt', 'apparmor=unconfined']
    for mount in spec['Mounts']:
        args += ['--mount', 'type=bind,source=' + mount['Source'] + ',target=' + mount['Destination'] + ('' if mount['RW'] else ',readonly')]
    command('create', args + ['--workdir', '/workspace', IMAGE])
    command('start', ['docker', 'start', CONTAINER])
    observer = None
    stop = EVIDENCE / (name + '-stop-observers')
    try:
        command('mount', ['docker', 'exec', '--user', 'root', CONTAINER, 'sh', '-c', 'mkdir -p /ios-mount-root; /usr/local/bin/apfs-fuse -o ro,allow_other /runtime-image.dmg /ios-mount-root'])
        command('helper-hash', ['docker', 'exec', CONTAINER, 'sha256sum', '/usr/local/bin/apfs-fuse'])
        command('prepare', ['docker', 'exec', '--user', 'root', '-e', 'XSIM_DISPLAY_CONTAINER=' + CONTAINER, '--workdir', BUILD / 'controller', CONTAINER, 'python3', '-B', '-m', 'tools.prepare_clean_boot', BUILD, root])
        cache_disk_gate.gate(EVIDENCE / 'disk-gates.jsonl', name + '-launch')
        command('floor-launch', [sys.executable, 'tools/disk_floor.py'])
        scope = group(CONTAINER)
        args = sampler_command() + ['python3', '-m', 'tools.observe_container_cpu', scope, str(EVIDENCE / (name + '-cpu.jsonl')), str(stop)]
        common.note(name + ' sampler command ' + repr(args))
        log = (EVIDENCE / (name + '-cpu.log')).open('w')
        observer = subprocess.Popen(args, stdout=log, stderr=log)
        time.sleep(3)
        if observer.poll() is not None:
            raise RuntimeError('sampler failed')
        before = cache_disk_gate.reading()
        command('launch', ['python3', '-B', '-m', 'tools.run_display_fixedroot', 'detach'], env=env, cwd=BUILD / 'controller')
        while not (root / 'fixedroot-result.json').exists():
            time.sleep(20)
            common.note(name + ' running; initializers=' + str({k:bool(v) for k,v in initializers(root).items()}))
            if observer.poll() is not None:
                raise RuntimeError('sampler exited')
            if time.time() - before['unix'] > 3400:
                raise RuntimeError('controller exceeded outer bound')
        cache_disk_gate.record(before, cache_disk_gate.reading(before['device']), EVIDENCE / 'disk-gates.jsonl', name + '-lifetime', scope)
        result = json.loads((root / 'fixedroot-result.json').read_text())
        ready = initializers(root)
        text = (root / 'launchd-live.log').read_text(errors='replace')
        fatal = [line for line in text.splitlines() if any(s in line for s in ('SIGSEGV', 'SIGILL', 'SIGABRT')) and 'iconservices' not in line and any(s in line for s in ('SpringBoard', 'backboardd', 'darlingserver'))]
        crashes = [line for line in text.splitlines() if any(s in line for s in ('SIGSEGV', 'SIGILL', 'SIGABRT'))]
        wait = json.loads((root / 'home-wait.json').read_text()) if (root / 'home-wait.json').exists() else {}
        empty = not (root / 'tap.json').exists() and wait.get('reason') == 'SpringBoard log has not advanced for 300 seconds without home' and (wait.get('log_signature') is None or wait['log_signature'][1] == 0)
        record = dict(result=result, initializers=ready, fatal=fatal, crashes=crashes, outcome=classify(result, ready, fatal, empty))
        (EVIDENCE / (name + '-result.json')).write_text(json.dumps(record, indent=2))
        common.note(name + ' outcome ' + record['outcome'] + '; ' + repr(result))
        return record
    finally:
        stop.touch()
        if observer:
            observer.wait(timeout=40)
            log.close()
        command('final-top', ['docker', 'top', CONTAINER], check=False)
        command('stop', ['docker', 'stop', '-t', '30', CONTAINER], check=False)


if __name__ == '__main__':
    run(sys.argv[1])
