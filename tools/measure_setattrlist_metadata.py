"""Measure the frozen setattrlist metadata delta in the kernel owner's private prefix."""
import json
import os
import re
import time
from pathlib import Path

from tools.build_listxattr_path import CLIENT_SHA, sha
from tools.memory_entry_store_reply import build
from tools.observe_native_getcwd import record, DMG_SHA

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path('/mnt/DATA/xsim-linux-cache')
WORK = CACHE / 'kernel-setattrlist-einval-20261107-r1'
PREFIX = WORK / 'prefix'
OVERLAY = CACHE / 'ios26-access-extended-v88-overlay'
PROVIDER = WORK / 'provider-r2'
EVIDENCE = ROOT / '.cache/evidence/kernel-setattrlist-einval-20261107-r1'
DOCKER = ['docker', 'exec', '--user', 'root', 'xsim-native']
SOURCE = CACHE / 'bootstrap-lsd-listxattr-20261107-r1/prepared/device/data/var/db/lsd/com.apple.LaunchServices-20971544-v2.csstore'
CLIENT = '/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib'


def command(program):
    guest = '/Volumes/SystemRoot' + str(OVERLAY)
    return [*DOCKER, 'env', 'DPREFIX=' + str(PREFIX), 'timeout', '--kill-after=5', '100',
            'darling', 'shell', 'env', *[key + '=' + guest for key in
            ('DYLD_ROOT_PATH', 'IPHONE_SIMULATOR_ROOT', 'SIMULATOR_ROOT')],
            '/Volumes/SystemRoot' + str(program),
            '/Volumes/SystemRoot' + str(WORK / 'scratch/store')]


