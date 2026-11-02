#!/usr/bin/env python3
"""Build and run one read-only authored cwd probe on the accepted kernel owner."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path('/mnt/DATA/xsim-linux-cache')
PREFIX = CACHE / 'native-sandbox-v54-r1-prefix'
OVERLAY = CACHE / 'ios26-sandbox-v54-r1-overlay'
SNAPSHOT = CACHE / 'native-sandbox-provider-v54-accepted-r1/snapshot.json'
DMG_SHA = 'e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29'


def record(output, name, command, timeout=180):
    command = [str(x) for x in command]
    started = time.monotonic()
    out, err = output / (name + '.stdout'), output / (name + '.stderr')
    timed_out = False
    with out.open('wb') as stdout, err.open('wb') as stderr:
        try:
            result = subprocess.run(command, stdout=stdout, stderr=stderr, timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            result = subprocess.CompletedProcess(command, 124)
    result.stdout, result.stderr = out.read_bytes(), err.read_bytes()
    receipt = dict(command=command, exit_code=result.returncode,
                   timed_out=timed_out,
                   elapsed_seconds=time.monotonic() - started,
                   stdout=str(out), stderr=str(err),
                   stdout_sha256=hashlib.sha256(result.stdout).hexdigest(),
                   stderr_sha256=hashlib.sha256(result.stderr).hexdigest())
    (output / (name + '.json')).write_text(json.dumps(receipt, indent=2) + '\n')
    return result


def build(output):
    source = ROOT / 'native/getcwd_probe.c'
    obj, program = output / 'getcwd_probe.o', output / 'getcwd_probe_sim'
    result = record(output, 'compile', ['clang-19', '--target=x86_64-apple-ios26.5-simulator',
        '-ffreestanding', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
        '-fno-stack-protector', '-c', source, '-o', obj])
    result.check_returncode()
    result = record(output, 'imports', ['llvm-nm-19', '--undefined-only', '--just-symbol-name', obj])
    result.check_returncode()
    symbols = result.stdout.decode().split()
    stub = output / 'system.tbd'
    stub.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-ios-simulator ]\n'
                    'install-name: /usr/lib/libSystem.B.dylib\nexports:\n'
                    '  - targets: [ x86_64-ios-simulator ]\n    symbols: [ ' + ', '.join(symbols) + ' ]\n...\n')
    record(output, 'link', ['ld64.lld', '-arch', 'x86_64', '-platform_version',
        'ios-simulator', '26.5', '26.5', stub, obj, '-o', program]).check_returncode()
    (output / 'build-pins.json').write_text(json.dumps(dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        executable_sha256=hashlib.sha256(program.read_bytes()).hexdigest()), indent=2) + '\n')
    return program


def syscall_counts(trace):
    """Count the probe thread between its write markers, excluding startup."""
    pid = None
    counts = Counter()
    complete = False
    for line in trace.splitlines():
        match = re.match(r'\s*(\d+)\s+(?:[0-9.]+\s+)?(\w+)\(', line)
        if not match:
            continue
        if 'GETCWD_BEGIN\\n' in line:
            pid = match[1]
            continue
        if pid != match[1]:
            continue
        if 'GETCWD_END\\n' in line or 'GETCWD_TIMEOUT\\n' in line:
            complete = 'GETCWD_END' in line
            break
        counts[match[2]] += 1
    return dict(pid=pid, completed=complete, syscalls=dict(counts), total=sum(counts.values()))


def execute(output, cwd, after_pre_main=False):
    if after_pre_main:
        prior = (output / 'live.stdout').read_text()
        if 'GETCWD_BEGIN' in prior or 'Library not loaded:' not in prior:
            raise RuntimeError('prior launch is not an authenticated pre-main refusal')
        for suffix in ('.json', '.stdout', '.stderr', '.strace'):
            (output / ('live' + suffix)).rename(output / ('pre-main' + suffix))
    # A retained intent prevents an accidental second live probe after an error.
    intent = 'measured-intent.json' if after_pre_main else 'live-intent.json'
    with (output / intent).open('x') as stream:
        json.dump(dict(prefix=str(PREFIX), cwd=cwd, container='xsim-native'), stream)
    record(output, 'disk-floor', ['python3', ROOT / 'tools/disk_floor.py']).check_returncode()
    record(output, 'provider-pins', ['docker', 'exec', 'xsim-native', 'sha256sum',
        '/usr/bin/darlingserver', '/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib',
        '/usr/libexec/darling/usr/lib/system/libxsim_kernel.dylib']).check_returncode()
    expected = json.loads(SNAPSHOT.read_text())['files']
    actual = (output / 'provider-pins.stdout').read_text().splitlines()
    for line in actual:
        sha, path = line.split()
        if expected[Path(path).name] != sha:
            raise RuntimeError('installed provider differs from accepted snapshot')
    (output / 'runtime-pins.json').write_text(json.dumps(dict(dmg_sha256=DMG_SHA,
        dmg_sha_authority='bootstrap original-pins.json, ba837d4; this probe runs only authored code',
        provider_snapshot_sha256=hashlib.sha256(SNAPSHOT.read_bytes()).hexdigest()), indent=2) + '\n')
    docker = ['docker', 'exec', '--user', 'root', '--env', 'DPREFIX=' + str(PREFIX), 'xsim-native']
    record(output, 'server-startup', [*docker, 'timeout', '--kill-after=3', '45',
        'darling', 'shell', '/usr/bin/true'], timeout=50).check_returncode()
    processes = record(output, 'server-identity', [*docker, 'ps', '-eo', 'pid=,stat=,args='])
    processes.check_returncode()
    pids = [line.split()[0] for line in processes.stdout.decode().splitlines()
            if 'darlingserver ' + str(PREFIX) + ' ' in line and not line.split()[1].startswith('Z')]
    if len(pids) != 1:
        raise RuntimeError('expected exactly one accepted owned server')
    return launch_ready(output, cwd, pids[0])


def launch_ready(output, cwd, server_pid):
    if (output / 'live.json').exists() or (output / 'live.strace').exists():
        raise RuntimeError('a measured launch already exists')
    with (output / 'measured-launch.json').open('x') as stream:
        json.dump(dict(server_pid=server_pid, cwd=cwd), stream)
    docker = ['docker', 'exec', '--user', 'root', '--env', 'DPREFIX=' + str(PREFIX), 'xsim-native']
    record(output, 'measured-disk-floor', ['python3', ROOT / 'tools/disk_floor.py']).check_returncode()
    record(output, 'namespace-library-readable', [*docker, 'nsenter', '-t', server_pid, '-m',
        'sha256sum', '/ios-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/'
        'iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/usr/lib/libSystem.B.dylib']).check_returncode()
    # Start the authored executable in the server's mount namespace through the
    # documented loader/vchroot boundary. Only this process tree is traced.
    guest_overlay = '/Volumes/SystemRoot' + str(OVERLAY)
    program = '/Volumes/SystemRoot' + str(output / 'getcwd_probe_sim')
    trace = output / 'live.strace'
    command = [*docker, 'timeout', '--kill-after=5', '115', 'nsenter', '-t', server_pid, '-m',
        'strace', '-f', '--seccomp-bpf', '-e', 'trace=!read,pread64,getcpu',
        '-qq', '-ttt', '-s', '512', '-o', str(trace), 'env',
        '__mldr_sockpath=' + str(PREFIX / '.darlingserver.sock'),
        '__mldr_DYLD_ROOT_PATH=/usr/libexec/darling',
        '/usr/libexec/darling/usr/libexec/darling/mldr',
        '/usr/libexec/darling/usr/libexec/darling/vchroot', str(PREFIX), '/usr/bin/env',
        *[name + '=' + guest_overlay for name in ['DYLD_ROOT_PATH', 'IPHONE_SIMULATOR_ROOT', 'SIMULATOR_ROOT']],
        program, cwd]
    result = record(output, 'live', command, timeout=175)
    if trace.exists():
        (output / 'syscall-counts.json').write_text(json.dumps(syscall_counts(trace.read_text()), indent=2) + '\n')
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--cwd')
    parser.add_argument('--after-pre-main-refusal', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if args.execute:
        if not args.cwd:
            parser.error('--execute requires --cwd')
        return execute(output, args.cwd, args.after_pre_main_refusal)
    build(output)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
