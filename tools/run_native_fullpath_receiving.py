#!/usr/bin/env python3
"""Auxiliary receiving preflight; refuse unusable existing runtime exposure.

This phase deliberately performs no provider install or original launch. A failed
prerequisite closes receiving before the qualified capture transaction is needed.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATA = Path('/mnt/DATA/xsim-linux-cache')
TOPIC = 'native-fullpath-receiving-20261030-r28'
PROVIDER = DATA / 'native-fullpath-complete-comparison-20261030-r27/provider'
PIN = '764cbe7135508d92b0fd6eb54af0c0685d944724b77f68204e29dbcffb42e06d'
OWNER = 'xsim-native-aux'
PYTHON = str(DATA / 'python/cpython-3.12.13-linux-x86_64-gnu/bin/python3')
RUNTIME = DATA / 'host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
ACCEPTED = DATA / 'native-getattrlist-common-20261026-r1/revision-2'
HOST_PATHS = {'darlingserver': '/usr/bin/darlingserver', 'dyld': '/usr/libexec/darling/usr/lib/dyld',
              'mldr': '/usr/libexec/darling/usr/libexec/darling/mldr', 'host-launchd': '/usr/libexec/darling/sbin/launchd',
              **{n: '/usr/libexec/darling/usr/lib/system/' + n for n in
                 ('libsystem_kernel.dylib', 'libsystem_pthread.dylib', 'libsystem_platform.dylib', 'libxsim_kernel.dylib')}}


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def verify_provider(provider=PROVIDER, pin=PIN):
    if pin != PIN:
        raise ValueError('wrong receiving provider pin')
    from tools.build_getattrlist_resource_identifier import verify
    manifest = verify(Path(provider), pin)
    if len(manifest['files']) != 846:
        raise ValueError('complete 846-file provider required')
    return manifest



def choose_prefix(root=DATA):
    for suffix in ['', *('-'+str(n) for n in range(1,1000))]:
        p=Path(root)/('fp28p'+suffix)
        if not p.exists() and not p.is_symlink():
            return p
    raise ValueError('no unused owned fp28p prefix')

def entry(path):
    p = Path(path)
    s = p.lstat()
    result = dict(mode=s.st_mode, uid=s.st_uid, gid=s.st_gid, mtime_ns=s.st_mtime_ns,
                  inode=s.st_ino, device=s.st_dev)
    if p.is_symlink():
        result['link'] = os.readlink(p)
    elif p.is_file():
        result['sha256'] = sha(p)
    return result


def state():
    """Read accepted state independently of the candidate rollback manifest."""
    providers = {n: entry(p) for n, p in HOST_PATHS.items()}
    trees = {}
    for p in [DATA / 'gc2p', *(ACCEPTED / n for n in ('overlay', 'device', 'configuration'))]:
        trees[str(p)] = {str(q.relative_to(p)): entry(q) for q in [p, *sorted(p.rglob('*'))]}
    traced = []
    active = []
    for p in Path('/proc').iterdir():
        if not p.name.isdigit():
            continue
        try:
            status = (p / 'status').read_text()
            tracer = next(int(l.split()[1]) for l in status.splitlines() if l.startswith('TracerPid:'))
            comm = (p / 'comm').read_text().strip()
            if tracer:
                traced.append(dict(pid=int(p.name), tracer=tracer))
            if comm in ('darlingserver', 'mldr', 'gdb'):
                active.append(dict(pid=int(p.name), comm=comm))
        except FileNotFoundError:
            pass
    return dict(providers=providers, trees=trees, mounts=Path('/proc/self/mountinfo').read_text(), traced=traced, active=active)


def compatible(before, manifest):
    names = {'host-launchd': 'host-launchd'}
    differences = {n: dict(actual=v['sha256'], expected=manifest['files'][names.get(n, n)])
                   for n, v in before['providers'].items()
                   if n != 'libxsim_kernel.dylib' and v['sha256'] != manifest['files'][names.get(n, n)]}
    if differences:
        raise ValueError('unrelated installed provider differences: ' + json.dumps(differences, sort_keys=True))
    if before['active'] or before['traced']:
        raise ValueError('owner is not quiet/untraced')


def runtime_access(path=RUNTIME / 'usr/libexec/lsd'):
    try:
        with Path(path).open('rb') as f:
            f.read(1)
    except OSError as e:
        return dict(path=str(path), errno=e.errno, error=str(e), usable=False)
    return dict(path=str(path), errno=0, usable=True)



def decode_packed(data, capacity=1084):
    """Validate the measured request's returned attributes; type stays measured."""
    import struct
    if capacity!=1084 or len(data)!=capacity:
        raise ValueError('truncated or unexpected packed capacity')
    length,common,volume,directory,file,fork=struct.unpack_from('<6I',data)
    if not 40<=length<=capacity or length%4 or (common,volume,directory,file,fork)!=(0x88000008,0,0,0,0):
        raise ValueError('invalid packed length/returned mask')
    invalid,objtype,offset,size=struct.unpack_from('<IIiI',data,24)
    start=32+offset
    if invalid or start!=40 or size<2 or start+size>length:
        raise ValueError('invalid DEVID slot or fullpath reference')
    path=data[start:start+size]
    if path[-1:]!=b'\0' or b'\0' in path[:-1] or not path.startswith(b'/') or any(data[start+size:length]):
        raise ValueError('invalid fullpath NUL/padding')
    return dict(length=length,returned_attrs=common,devid_valid=False,invalid_slot=invalid,
                object_type=objtype,fullpath=path[:-1].decode('utf-8',errors='strict'))

