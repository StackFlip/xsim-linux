"""Append the measured CSStore COPY backend to sealed v84. Never installs."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
from tools import prepare_native_server as engine
from tools.build_filesystem_identity import sha, verify_snapshot, historical
from tools.build_startup_binding_v57 import hashes
from tools.patch_darling_kernel import set_platform
from tools.observe_native_getcwd import record
from xsim.macho import MachO

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path('/mnt/DATA/xsim-linux-cache')
BASE = CACHE / 'native-sandbox-file-read-v84/snapshot-r2'
PIN = '1c4859bba3ae1e97c1cc732b5d490380258a6f2d8ae006a6745cc7e06b20e734'
PAIRED = CACHE / 'native-stat-family-device-v1/snapshot'
OBJECTS = CACHE / 'kernel-mixed-fullpath-repair-20261030-r54/snapshot/received-handoff/provider/build'
PATCH = ROOT / 'native/patches/darlingserver-memory-entry-copy-v85.patch'


def prepare(output):
    if not output.resolve().is_relative_to(CACHE) or output.exists():
        raise ValueError('fresh DATA build path required')
    if sha(BASE / 'snapshot.json') != PIN: raise ValueError('v84 pin changed')
    verify_snapshot(BASE)
    output.mkdir(parents=True)
    with tarfile.open(BASE / 'server-source.tar.gz') as archive:
        for member in archive:
            if member.name.startswith('/') or '..' in Path(member.name).parts:
                raise ValueError('unsafe archive path')
        archive.extractall(output, filter='fully_trusted')
    source, wrapper = output / 'source', output / 'wrapper'
    record(output, 'apply', ['patch', '--batch', '--fuzz=0', '--no-backup-if-mismatch',
        '-p1', '-d', source / 'darlingserver', '-i', PATCH]).check_returncode()
    shutil.copyfile(ROOT / 'native/darlingserver/named-copy.h', source / 'darlingserver/duct-tape/src/named-copy.h')
    manifest = json.loads((BASE / 'build-provenance.json').read_text())
    manifest['patches_sha256'][PATCH.name] = sha(PATCH)
    manifest.update(memory_entry_copy_v85_base_sha256=PIN,
        named_copy_header_sha256=sha(ROOT / 'native/darlingserver/named-copy.h'))
    return source, wrapper, manifest


def server(output):
    source, wrapper, manifest = prepare(output)
    engine.ROOT = wrapper
    result = engine.build(source, output / 'build', 'xsim-native-builder:24.04', 6,
        manifest, startup_loader_sha256='c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',
        main_verdict_header=True)
    if hashes(output / 'build') != hashes(Path(manifest['binary']).parents[1]):
        raise ValueError('numbered RPC table changed')
    (output / 'protocol-equality.json').write_text(json.dumps(hashes(output / 'build'), indent=2) + '\n')
    return result


def adapters(output):
    """Re-link only anonymous_vm.o in the sealed base adapter, proving baseline."""
    output.mkdir(parents=True, exist_ok=False)
    prior = json.loads((OBJECTS / 'adapter-build.json').read_text())
    objects = output / 'objects'
    shutil.copytree(OBJECTS / 'objects', objects)
    for path in [objects, *objects.rglob('*')]:
        if path.is_dir(): path.chmod(0o755)
    for name, digest in prior['object_sha256'].items():
        # The sealed receipt records paths relative to the original build.
        path = objects / name.removeprefix('objects/')
        if not path.exists(): path = objects / Path(name).name
        if sha(path) != digest: raise ValueError('object differs: ' + name)
    sysroot = ROOT / '.cache/darling-root/usr/libexec/darling'
    image = MachO((sysroot / 'usr/lib/system/libsystem_kernel.dylib').read_bytes())
    delta = image.symbols['__kernelrpc_mach_vm_deallocate'] - image.symbols['___linux_syscall']
    command = ['ld64.lld', '-dylib', '-arch', 'x86_64', '-platform_version', 'macos', '11.0', '11.0',
        '-syslibroot', str(sysroot), '-L' + str(sysroot / 'usr/lib/system'), '-L' + str(sysroot / 'usr/lib'),
        '-lsystem_kernel', '-ldyld', '-lsystem_c', '-lsystem_malloc', '-lsystem_pthread', '-lsystem_platform',
        '-current_version', '1.0', '-compatibility_version', '1.0',
        '-install_name', '/usr/lib/system/libxsim_kernel.dylib', '-o', str(output / 'linked.dylib')]
    command += [str(objects / p.split('/objects/', 1)[1]) for p in prior['command'] if '/objects/' in p and p.endswith('.o')]
    def link(label):
        record(output, label + '-link', command).check_returncode()
        record(output, label + '-id', ['llvm-install-name-tool-19', '-id',
            '/usr/lib/system/libxsim_kernel_base.dylib', output / 'linked.dylib']).check_returncode()
    link('baseline')
    def without_uuid(path):
        data = bytearray(path.read_bytes())
        for cmd, offset, size in MachO(data).commands:
            if cmd == 0x1b: data[offset + 8:offset + size] = bytes(size - 8)
        return data
    if without_uuid(output / 'linked.dylib') != without_uuid(PAIRED / 'libxsim_kernel_base.dylib'):
        raise ValueError('base adapter recipe differs beyond its link UUID')
    shutil.copyfile(output / 'linked.dylib', output / 'baseline.dylib')
    sources = output / 'source'; sources.mkdir()
    for header in (ROOT / 'native').glob('*.h'): shutil.copyfile(header, sources / header.name)
    source = sources / 'anonymous_vm.c'
    source.write_bytes(historical(ROOT / 'native/anonymous_vm.c',
        '1908bb135f1c1d678d73b1410445138ce281009b361097818b69a8955eac0fcc'))
    compile_command = ['clang-19', '--target=x86_64-apple-macos11.0', '-std=c11', '-O2', '-ffreestanding',
        '-fPIC', '-Wall', '-Wextra', '-Werror', '-fno-stack-protector', '-mstackrealign',
        '-DXSIM_VM_DEALLOCATE_MIG_DELTA=' + str(delta) + 'LL', '-DXSIM_SANDBOX_BACKEND',
        '-c', source, '-o', objects / 'anonymous_vm.o']
    (objects / 'anonymous_vm.o').chmod(0o644)
    record(output, 'baseline-compile', compile_command).check_returncode()
    if sha(objects / 'anonymous_vm.o') != prior['object_sha256']['anonymous_vm.o']:
        raise ValueError('anonymous VM baseline object does not reproduce')
    shutil.copyfile(ROOT / 'native/anonymous_vm.c', source)
    record(output, 'compile', compile_command).check_returncode()
    link('candidate')
    shutil.copyfile(output / 'linked.dylib', output / 'libxsim_kernel_base.dylib')
    shutil.copyfile(output / 'linked.dylib', output / 'libxsim_kernel_base_sim.dylib')
    set_platform(output / 'libxsim_kernel_base_sim.dylib', 7)
    (output / 'adapter-build.json').write_text(json.dumps(dict(base_receipt_sha256=sha(OBJECTS / 'adapter-build.json'),
        baseline_sha256=sha(output / 'baseline.dylib'), baseline_equal_except_link_uuid=True,
        source_sha256=sha(ROOT / 'native/anonymous_vm.c'),
        command=command, changed_objects=['anonymous_vm.o']), indent=2) + '\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['server', 'adapters']); p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    if a.action == 'server': print(json.dumps(server(a.output.resolve())))
    else: adapters(a.output.resolve())