def verify_results(text, baseline):
    rows = re.findall(r'SET fdform=(\d+) mask=([0-9a-f]+) size=(\d+) options=1 rc=(-?\d+) errno=(\d+)', text)
    if len(rows) != 12 or 'UID 1000' not in text:
        raise ValueError('incomplete UID1000 measurement')
    masks = [0x200, 0x200, 0x1c38200, 0x38000, 0x20000, 1]
    errors = [22, 22, 22, 22, 0, 22] if baseline else [0, 22, 45, 45, 0, 22]
    for index, (fd, mask, size, result, error) in enumerate(rows):
        expected = errors[index // 2]
        if (int(fd), int(mask,16), int(result), int(error)) != (index % 2, masks[index // 2], -1 if expected else 0, expected):
            raise ValueError('unexpected setter result: ' + str(rows[index]))
    return dict(cases=len(rows), baseline=baseline, uid=1000)


def live_attempts(evidence):
    return [p for p in evidence.glob('*.json')
            if re.fullmatch(r'(attempt\d+-live|live[123])\.json', p.name)]


def main(attempt=1):
    live_receipts = live_attempts(EVIDENCE)
    if len(live_receipts) >= 3:
        raise ValueError('only three actual launches allowed (setup failures excluded)')
    def run(name, cmd, timeout=180):
        result = record(EVIDENCE, f'attempt{attempt}-' + name, cmd, timeout)
        result.check_returncode()
        return result
    if (EVIDENCE / f'attempt{attempt}-live.json').exists() or (attempt == 1 and (EVIDENCE / 'live1.json').exists()):
        raise RuntimeError('measurement already exists; preserve the attempt')
    census = run('install-census', [*DOCKER, 'ps', '-eo', 'pid=,stat=,args='])
    if any('darlingserver ' in line and not line.split()[1].startswith('Z')
           for line in census.stdout.decode().splitlines()):
        raise RuntimeError('refuse to replace client while an owner server is live')
    installed = run('install-client-pin', [*DOCKER, 'sha256sum', CLIENT])
    if installed.stdout.decode().split()[0] != CLIENT_SHA:
        raise RuntimeError('installed client differs from accepted input')
    program = WORK / 'probe-build-r2/memory_entry_store_reply_probe_sim'
    if not program.exists():
        program = build(WORK / 'probe-build-r2', ROOT / 'tools/setattrlist_metadata_probe.c')
    scratch = WORK / 'scratch'
    scratch.mkdir(exist_ok=True)
    scratch.chmod(0o777)
    source = SOURCE
    run('copy-store', [*DOCKER, 'cp', '--reflink=auto', str(source), str(scratch / 'store')])
    run('own-scratch', [*DOCKER, 'chown', '1000:1000', str(scratch / 'store')])
    run('scratch-mode', [*DOCKER, 'chmod', '600', str(scratch / 'store')])
    run('scratch-pins', [*DOCKER, 'sha256sum', str(source), str(scratch / 'store')])
    if not PREFIX.exists():
        run('clone-owned-prefix', [*DOCKER, 'cp', '-a', '--reflink=auto', str(CACHE / 'nps89p'), str(PREFIX)])
    # No live server was admitted by the census above. Keep stopped endpoint
    # files as evidence, then let Darling make a fresh namespace for this prefix.
    for name in ('.init.pid', '.darlingserver.sock'):
        if (PREFIX / name).exists():
            run('archive-' + name.lstrip('.'), [*DOCKER, 'mv', str(PREFIX / name),
                str(WORK / f'attempt{attempt}-{name.lstrip(".")}')])
    # The default owner's FUSE connection denies root. Stack a private,
    # read-only connection which both root and the UID-1000 probe can traverse.
    mount = WORK / 'runtime'
    mount.mkdir(exist_ok=True)
    existing = record(EVIDENCE, f'attempt{attempt}-existing-source-mount',
                      [*DOCKER, 'findmnt', '-rn', '-M', str(mount), '-o', 'OPTIONS'])
    if existing.returncode:
        run('runtime-mount', ['docker', 'exec', '-d', '--user', 'root', 'xsim-native',
            str(CACHE / 'apfs-fuse/build/apfs-fuse'), '-o', 'ro,allow_other', '/runtime-image.dmg', str(mount)])
    for _ in range(100):
        mounted = record(EVIDENCE, f'attempt{attempt}-mount-check-{_}', [*DOCKER, 'findmnt', '-rn', '-T', str(mount), '-o', 'OPTIONS'])
        if 'allow_other' in mounted.stdout.decode():
            break
        time.sleep(.1)
    else:
        raise RuntimeError('private read-only runtime mount not ready')
    old_mount = record(EVIDENCE, f'attempt{attempt}-old-runtime-mount',
                       [*DOCKER, 'findmnt', '-rn', '-M', '/ios-mount'])
    if old_mount.returncode == 0:
        run('expose-private-runtime', [*DOCKER, 'umount', '/ios-mount'])
    run('bind-private-runtime', [*DOCKER, 'mount', '--bind', str(mount), '/ios-mount'])
    # This is a stopped clone; Darling replaces its stale runtime endpoints.
    run('install-client', [*DOCKER, 'install', '-m', '755', str(PROVIDER / 'libsystem_kernel.dylib'), CLIENT])
    try:
        run('live-provider-pins', [*DOCKER, 'sha256sum', CLIENT, '/usr/bin/darlingserver'])
        (EVIDENCE / f'attempt{attempt}-live-pins.json').write_text(json.dumps(dict(
            dmg_sha256=DMG_SHA, provider_snapshot_sha256=sha(PROVIDER / 'snapshot.json'),
            probe_sha256=sha(program), source_sha256=sha(ROOT / 'tools/setattrlist_metadata_probe.c'),
            prefix=str(PREFIX), container='xsim-native'), indent=2) + '\n')
        run('runtime-image-pins', [*DOCKER, 'sha256sum',
            '/ios-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/usr/lib/libSystem.B.dylib',
            '/ios-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/usr/lib/dyld_sim'])
        run('disk-floor-live', ['python3', 'tools/disk_floor.py'])
        result = run('live', command(program), 115)
        text = result.stdout.decode()
        result = verify_results(text, sha(PROVIDER / 'snapshot.json') == 'b02c362104f37ebfb64bec9590ab3e80f95f8dbcf4386c6a7728679ce29e5a2c')
        (EVIDENCE / f'attempt{attempt}-results.json').write_text(json.dumps(result, indent=2) + '\n')

    finally:
        run('disk-floor-shutdown', ['python3', 'tools/disk_floor.py'])
        stopped = record(EVIDENCE, f'attempt{attempt}-stop-private-prefix', [*DOCKER, 'env', 'DPREFIX=' + str(PREFIX),
                         'timeout', '--kill-after=5', '40', 'darling', 'shutdown'], 50)
        census = run('restore-census', [*DOCKER, 'ps', '-eo', 'pid=,stat=,args='])
        if any('darlingserver ' + str(PREFIX) + ' ' in line and not line.split()[1].startswith('Z')
               for line in census.stdout.decode().splitlines()):
            raise RuntimeError('private server still live; preserve installed client')
        run('restore-client', [*DOCKER, 'install', '-m', '755',
            str(CACHE / 'bootstrap-lsd-store-ownership-20261106-r1-copy2/prepared/provider/libsystem_kernel.dylib'), CLIENT])
        run('restored-client-pin', [*DOCKER, 'sha256sum', CLIENT])
        run('unmount-private-runtime', [*DOCKER, 'umount', '/ios-mount'])
        run('unmount-private-source', [*DOCKER, 'umount', str(mount)])
        stopped.check_returncode()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--attempt', type=int, default=1)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    if args.baseline:
        PROVIDER = CACHE / 'kernel-listxattr-path-20261107-r1/provider'
        PREFIX = CACHE / 'kernel-listxattr-path-20261107-r1/prefix'
    main(args.attempt)
