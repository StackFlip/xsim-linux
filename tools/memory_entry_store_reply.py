"""Build/measure the kernel owner's two-process CSStore memory-entry component.

Never installs. Each live attempt requires an explicit output directory and
retains an exclusive intent, provider hashes, disk-floor receipt and streams.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

from tools.observe_native_getcwd import record, DMG_SHA
from tools.build_sandbox_audit_token_probe import tbd

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path('/mnt/DATA/xsim-linux-cache')
PREFIX = CACHE / 'nsfr84p'
OVERLAY = CACHE / 'ios26-stat-family-device-v1-overlay'
RUNTIME = '/ios-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def build(output, source=None):
    output.mkdir(parents=True, exist_ok=False)
    source = source or ROOT / 'native/memory_entry_store_reply_probe.c'
    obj, program = output / 'probe.o', output / 'memory_entry_store_reply_probe_sim'
    record(output, 'compile', ['clang-19', '--target=x86_64-apple-ios26.5-simulator',
        '-ffreestanding', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
        '-fno-stack-protector', '-c', source, '-o', obj]).check_returncode()
    r = record(output, 'imports', ['llvm-nm-19', '--undefined-only', '--just-symbol-name', obj])
    r.check_returncode()
    tbd(output / 'system.tbd', sorted(set(r.stdout.decode().split())))
    record(output, 'link', ['ld64.lld', '-arch', 'x86_64', '-platform_version',
        'ios-simulator', '26.5', '26.5', output / 'system.tbd', obj, '-o', program]).check_returncode()
    (output / 'manifest.json').write_text(json.dumps(dict(source_sha256=sha(source),
        executable_sha256=sha(program)), indent=2) + '\n')
    return program


def parse(text):
    senders = [dict(zip(('case', 'flags', 'result', 'name', 'size'),
                       (int(n), int(flags, 16), int(result), int(name, 16), int(size))))
        for n, flags, result, name, size in re.findall(
            r'SENDER case=(\d+) shape=\S+ flags=0x([\da-f]+) result=(\d+) name=0x([\da-f]+) size=(\d+)', text)]
    clients = [dict(case=int(n), name=int(name, 16), disposition=int(disp))
        for n, name, disp in re.findall(r'CLIENT case=(\d+) received=0x([\da-f]+) disposition=(\d+)', text)]
    maps = [dict(zip(('case', 'map', 'map2', 'bytes', 'isolated'), map(int, row)))
        for row in re.findall(r'CLIENT_MAP case=(\d+) map=(-?\d+) map2=(-?\d+) bytes=(\d+) isolated=(\d+)', text)]
    if [r['case'] for r in senders] != list(range(5)) or [r['case'] for r in clients] != list(range(5)):
        raise ValueError('incomplete or repeated two-process measurements')
    if [r['case'] for r in maps] != list(range(5)) or 'SUMMARY server=0 child_status=0 component_only=1' not in text:
        raise ValueError('mapping/cleanup failed')
    return dict(senders=senders, clients=clients, maps=maps,
        original_xpc_roundtrip_pass='XPC_CLIENT receive=0 length=1048576 bytes=1 original_decoder=1' in text,
        copy_mapping_modes_pass='COPY_MAPPING_MODES shared=1 private_stable=1 future_copy=1' in text,
        copy_component_pass=all(senders[n]['result'] == 0 and 0 < clients[n]['name'] < 0xffffffff
            and clients[n]['disposition'] == 17 and maps[n]['map'] == 0
            and maps[n]['bytes'] == maps[n]['isolated'] == 1 for n in range(3)))


def measure(output, program, prefix=PREFIX, overlay=OVERLAY, snapshot=None):
    if not prefix.resolve().is_relative_to(CACHE) or not overlay.resolve().is_relative_to(CACHE):
        raise ValueError('owned cache paths required')
    output.mkdir(parents=True, exist_ok=False)
    (output / 'intent.json').write_text(json.dumps(dict(container='xsim-native', prefix=str(prefix),
        overlay=str(overlay), program=str(program), snapshot=str(snapshot))) + '\n')
    docker = ['docker', 'exec', '--user', 'root', 'xsim-native']
    def run(name, command, timeout=180):
        r = record(output, name, command, timeout); r.check_returncode(); return r
    ps = run('processes-before', [*docker, 'ps', '-eo', 'pid=,stat=,args='])
    servers = [line.split()[0] for line in ps.stdout.decode().splitlines()
        if 'darlingserver ' + str(prefix) + ' ' in line and not line.split()[1].startswith('Z')]
    if len(servers) != 1:
        raise ValueError('expected one live owned server')
    run('provider-hashes', [*docker, 'sha256sum', '/usr/bin/darlingserver',
        '/usr/libexec/darling/usr/lib/system/libxsim_kernel_base.dylib',
        str(overlay / 'usr/lib/system/libxsim_kernel_base.dylib')])
    run('original-libraries', [*docker, 'nsenter', '-t', servers[0], '-m', 'sha256sum',
        RUNTIME + '/usr/lib/system/libxpc.dylib', RUNTIME + '/usr/lib/system/libdispatch.dylib'])
    (output / 'runtime-pins.json').write_text(json.dumps(dict(dmg_sha256=DMG_SHA,
        snapshot_sha256=sha(snapshot) if snapshot else None, program_sha256=sha(program)), indent=2) + '\n')
    run('disk-floor', ['python3', ROOT / 'tools/disk_floor.py'])
    guest = '/Volumes/SystemRoot' + str(overlay)
    result = record(output, 'live', [*docker, 'env', 'DPREFIX=' + str(prefix),
        'timeout', '--kill-after=5', '240', 'darling', 'shell', 'env',
        *[n + '=' + guest for n in ['DYLD_ROOT_PATH', 'IPHONE_SIMULATOR_ROOT', 'SIMULATOR_ROOT']],
        '/Volumes/SystemRoot' + str(program)], 250)
    run('processes-after', [*docker, 'ps', '-eo', 'pid=,stat=,args='])
    result.check_returncode()
    parsed = parse(result.stdout.decode())
    (output / 'result.json').write_text(json.dumps(parsed, indent=2) + '\n')
    return parsed


def regressions(output, prefix, overlay):
    """Run the three frozen VM controls affected by named-map admission."""
    from tools.build_filesystem_identity import verify_snapshot
    baseline = CACHE / 'native-sandbox-provider-v54-accepted-r1'
    verify_snapshot(baseline)
    output.mkdir(parents=True, exist_ok=False)
    guest = '/Volumes/SystemRoot' + str(overlay)
    fresh_share = build(output / 'share-build', ROOT / 'native/memory_entry_share_probe.c')
    for name in ('memory_entry_share_probe_sim', 'memory_entry_concurrency_probe_sim', 'anonymous_vm_max_rw_probe_sim'):
        record(output, name + '-floor', ['python3', ROOT / 'tools/disk_floor.py']).check_returncode()
        record(output, name, ['docker', 'exec', '--user', 'root', 'xsim-native', 'env',
            'DPREFIX=' + str(prefix), 'timeout', '--kill-after=5', '180', 'darling', 'shell', 'env',
            *[n + '=' + guest for n in ['DYLD_ROOT_PATH', 'IPHONE_SIMULATOR_ROOT', 'SIMULATOR_ROOT']],
            '/Volumes/SystemRoot' + str(fresh_share if name=='memory_entry_share_probe_sim' else baseline / name)], 190).check_returncode()
    (output / 'pins.json').write_text(json.dumps(dict(baseline_snapshot_sha256=sha(baseline / 'snapshot.json'),
        dmg_sha256=DMG_SHA), indent=2) + '\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['build', 'measure', 'regressions'])
    p.add_argument('--output', required=True, type=Path)
    p.add_argument('--program', type=Path)
    p.add_argument('--prefix', type=Path, default=PREFIX)
    p.add_argument('--overlay', type=Path, default=OVERLAY)
    p.add_argument('--snapshot', type=Path)
    a = p.parse_args()
    if a.action == 'build': print(build(a.output.resolve()))
    elif a.action == 'regressions': regressions(a.output.resolve(), a.prefix, a.overlay)
    else: print(json.dumps(measure(a.output.resolve(), a.program.resolve(), a.prefix, a.overlay, a.snapshot), indent=2))
