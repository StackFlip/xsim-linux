#!/usr/bin/python3
"""Run unchanged unittest discovery with explicit bootstrap fixture configuration.

The private mount namespace gives default temporary fixtures short /tmp paths.
Only namespace setup has capabilities; the suite drops them before execution.
Docker commands are real exec calls restricted to synthetic bootstrap fixtures.
"""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
LARGE = Path('/mnt/DATA/xsim-linux-cache/bootstrap-full-suite-20261028-r1')
EVIDENCE = ROOT / '.cache/evidence/bootstrap-full-suite-20261028-r1'
COMMAND = ['python3', '-m', 'unittest', 'discover', '-s', 'tests']
ROOTS = {
    'XSIM_CONTAINER_REPLY_FIXTURE_ROOT': 'reply',
    'XSIM_OBSERVER_FIXTURE_EVIDENCE': 'fixtures',
    'XSIM_LS_QUALIFICATION_ROOT': 'store',
    'XSIM_SESSION_LOCK_TEST_ROOT': 'lock',
    'XSIM_TRANSPORT_TEST_ROOT': 'transport',
    'XSIM_SYSTEM_RECORD_TEST_ROOT': 'record',
    'XSIM_TASK_OBSERVER_TEST_ROOT': 'task',
    'XSIM_PARENT_UNLOAD_TEST_ROOT': 'unload',
    'XSIM_PARENT_STARTUP_TEST_ROOT': 'startup',
    'XSIM_PARENT_SIGNAL_ROUTE_TEST_ROOT': 'route',
    'XSIM_BUSY_QUALIFICATION_ROOT': 'busy',
    'XSIM_INDIGO_MODEL_EVIDENCE': 'indigo',
    'XSIM_SEMAPHORE_OBSERVER_EVIDENCE': 'semaphore',
    'XSIM_SESSION_LOCK_QUALIFICATION_OUTPUT': 'lock-retained',
    'XSIM_CONTEXT_TEST_ROOT': 'context',
    'XSIM_AUX_ROUTE_LIFECYCLE_TEST_ROOT': 'aux-route',
}


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + '\n')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def pins():
    paths = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
    paths += ['tools/run_bootstrap_test_suite.py', 'tests/test_bootstrap_test_suite.py']
    return {p: sha(ROOT / p) for p in sorted(set(paths))
            if p and (ROOT / p).is_file() and not p.endswith('.md')}


def record(directory, label, command, env=None):
    start = time.time()
    with (directory / (label + '.stdout')).open('xb') as out, (directory / (label + '.stderr')).open('xb') as err:
        result = subprocess.run(command, cwd=ROOT, env=env, stdout=out, stderr=err)
    receipt = dict(command=command, cwd=str(ROOT), environment=dict(env or os.environ),
                   exit_code=result.returncode, started_unix=start, elapsed_seconds=time.time()-start,
                   apple_image_sha256=None, provider_snapshot_execution=None)
    for name in ('stdout', 'stderr'):
        path = directory / (label + '.' + name)
        receipt[name] = str(path)
        receipt[name + '_sha256'] = sha(path)
    save(directory / (label + '.json'), receipt)
    return receipt


def docker_argv(args):
    if not args or args[0] != 'exec':
        raise ValueError('only synthetic Docker exec is permitted')
    i = 1
    while i < len(args) and args[i].startswith('-'):
        if args[i] in ('-i', '--interactive'):
            i += 1
        elif args[i] in ('--user', '-u', '--env', '-e', '--workdir', '-w') and i+1 < len(args):
            if args[i] in ('--env', '-e') and args[i+1].split('=', 1)[0] in ('DPREFIX', 'DOCKER_HOST', 'DOCKER_CONTEXT'):
                raise ValueError('provider environment forbidden')
            i += 2
        else:
            raise ValueError('unknown Docker option')
    if i >= len(args) or args[i] != 'xsim-bootstrap' or not args[i+1:]:
        raise ValueError('requires xsim-bootstrap synthetic command')
    command = args[i+1:]
    checked = []
    skip_value = False
    for index, value in enumerate(command):
        if skip_value:
            skip_value = False
            continue
        if value in ('-ex', '--eval-command', '-iex', '--init-eval-command') and index+1 < len(command):
            expression = command[index+1]
            shell = re.match(r'^\s*(?:shell(?:\s+|$)|!)(.*)$', expression, re.S)
            if shell:
                checked.extend(shlex.split(shell[1]))
            skip_value = True
            continue
        checked.append(value)
    for value in checked:
        if re.search(r'(?<![\w.-])(?:darling|launchd_sim|docker|launchctl)(?![\w.-])', value) or 'darlingserver' in value or 'DPREFIX=' in value:
            raise ValueError('runtime lifecycle command forbidden')
    return ['exec', '--env', 'PYTHONDONTWRITEBYTECODE=1', '--env',
            'PATH=/mnt/DATA/xsim-linux-cache/python/cpython-3.12.13-linux-x86_64-gnu/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin', *args[1:]]


