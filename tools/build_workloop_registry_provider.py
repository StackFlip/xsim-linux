"""Rebuild only workloop.o on display's pinned receiving composition."""
import json
from pathlib import Path
import shutil
from tools.build_filesystem_identity import sha, verify_snapshot
from tools.observe_native_getcwd import record
from tools.patch_darling_kernel import set_platform
from xsim.macho import MachO

ROOT = Path(__file__).resolve().parents[1]
DATA = Path('/mnt/DATA/xsim-linux-cache')
BASE = DATA / 'kernel-display-role2-provider-20261108-r1/provider'
OBJECTS = BASE.parent / 'build'
OUT = DATA / 'kernel-workloop-registry-20261108-r1'


def without_uuid(path):
    data = bytearray(path.read_bytes())
    for cmd, offset, size in MachO(data).commands:
        if cmd == 0x1b:
            data[offset + 8:offset + size] = bytes(size - 8)
    return data


def main():
    pin = sha(BASE / 'snapshot.json')
    if pin != 'd6144f0a40f402c7478e299e758290110501ec943487d4a67a1d336a9c755177':
        raise ValueError('display lineage changed')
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
    for name in ('workloop.c', 'local_mutex.h'):
        shutil.copyfile(ROOT / 'native' / name, work / 'source' / name)
    record(work, 'workloop-compile', ['clang-19', '--target=x86_64-apple-macos11.0',
        '-std=c11', '-O2', '-ffreestanding', '-fPIC', '-Wall', '-Wextra', '-Werror',
        '-fno-stack-protector', '-DXSIM_SYNC_IPC_VALIDATION', '-DXSIM_SYNC_IPC_BACKEND', '-c',
        work / 'source/workloop.c', '-o', work / 'objects/workloop.o']).check_returncode()
    link('candidate-r3')
    changed = [name for name, digest in expected.items() if sha(work / name) != digest]
    if changed != ['objects/workloop.o']:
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
        source_sha256=sha(ROOT / 'native/workloop.c'),
        unchanged_payloads_before_metadata=unchanged_payloads,
        attribution='Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>')
    handoff = json.loads((provider / 'handoff.json').read_text())
    handoff.update(kind='Dynamic named-workloop registry',
        attribution=receipt['attribution'], source=str(BASE), predecessor_snapshot_sha256=pin,
        changed_roles=receipt['changed_roles'], qualified_for_receiving=False,
        limits=['Component probes only; original SpringBoard behavior remains unmeasured.'])
    handoff['provider_sha256'] = {name:sha(provider/name) for name in
        handoff['host_install_mapping'].keys() | handoff['overlay_install_mapping'].keys()}
    (provider / 'handoff.json').write_text(json.dumps(handoff, indent=2)+'\n')
    (provider / 'workloop-registry-provenance.json').write_text(json.dumps(receipt, indent=2)+'\n')
    manifest = dict(kind='Dynamic named-workloop registry',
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
