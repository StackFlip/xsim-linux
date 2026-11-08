"""Rebuild only spawn_ports.o on bootstrap's pinned receiving composition."""
import json
from pathlib import Path
import shutil
from tools.build_filesystem_identity import sha, verify_snapshot
from tools.observe_native_getcwd import record
from tools.patch_darling_kernel import set_platform
from xsim.macho import MachO

ROOT = Path(__file__).resolve().parents[1]
DATA = Path('/mnt/DATA/xsim-linux-cache')
BASE = DATA / 'kernel-setattrlist-einval-20261107-r1/provider-r2'
OBJECTS = DATA / 'native-sandbox-posix-shm-v89/snapshot/adapter-build'
OUT = DATA / 'kernel-systemstatusd-spawn45-20261108-r3-final'


def without_uuid(path):
    data = bytearray(path.read_bytes())
    for cmd, offset, size in MachO(data).commands:
        if cmd == 0x1b:
            data[offset + 8:offset + size] = bytes(size - 8)
    return data


def main():
    global BASE, OBJECTS, OUT
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--role2", action="store_true")
    parser.add_argument("--display", action="store_true", help="Use the pinned display lineage (requires --role2)")
    args = parser.parse_args()
    if args.display and not args.role2:
        parser.error('--display requires --role2')
    if args.role2:
        BASE = DATA / "kernel-systemstatusd-spawn45-20261108-r3-final/provider"
        OBJECTS = BASE.parent / "build"
        OUT = DATA / "kernel-systemstatusd-role2-20261108-r1"
    if args.display:
        BASE = DATA / 'kernel-installd-csidentity-20261107-r1/provider'
        OBJECTS = DATA / 'native-sandbox-posix-shm-v89/snapshot/adapter-build'
        OUT = DATA / 'kernel-display-role2-provider-20261108-r1'
    pin = sha(BASE / 'snapshot.json')
    expected_pin = ('021686911b0cf3639445429b39055bf27cddb5f794b45a63b708b9cf2ee23c1c' if args.display else
                    '1ecc5f772b6440f7b17a4d92cf81c96aeabc83036209a2a84e8886a3be98708d' if args.role2 else
                    '06ff37a1dff125379fa33da18b07186e30cf089c9f58cd48f53badaed90f5357')
    if pin != expected_pin:
        raise ValueError('bootstrap composition changed')
    verify_snapshot(BASE)
    OUT.mkdir(exist_ok=False)
    work = OUT / 'build'
    shutil.copytree(OBJECTS, work)
    for p in [work, *work.rglob('*')]:
        p.chmod(0o755 if p.is_dir() else 0o644)
    expected = {str(p.relative_to(work)): sha(p) for p in work.rglob('*.o')}
    previous = json.loads((work / 'adapter-build.json').read_text())
    old = str(Path(previous['command'][previous['command'].index('-o') + 1]).parent)
    command = [x.replace(old, str(work)) for x in previous['command']]
    def link(label):
        record(work, label + '-link', command).check_returncode()
        record(work, label + '-id', ['llvm-install-name-tool-19', '-id',
            '/usr/lib/system/libxsim_kernel_base.dylib', work / 'linked.dylib']).check_returncode()
    link('baseline-r3')
    if without_uuid(work / 'linked.dylib') != without_uuid(BASE / 'libxsim_kernel_base.dylib'):
        raise ValueError('baseline differs beyond UUID')
    shutil.copyfile(ROOT / 'native/spawn_ports.c', work / 'source/spawn_ports.c')
    for name in ('spawn_ports.h', 'spawnattr.h', 'watchports.h'):
        if args.display and (ROOT / 'native' / name).read_bytes() != (work / 'source' / name).read_bytes():
            raise ValueError('display header changed: ' + name)
        shutil.copyfile(ROOT / 'native' / name, work / 'source' / name)
    record(work, 'spawn-compile', ['clang-19', '--target=x86_64-apple-macos11.0',
        '-std=c11', '-O2', '-ffreestanding', '-fPIC', '-Wall', '-Wextra', '-Werror',
        '-fno-stack-protector', '-DXSIM_WATCHPORTS_ENABLED', '-c',
        work / 'source/spawn_ports.c', '-o', work / 'objects/spawn_ports.o']).check_returncode()
    link('candidate-r3')
    changed = [name for name, digest in expected.items() if sha(work / name) != digest]
    if changed != ['objects/spawn_ports.o']:
        raise ValueError(changed)
    provider = OUT / 'provider'
    shutil.copytree(BASE, provider)
    for p in [provider, *provider.rglob('*')]:
        p.chmod(0o755 if p.is_dir() else 0o644)
    shutil.copyfile(work / 'linked.dylib', provider / 'libxsim_kernel_base.dylib')
    shutil.copyfile(work / 'linked.dylib', provider / 'libxsim_kernel_base_sim.dylib')
    set_platform(provider / 'libxsim_kernel_base_sim.dylib', 7)
    unchanged_payloads = {name: sha(provider / name) for name in verify_snapshot(BASE)['files']
                          if name not in ('libxsim_kernel_base.dylib', 'libxsim_kernel_base_sim.dylib')}
    if any(digest != sha(BASE / name) for name, digest in unchanged_payloads.items()):
        raise ValueError('unrelated payload changed')
    receipt = dict(base_path=str(BASE), base_sha256=pin, changed_objects=changed,
        baseline_equal_except_uuid=True, unchanged_objects={n:h for n,h in expected.items() if n not in changed},
        changed_roles=['libxsim_kernel_base.dylib', 'libxsim_kernel_base_sim.dylib'],
        source_sha256=sha(ROOT / 'native/spawn_ports.c'),
        unchanged_payloads_before_metadata=unchanged_payloads,
        attribution='Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>')
    handoff = json.loads((provider / 'handoff.json').read_text())
    handoff.update(kind='Watched App Darwin UI role 2',
        attribution=receipt['attribution'], source=str(BASE), predecessor_snapshot_sha256=pin,
        changed_roles=receipt['changed_roles'], qualified_for_receiving=False,
        limits=['Component probes only; original systemstatusd execution and check-in remain unmeasured.'])
    handoff['provider_sha256'] = {name:sha(provider/name) for name in
        handoff['host_install_mapping'].keys() | handoff['overlay_install_mapping'].keys()}
    (provider / 'handoff.json').write_text(json.dumps(handoff, indent=2)+'\n')
    (provider / 'app-watch-provenance.json').write_text(json.dumps(receipt, indent=2)+'\n')
    manifest = dict(kind='Watched App Darwin UI role 2',
        source_snapshot_sha256=pin, runtime_apple_files_modified=False,
        files={str(p.relative_to(provider)):sha(p) for p in sorted(provider.rglob('*'))
               if p.is_file() and p.name != 'snapshot.json'})
    (provider / 'snapshot.json').write_text(json.dumps(manifest, indent=2)+'\n')
    for p in [*provider.rglob('*'), provider]:
        p.chmod(0o555 if p.is_dir() else 0o444)
    verify_snapshot(provider)
    print(json.dumps(dict(path=str(provider), sha256=sha(provider / 'snapshot.json'))))


if __name__ == '__main__':
    main()