def fixture_environment(work):
    env = {k: v for k, v in os.environ.items() if not k.startswith(('XSIM_', 'PYTHON', 'DOCKER_'))}
    env.update(PATH=str(work/'bin') + ':/usr/lib/llvm-19/bin:' + os.environ['PATH'],
               PYTHONPATH=str(ROOT) + ':' + str(ROOT/'tests'), PYTHONDONTWRITEBYTECODE='1',
               PYTHONHASHSEED='0', TMPDIR='/tmp', LC_ALL='C.UTF-8',
               DOCKER_HOST='unix:///var/run/docker.sock', DOCKER_CONFIG=str(work/'docker-config'),
               XSIM_OBSERVER_TEST_CONTAINER='xsim-bootstrap', XSIM_DISPLAY_CA_TEST_CONTAINER='xsim-bootstrap',
               XSIM_SUITE_WORK=str(work), XSIM_SUITE_GDB=shutil.which('gdb'))
    for key, leaf in ROOTS.items():
        path = work / leaf
        if leaf != 'semaphore':
            path.mkdir()
        assert not path.exists() if leaf == 'semaphore' else path.is_dir()
        env[key] = str(path)
    for key in ('LS', 'SESSION_LOCK', 'SYSTEM_RECORD', 'PARENT_UNLOAD', 'BUSY'):
        env['XSIM_' + key + '_GDB'] = str(work/'bin/gdb')
    return env


def owner(directory, label):
    argv = ['/usr/bin/docker', 'exec', '--user', 'root', '--env', 'PYTHONPATH=/workspace',
            'xsim-bootstrap', 'python3', '-B', '/workspace/tools/run_bootstrap_lsd_user_container.py',
            '--container-action', 'inspect', '--role', 'accepted', '--output', str(directory)]
    result = record(directory, label, argv)
    if result['exit_code']:
        raise RuntimeError('accepted owner check failed: ' + label)
    # Re-authenticate the retained bridge's lifetime, image, argv and socket.
    bridge = json.loads((Path('/mnt/DATA/xsim-linux-cache/bootstrap-lsd-mount-path-20261028-r1/live-bridge.json')).read_text())
    proc = Path('/proc') / str(bridge['pid'])
    raw = (proc/'stat').read_text()
    assert raw[raw.rindex(')')+2:].split()[19] == bridge['start']
    assert sha(proc/'exe') == bridge['exe_sha256']
    assert (proc/'cmdline').read_bytes().decode().split('\0') == bridge['argv']
    assert Path(bridge['socket']).is_socket()
    save(directory/(label+'-bridge.json'), dict(bridge, checked_unix=time.time()))


def drop_caps():
    class Header(ctypes.Structure):
        _fields_ = [('version', ctypes.c_uint32), ('pid', ctypes.c_int)]
    class Data(ctypes.Structure):
        _fields_ = [('effective', ctypes.c_uint32), ('permitted', ctypes.c_uint32), ('inheritable', ctypes.c_uint32)]
    libc = ctypes.CDLL(None, use_errno=True)
    assert libc.prctl(47, 4, 0, 0, 0) == 0
    assert libc.capset(ctypes.byref(Header(0x20080522, 0)), (Data*2)()) == 0
    caps = [r for r in Path('/proc/self/status').read_text().splitlines() if r.startswith(('CapInh:', 'CapPrm:', 'CapEff:', 'CapAmb:'))]
    assert all(int(r.split()[1], 16) == 0 for r in caps)
    return caps


def inside(work, receipt):
    subprocess.run(['/usr/bin/mount', '-t', 'tmpfs', '-o', 'size=64M,nosuid,nodev,mode=1777',
                    'xsim-authored-suite', '/tmp'], check=True)
    caps = drop_caps()
    env = json.loads((receipt/'configuration.json').read_text())
    save(receipt/'namespace.json', dict(capabilities=caps, mountinfo=Path('/proc/self/mountinfo').read_text()))
    before = pins()
    save(receipt/'source-before.json', before)
    result = record(receipt, 'full-suite', COMMAND, env)
    after = pins()
    save(receipt/'source-after.json', after)
    stderr = Path(result['stderr']).read_text(errors='replace')
    match = re.search(r'Ran (\d+) tests? in ([\d.]+)s', stderr)
    passed = result['exit_code'] == 0 and bool(match) and bool(re.search(r'^OK\s*$', stderr, re.M)) and before == after
    save(receipt/'summary.json', dict(passed=passed, tests=int(match[1]) if match else None,
         source_stable=before == after, skips=int(re.search(r'skipped=(\d+)', stderr)[1]) if 'skipped=' in stderr else 0,
         guarded_display_strict_qualification=False))
    return 0 if passed else 1


def main():
    if Path(sys.argv[0]).name == 'docker':
        args = docker_argv(sys.argv[1:])
        work = Path(os.environ['XSIM_SUITE_WORK']).resolve()
        assert work.is_relative_to(LARGE)
        with (work/'docker-argv.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(requested=sys.argv[1:], executed=args))+'\n')
        os.execv('/usr/bin/docker', ['/usr/bin/docker', *args])
    if Path(sys.argv[0]).name == 'gdb':
        os.execv(os.environ['XSIM_SUITE_GDB'], [os.environ['XSIM_SUITE_GDB'], *sys.argv[1:]])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--attempt', required=True, type=int)
    parser.add_argument('--inside', action='store_true')
    args = parser.parse_args()
    work = LARGE / ('attempt-' + str(args.attempt))
    receipt = EVIDENCE / work.name
    if args.inside:
        return inside(work, receipt)
    work.mkdir(parents=True)
    receipt.mkdir(parents=True)
    (work/'bin').mkdir()
    for name in ('docker', 'gdb'):
        (work/'bin'/name).symlink_to(Path(__file__).resolve())
    save(receipt/'configuration.json', fixture_environment(work))
    owner(receipt, 'owner-before')
    command = ['/usr/bin/unshare', '--user', '--map-current-user', '--keep-caps', '--mount',
               '--propagation', 'private', sys.executable, '-B', str(Path(__file__).resolve()),
               '--inside', '--attempt', str(args.attempt)]
    try:
        result = record(receipt, 'launcher', command)
    finally:
        owner(receipt, 'owner-after')
    return result['exit_code']


if __name__ == '__main__':
    sys.exit(main())