def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + '\n')


def inner(out):
    out = Path(out)
    manifest = verify_provider()
    write(out / 'prefix-choice.json', dict(prefix=str(choose_prefix()),created=False,provider_pin=PIN))
    before = state()
    write(out / 'accepted-before.json', before)
    bundle = DATA / TOPIC / 'rollback-capture' / out.name
    bundle.mkdir(parents=True)
    for name, path in HOST_PATHS.items():
        shutil.copy2(path, bundle / name)
    write(bundle / 'accepted-metadata.json', before)
    try:
        compatible(before, manifest)
        access = runtime_access()
        write(out / 'runtime-access.json', access)
        if not access['usable']:
            raise RuntimeError('existing read-only runtime connection unusable: errno %s; new FUSE connection outside grant' % access['errno'])
        return 0
    finally:
        after = state()
        write(out / 'accepted-after.json', after)
        equal = before == after
        write(out / 'independent-restoration.json', dict(equal=equal, providers_written=False,
              original_launches=0, new_prefix_created=False, private_mounts_created=False,
              timestamp_limits='atime is not compared; ctime cannot be reversed; mtime is compared'))
        verify_provider()
        if not equal:
            raise RuntimeError('independent accepted-state comparison mismatch')


def command(out, name, argv, timeout=120):
    start = time.monotonic()
    result = subprocess.run(argv, capture_output=True, timeout=timeout)
    (out / (name + '.stdout')).write_bytes(result.stdout)
    (out / (name + '.stderr')).write_bytes(result.stderr)
    write(out / (name + '.json'), dict(command=argv, exit_code=result.returncode,
          elapsed_seconds=time.monotonic() - start, stdout_sha256=sha(out / (name + '.stdout')),
          stderr_sha256=sha(out / (name + '.stderr')), original_image_sha256=None, provider_snapshot_sha256=PIN))
    return result


def preflight(out, owner=OWNER):
    if owner != OWNER:
        raise ValueError('foreign owner refused')
    verify_provider()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    initial = command(out, 'initial-state', ['docker', 'inspect', '-f', '{{json .State}}', OWNER])
    if initial.returncode or json.loads(initial.stdout)['Running']:
        raise ValueError('owned container must initially be stopped')
    started = False
    try:
        r = command(out, 'container-start', ['docker', 'start', OWNER])
        if r.returncode:
            raise RuntimeError('container start failed')
        started = True
        return command(out, 'accepted-preflight', ['docker', 'exec', '--user', 'root', OWNER, PYTHON, '-B',
                        '/workspace/tools/run_native_fullpath_receiving.py', '--inner', '--output', str(out)], 800).returncode
    finally:
        if started:
            command(out, 'container-stop', ['docker', 'stop', OWNER])
        r = command(out, 'final-state', ['docker', 'inspect', '-f', '{{json .State}}', OWNER])
        if r.returncode or json.loads(r.stdout)['Running']:
            raise RuntimeError('owned container did not stop')
        verify_provider()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inner', action='store_true')
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--owner', default=OWNER)
    args = p.parse_args()
    if args.owner != OWNER:
        raise ValueError('foreign owner refused')
    return inner(args.output) if args.inner else preflight(args.output, args.owner)


if __name__ == '__main__':
    sys.exit(main())
