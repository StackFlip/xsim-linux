"""Build/freeze the combined remap, timer, continuation and worker-capacity candidate; no containers, installation or Apple execution."""
import json
import os
from pathlib import Path
import shlex
import shutil
import struct
import subprocess
import sys
import tarfile

from tools.build_filesystem_identity import sha, verify_snapshot
from tools.observe_native_getcwd import record
from tools.patch_darling_kernel import set_platform, uleb
from xsim.macho import MachO

ROOT = Path(__file__).resolve().parents[1]
DATA = Path('/mnt/DATA/xsim-linux-cache')
BASE = DATA / 'kernel-sigterm-dirty-control-20261110-r1'
PARENT = BASE / 'provider'
PIN = 'eca095f4f03f6c865f031eab0e18e7d973da0abda80031b06769a353d83a9a87'
OUT = DATA / 'kernel-combined-20261110-r2'
EVIDENCE = ROOT / '.cache/evidence/kernel-combined-20261110-r2'
LIBRARY = '/usr/lib/system/libxsim_remap.dylib'
TIMER_PATCH = 'native/patches/darlingserver-timer-rearm.patch'
TIMER_FILES = ('duct-tape/src/timer.c', 'duct-tape/xnu/osfmk/kern/timer_call.c',
               'duct-tape/xnu/osfmk/kern/timer_queue.h', 'src/server.cpp')
PENDING_PATCH = 'native/patches/darlingserver-pending-continuation.patch'
BACKLOG_PATCH = 'native/patches/darlingserver-kernel-async-backlog.patch'
PATCHED_FILES = (*TIMER_FILES, 'src/thread.cpp', 'duct-tape/src/memory.c',
                 'duct-tape/include/darlingserver/duct-tape/hooks.h')
INPUTS = [PENDING_PATCH, BACKLOG_PATCH,
          'tests/test_pending_continuation.py', 'tests/fixtures/pending_continuation_host.cpp',
          'tests/test_kernel_async_timer.py', 'tests/fixtures/kernel_async_timer_host.cpp',
          'native/patches/darlingserver-remap-fixed-overwrite.patch', TIMER_PATCH,
          'tests/test_timer_rearm.py', 'tests/fixtures/timer_rearm_host.cpp',
          'native/vm_remap.h', 'native/remap_mmap.h', 'native/remap_mmap.c',
          'native/remap_linux.hpp', 'tools/build_vm_remap.py',
          'tests/test_vm_remap.py', 'tests/vm_remap_fixture.c']


def dylib_commands(image, kinds):
    for kind, offset, size in image.commands:
        if kind in kinds:
            start = struct.unpack_from('<I', image.data, offset + 8)[0]
            yield image.data[offset + start:offset + size].split(b'\0', 1)[0].decode()


def validate_simulator_dependencies(provider, handoff):
    """Check our dependency closure in dyld_sim's overlay namespace.

    dyld_sim accepts three ordinary host support libraries, but their new
    dependencies still need simulator images. Host installation alone is not
    sufficient. Apple/runtime dependencies are outside this provider check.
    See dyld-1378 UnsafeHeader.cpp:2222-2245 and DyldProcessConfig.cpp:2424-2447.
    """
    host_support = {f'/usr/lib/system/libsystem_{name}.dylib'
                    for name in ('kernel', 'platform', 'pthread')}
    overlay = {'/' + path: name for name, path in handoff['overlay_install_mapping'].items()}
    host = {path.removeprefix('/usr/libexec/darling'): name
            for name, path in handoff['host_install_mapping'].items()}
    owned = set()
    for path in provider.glob('*.dylib'):
        owned.update(dylib_commands(MachO.open(path), {0xd}))
    pending = list(overlay.values()) + [host[path] for path in sorted(host_support) if path in host]
    seen, edges = set(), []
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        if not (provider / name).is_file():
            raise ValueError('missing simulator provider payload: ' + name)
        image = MachO.open(provider / name)
        if name in overlay.values():
            platforms = [struct.unpack_from('<I', image.data, offset + 8)[0]
                         for kind, offset, _ in image.commands if kind == 0x32]
            if platforms != [7]:
                raise ValueError('wrong simulator platform for ' + name)
        for dependency in dylib_commands(image, {0xc, 0x80000018, 0x8000001f, 0x80000023}):
            if dependency in host_support:
                target = host.get(dependency)
            elif dependency in owned or dependency.startswith('/usr/lib/system/libxsim_'):
                target = overlay.get(dependency)
                if target is None:
                    raise ValueError('missing simulator overlay dependency: ' + dependency)
            else:
                continue
            if target is None:
                raise ValueError('missing host support dependency: ' + dependency)
            edges.append(dict(source=name, dependency=dependency, payload=target))
            pending.append(target)
    return sorted(edges, key=lambda edge: (edge['source'], edge['dependency']))


def run(label, command, cwd=None, timeout=180):
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    original = label
    number = 1
    while (EVIDENCE / (label + '.json')).exists():
        number += 1
        label = original + '-' + str(number)
    previous = Path.cwd()
    try:
        if cwd:
            os.chdir(cwd)
        result = record(EVIDENCE, label, command, timeout=timeout)
    finally:
        os.chdir(previous)
    result.check_returncode()
    return result


def bind_client(original, destination):
    """Replace only the checked S2C mmap call, using a normal dyld pointer binding."""
    image = MachO.open(original)
    data = bytearray(image.data)
    end_header = 32 + image.command_size
    name = LIBRARY.encode()
    size = (24 + len(name) + 1 + 7) // 8 * 8
    first = min(struct.unpack_from('<I', data, o + 120)[0] for k, o, n in image.commands
                if k == 0x19 and n >= 152 and struct.unpack_from('<I', data, o + 64)[0])
    if end_header + size > first or any(data[end_header:end_header + size]):
        raise ValueError('no load command padding')
    data[end_header:end_header + size] = (struct.pack('<6I', 0xc, size, 24, 0, 0x10000, 0x10000) + name + b'\0').ljust(size, b'\0')
    struct.pack_into('<II', data, 16, image.command_count + 1, image.command_size + size)
    ordinal = 1 + sum(k in (0xc, 0x80000018, 0x8000001f, 0x80000023) for k, _, _ in image.commands)
    segment = next(s for s in image.segments if s.name == '__XSIM_KERN')
    section = next(o for k, o, _ in image.commands if k == 0x19 and data[o+8:o+24].rstrip(b'\0') == b'__XSIM_KERN') + 72
    slot = (struct.unpack_from('<Q', data, section + 40)[0] + 7) // 8 * 8
    if slot + 8 > segment.file_size or any(data[segment.file_offset + slot:segment.file_offset + slot + 8]):
        raise ValueError('no unused binding slot')
    struct.pack_into('<Q', data, section + 40, slot + 8)
    site = image.symbols['_dserver_rpc_hooks_receive_message'] + 0x244
    offset = image.file_offset(site)
    if data[offset:offset + 12] != bytes.fromhex('c7042409000000e85234feff'):
        raise ValueError('S2C mmap call changed')
    data[offset:offset + 12] = b'\xff\x15' + struct.pack('<i', segment.address + slot - site - 6) + b'\x90' * 6
    di = next(o for k, o, _ in image.commands if k == 0x80000022)
    bind_offset, bind_size = struct.unpack_from('<II', data, di + 16)
    binds = bytes(data[bind_offset:bind_offset + bind_size]).rstrip(b'\0')
    index = image.segments.index(segment)
    if not binds or binds[-1] != 0x90 or ordinal > 15 or index > 15:
        raise ValueError('unsupported binding layout')
    binds += bytes([0x10 | ordinal, 0x40]) + b'_xsim_s2c_remap_mmap\0\x51\x60\0'
    binds += bytes([0x70 | index]) + uleb(slot) + b'\x90\0'
    binds = binds.ljust((len(binds) + 7) // 8 * 8, b'\0')
    end = bind_offset + bind_size
    growth = len(binds) - bind_size
    data[bind_offset:end] = binds
    fields = {2: (8,16), 0xb: (32,40,48,56,64,72), 0x80000022: (8,16,24,32,40),
              0x1d: (8,), 0x1e: (8,), 0x26: (8,), 0x29: (8,), 0x2b: (8,),
              0x2e: (8,), 0x80000033: (8,), 0x80000034: (8,)}
    for kind, command, _ in image.commands:
        for field in fields.get(kind, ()):
            value = struct.unpack_from('<I', data, command + field)[0]
            if value >= end:
                struct.pack_into('<I', data, command + field, value + growth)
    struct.pack_into('<I', data, di + 20, len(binds))
    link = next(s for s in image.segments if s.name == '__LINKEDIT')
    lc = next(o for k, o, _ in image.commands if k == 0x19 and data[o+8:o+24].rstrip(b'\0') == b'__LINKEDIT')
    length = len(data) - link.file_offset
    struct.pack_into('<Q', data, lc + 48, length)
    struct.pack_into('<Q', data, lc + 32, (length + 4095) // 4096 * 4096)
    if MachO(bytes(data)).symbols != image.symbols:
        raise ValueError('symbols changed')
    for i in range(first, bind_offset):
        if data[i] != image.data[i] and not offset <= i < offset + 12:
            raise ValueError('unrelated code/data changed')
    destination.write_bytes(data)
    return dict(call_site=site, binding_slot=segment.address + slot,
                changed_code_bytes=12, unchanged_other_code=True)


def patch_source(source, *, verify=False):
    """Apply or verify all four fixes; the timer patch is rooted one level higher."""
    for label, directory, patch in (
        ('remap', source, 'native/patches/darlingserver-remap-fixed-overwrite.patch'),
        ('timer', source.parent, TIMER_PATCH),
        ('pending-continuation', source, PENDING_PATCH),
        ('kernel-async-backlog', source, BACKLOG_PATCH),
    ):
        flags = ['--dry-run', '--reverse'] if verify else []
        run(label + ('-patch-check' if verify else '-patch'),
            ['patch', *flags, '--batch', '--fuzz=0', '-p1', '-d', str(directory),
             '-i', str(ROOT / patch)])


def build():
    parent = verify_snapshot(PARENT)
    if sha(PARENT / 'snapshot.json') != PIN:
        raise ValueError('parent changed')
    OUT.mkdir(exist_ok=True)
    # Verify the mutable prepared source against the frozen source archive.
    with tarfile.open(PARENT / 'shutdown-server-source.tar.gz') as archive:
        for member in archive.getmembers():
            if member.isfile():
                actual = BASE / member.name
                import hashlib
                if sha(actual) != hashlib.file_digest(archive.extractfile(member), 'sha256').hexdigest():
                    raise ValueError('parent prepared source differs: ' + member.name)
    commands = run('baseline-commands', ['ninja', '-C', str(BASE / 'build'), '-t', 'commands', 'server/darlingserver']).stdout.decode().splitlines()
    link = shlex.split(commands[-1])[2:-2]
    link[link.index('-o') + 1] = str(OUT / 'server-baseline')
    run('baseline-link', link, cwd=BASE / 'build')
    if sha(OUT / 'server-baseline') != parent['files']['darlingserver']:
        raise ValueError('baseline server mismatch')
    source = OUT / 'source/darlingserver'
    if not source.exists():
        shutil.copytree(BASE / 'source', OUT / 'source', symlinks=True)
        shutil.copytree(BASE / 'wrapper', OUT / 'wrapper', symlinks=True)
        patch_source(source)
    patch_source(source, verify=True)
    for name in ('vm_remap.h', 'remap_linux.hpp'):
        shutil.copyfile(ROOT / 'native' / name, OUT / 'wrapper/native' / name)
    host = DATA / 'kernel-springboard-csidentity-20261109-r1/host-tools'
    os.environ['PATH'] = str(host / 'usr/bin') + os.pathsep + os.environ['PATH']
    os.environ['BISON_PKGDATADIR'] = str(host / 'usr/share/bison')
    run('configure', ['cmake', '-S', str(OUT / 'wrapper/native/darlingserver'), '-B', str(OUT / 'build'), '-G', 'Ninja',
        '-DCMAKE_BUILD_TYPE=Debug', '-DCMAKE_C_COMPILER=clang-18', '-DCMAKE_CXX_COMPILER=clang++-18',
        '-DDARLING_SERVER_SOURCE=' + str(source), '-DBOOTSTRAP_CMDS_SOURCE=' + str(OUT / 'source/bootstrap_cmds'),
        '-DDARLING_SUPPORT_SOURCE=' + str(OUT / 'source/support'), '-DXSIM_DORMANT_SERVER_COMPONENTS=OFF',
        '-DXSIM_STARTUP_LOADER_SHA256=c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',
        '-DXSIM_MAIN_VERDICT_HEADER=' + str(OUT / 'source/main-verdict.hpp')])
    run('server-build', ['cmake', '--build', str(OUT / 'build'), '--target', 'darlingserver', '--parallel', '2'], timeout=1800)
    shutil.copyfile(OUT / 'build/server/darlingserver', OUT / 'darlingserver')
    run('client-compile', ['clang-19', '--target=x86_64-apple-macos11.0', '-std=c11', '-O2', '-ffreestanding',
        '-fPIC', '-Wall', '-Wextra', '-Werror', '-fno-stack-protector', '-c', str(ROOT / 'native/remap_mmap.c'), '-o', str(OUT / 'remap_mmap.o')])
    run('client-link', ['ld64.lld', '-dylib', '-arch', 'x86_64', '-platform_version', 'macos', '11.0', '11.0',
        '-install_name', LIBRARY, '-L' + str(PARENT), '-lsystem_kernel',
        '-L/home/sal/dev/xsim-linux/.cache/darling-root/usr/libexec/darling/usr/lib/system', '-ldyld',
        '-o', str(OUT / 'libxsim_remap.dylib'), str(OUT / 'remap_mmap.o')])
    # The same Linux-only code runs in both loader contexts, but a macOS image
    # is not loadable by dyld_sim unless it is on Apple's host-support list.
    shutil.copyfile(OUT / 'libxsim_remap.dylib', OUT / 'libxsim_remap_sim.dylib')
    set_platform(OUT / 'libxsim_remap_sim.dylib', 7)
    binding = bind_client(PARENT / 'libsystem_kernel.dylib', OUT / 'libsystem_kernel.dylib')
    (OUT / 'build-receipt.json').write_text(json.dumps(dict(parent=str(PARENT), parent_sha256=PIN,
        baseline_server_equal=True, source_verified_against_frozen_archive=True, binding=binding,
        timer_source_sha256={n: sha(source / n) for n in TIMER_FILES},
        patched_source_sha256={n: sha(source / n) for n in PATCHED_FILES},
        server_sha256=sha(OUT / 'darlingserver'),
        source_sha256={n: sha(ROOT / n) for n in INPUTS}, live_run=False, installed=False), indent=2) + '\n')


def freeze():
    parent = verify_snapshot(PARENT)
    if sha(PARENT / 'snapshot.json') != PIN:
        raise ValueError('parent changed')
    receipt = json.loads((OUT / 'build-receipt.json').read_text())
    if receipt['source_sha256'] != {n: sha(ROOT / n) for n in INPUTS}:
        raise ValueError('source changed since build')
    if receipt['timer_source_sha256'] != {n: sha(OUT / 'source/darlingserver' / n) for n in TIMER_FILES}:
        raise ValueError('timer source changed since build')
    if receipt['patched_source_sha256'] != {n: sha(OUT / 'source/darlingserver' / n) for n in PATCHED_FILES}:
        raise ValueError('patched source changed since build')
    if receipt['server_sha256'] != sha(OUT / 'darlingserver'):
        raise ValueError('server changed since build')
    provider = OUT / 'provider'
    provider.mkdir()
    changed = ['darlingserver', 'libsystem_kernel.dylib', 'libxsim_remap.dylib', 'libxsim_remap_sim.dylib']
    for name in parent['files']:
        dest = provider / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile((OUT if name in changed else PARENT) / name, dest)
    for name in changed:
        if name not in parent['files']:
            shutil.copyfile(OUT / name, provider / name)
    for name in INPUTS:
        dest = provider / 'remap-source' / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, dest)
    shutil.copyfile(OUT / 'build-receipt.json', provider / 'remap-build-receipt.json')
    with tarfile.open(provider / 'remap-server-source.tar.gz', 'w:gz') as archive:
        archive.add(OUT / 'source', arcname='source')
        archive.add(OUT / 'wrapper', arcname='wrapper')
    handoff = json.loads((provider / 'handoff.json').read_text())
    handoff.update(kind='Fixed remap, timer rearm, pending continuation and kernel worker capacity; offline candidate', predecessor_snapshot_sha256=PIN, qualified_for_receiving=False)
    handoff['host_install_mapping']['libxsim_remap.dylib'] = '/usr/libexec/darling' + LIBRARY
    handoff['overlay_install_mapping']['libxsim_remap_sim.dylib'] = LIBRARY.lstrip('/')
    # Host support libsystem_kernel is also loaded by dyld_sim; all its added
    # dependencies must exist in the simulator namespace and have platform 7.
    dependency_edges = validate_simulator_dependencies(provider, handoff)
    (EVIDENCE / 'simulator-dependencies.json').write_text(json.dumps(dependency_edges, indent=2) + '\n')
    handoff['limits'] += ['No live Apple run or installation.',
        'Remap rejects mixed source VMAs, restricted max protection, shared COPY inheritance, large masks and VM tags.',
        'Source promotion retains the existing concurrent-writer and future-fork limitations; no general VM emulation claim.']
    handoff['provider_sha256'] = {n: sha(provider / n) for n in handoff['host_install_mapping'].keys() | handoff['overlay_install_mapping'].keys()}
    (provider / 'handoff.json').write_text(json.dumps(handoff, indent=2) + '\n')
    meta = {k: v for k, v in parent.items() if k != 'files'}
    meta.update(parent_snapshot_sha256=PIN, model_id='gpt-6.1-sol', runtime_changed=changed,
        kind='Fixed remap, timer rearm, pending continuation and kernel worker capacity; offline candidate', installed=False, live_run=False,
        install_additional_host_files={**parent.get('install_additional_host_files', {}), 'libxsim_remap.dylib': '/usr/libexec/darling' + LIBRARY},
        source_base_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        source_sha256=receipt['source_sha256'], timer_source_sha256=receipt['timer_source_sha256'],
        patched_source_sha256=receipt['patched_source_sha256'],
        qualification='Host remap and timer regression tests; no original Apple process run',
        files={str(p.relative_to(provider)): sha(p) for p in sorted(provider.rglob('*')) if p.is_file()})
    (provider / 'snapshot.json').write_text(json.dumps(meta, indent=2) + '\n')
    for path in [*provider.rglob('*'), provider]:
        path.chmod(0o555 if path.is_dir() else 0o444)
    verify_snapshot(provider)
    result = dict(path=str(provider), sha256=sha(provider / 'snapshot.json'), files=len(meta['files']))
    (EVIDENCE / 'freeze.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    {'build': build, 'freeze': freeze}[sys.argv[1]]()
