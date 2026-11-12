#!/usr/bin/env python3
"""Build the 17 client binaries of provider a8379c19 from source, from scratch.

    python3 tools/build_clean_clients.py --output <new dir> --evidence <new dir>

Nothing is installed; no xsim container, prefix, overlay or provider is touched.
Every object is compiled in this run; no object file or linked output of an
earlier stage is used. Read-only inputs (each checked by SHA-256 before use):

  * this repository at git HEAD (native/, tools/proc_info_platform_trace.c), plus
    two older revisions of single sources (FILESYSTEM_COMMIT, PROC_INFO_COMMIT)
  * the darlingserver fork at FORK_TAG (git archive; three shared headers
    are taken from its xsim/ directory and must equal the native/ copies)
  * Darling release debs 0.1.20260609~noble (darling-core, darling-system)
  * pinned upstream sources: .cache/evidence/workqueue-source (libkqueue
    b0795a2e, libpthread 99902928, Darling header tree), Darling e947f0d5
    (native-mldr-source, vibedarling), launchd dependency archives
  * Apple's libsystem_sim_kernel.dylib on the read-only runtime mount (export
    names only)
  * named files kept in earlier stage folders that are inputs, not outputs:
    see STAGE_INPUTS; the receipt lists them

Tools: host clang-19/ld64.lld 19.1.1, cc/ld/objcopy (GCC 13.3, binutils 2.42),
llvm-*-19, bwrap; docker image xsim-native-builder:24.04 (clang 18.1.3) for
mldr and for MIG (through tools/build_clean_server.sh).
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import shutil
import struct
import subprocess
import sys
import tarfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DATA = Path('/mnt/DATA/xsim-linux-cache')
PROVIDER = DATA / 'kernel-combined-20261110-r2/provider'
FORK = Path('/home/sal/dev/stackflip/darlingserver')
FORK_TAG = 'xsim-a8379c19-selfcontained'
SHARED_HEADERS = ('xsim-credentials.h', 'iokit_power_bridge.h', 'process_signal_numbers.h')
DEBS = ROOT / '.cache/downloads/darling-debs/debs_20260609'
DEB_SHA256 = {
    'darling-core_0.1.20260609~noble_amd64.deb': None,
    'darling-system_0.1.20260609~noble_amd64.deb': None,
}
STOCK_SHA256 = {  # unedited Darling release files (== .cache/darling-root)
    'usr/lib/dyld': 'fb661324429a384480b57c8eeeddedb22ec8bb90db2e83a46b2e872e31e55b66',
    'usr/lib/system/libsystem_kernel.dylib': '7c4fb3bdf9093cca7e7e6d6533bf8f3595133b30480740fd29d47f199224f5c6',
    'usr/lib/system/libsystem_platform.dylib': '4d011e757f1ee1c75e55e5272506f083928f174ca42659fae71f5b5eed010d93',
    'usr/lib/system/libsystem_pthread.dylib': 'e316828ec94dfc937c8638376ae4250ca6210ed7606ee96db0c541fc1e9205f0',
}
WQ = ROOT / '.cache/evidence/workqueue-source'
HEADER_TREE = WQ / 'header-tree'
SDK_INCLUDE = HEADER_TREE / 'Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk/usr/include'
LIBPTHREAD = WQ / 'darling-libpthread-99902928259e2305bef1db61fa455db5c171cb1b'
RUNTIME_ROOT = DATA / ('host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/'
                       'iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
MOUNTED_ROOT = Path('/Volumes/SystemRoot/ios-mount/root/Library/Developer/CoreSimulator/Profiles/'
                    'Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
DARLING_PIN = 'e947f0d5a3c6bba27e3631d9bf0da2a9840e6894'
VIBEDARLING = DATA / 'vibedarling'
MLDR_SOURCE = DATA / 'native-mldr-source'
BUILDER_IMAGE = 'xsim-native-builder:24.04'

# Source revisions of this repository that differ from HEAD (found by
# compiling every revision of the file; see the receipt).
FILESYSTEM_COMMIT = 'd49ccb65'  # filesystem.o in libxsim_kernel_base (no identity define)
PROC_INFO_COMMIT = 'fcb8db6a'   # proc_info.o in libxsim_kernel_base

# Inputs that live only in earlier stage folders. Each is a source or a
# recorded upstream download, never a compiled object; pinned by SHA-256.
STAGE_INPUTS = {
    # darlingserver generate-rpc-wrappers.py versions that produced the RPC
    # client objects (older RPC tables than the fork).
    'v80_rpc_generator': (DATA / 'native-integrated-v80-20261023-glm-r3/server-source/darlingserver/scripts/generate-rpc-wrappers.py',
                          'b80f99dd05dce18c500329ef7cef9af0601f84e3033fd5908779beea241e1c30'),
    'v85_rpc_generator': (DATA / 'native-memory-entry-file-v85/server/source/darlingserver/scripts/generate-rpc-wrappers.py',
                          '30f56f0dfa9f68656e46b7ce491074d7f4e1657caa77bc263c11250c4d10400f'),
    # mldr: generated RPC client of the v59 server protocol and its headers
    'mldr_rpc_c': (DATA / 'native-csops-status-v59-protocol-r1/server/src/rpc.c',
                   '8e2c08d33d555619a8a4734ea028594d6b5e2b140c28480dbd4bda3581621276'),
    # pthread: Darling patch and the two headers fetched from pinned upstream
    'pthread_patch': (DATA / 'display-pthread-outside-qos-candidate-v2/darling-pthread-outside-qos.patch', None),
    'pthread_with_helper_c': (DATA / 'display-pthread-outside-qos-build-v2/pthread-with-helper.c',
                              'd2dd922b7e0b893cfc1b0a675e273e693f3f8ecebeef66dcc7b28b499f0f07be'),
    'pthread_dlfcn_h': (DATA / 'display-pthread-outside-qos-build-v2/headers/dlfcn.h',
                        'b61727c949f75682ff81db00aa7414aa72dea1989ac9d06e5ad7a3393b8e639b'),
    'pthread_alloc_once_private_h': (DATA / 'display-pthread-outside-qos-build-v2/darling-Libsystem-84dd2bf790fcd6b801688c4ce8f66b3235f55640/alloc_once_private.h',
                                     '322b649fb4a6793f166ad5ebb02b806ac66e6d4f860e0347b2affa35103c5fe9'),
    # host launchd: upstream dependency archives downloaded at their pins
    'launchd_dependencies': (DATA / 'bootstrap-host-launchd-build-v21/dependencies', None),
    'launchd_provenance': (DATA / 'bootstrap-host-launchd-build-v21/host-launchd-provenance.json', None),
}
# Directory whose path is compiled into three libkqueue objects (assert()).
KQUEUE_RECORDED_PATH = DATA / 'native-workloop-worker-creation-v66-kernel-build-r2/kqueue'

BASE_FLAGS = ['--target=x86_64-apple-macos11.0', '-std=c11', '-ffreestanding', '-fPIC', '-O2',
              '-Wall', '-Wextra', '-Werror', '-fno-stack-protector']
# Link order of libxsim_kernel_base as recorded in adapter-build.json.
BASE_OBJECTS = ['eventlink', 'mach_msg2', 'mach_msg_aux', 'voucher', 'work_interval', 'pthread_compat',
                'platform_compat', 'filesystem', 'afunix', 'fileport', 'sandbox', 'csops_status', 'channel',
                'kernel_init', 'spawnattr', 'spawn_ports', 'workqueue', 'ulock', 'workloop', 'voucher_trap',
                'bootargs', 'bootargs_sysctl', 'activity', 'proc_info', 'credentials', 'anonymous_vm',
                'watchports/posix_spawn', 'watchports/watchports_rpc', 'watchports/helpers',
                'anonymous_vm_forward', 'kqueue/posix_platform', 'kqueue/linux_platform',
                'kqueue/linux_signal', 'kqueue/linux_timer', 'kqueue/linux_user', 'kqueue/linux_vnode',
                'kqueue/linux_write', 'kqueue/linux_read', 'kqueue/linux_proc', 'kqueue/linux_machport',
                'kqueue/linux_fs', 'kqueue/common_filter', 'kqueue/common_knote', 'kqueue/common_map',
                'kqueue/common_kevent', 'kqueue/common_kqueue', 'kqueue/darling_listenregistry',
                'proc_info_platform_trace']


def sha(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


class Recorder:
    """Run commands; record command, exit code, stdout/stderr, elapsed time."""

    def __init__(self, evidence):
        self.evidence = evidence
        self.count = 0
        self.dependencies = {}

    def run(self, command, label=None, check=True, depfile=None, **kwargs):
        self.count += 1
        name = '%03d-%s' % (self.count, label or Path(str(command[0])).name)
        kwargs.setdefault('capture_output', 'stdout' not in kwargs)
        started = time.monotonic()
        result = subprocess.run([str(c) for c in command], **kwargs)
        elapsed = time.monotonic() - started
        out = result.stdout if isinstance(result.stdout, (bytes, str)) else b''
        err = result.stderr if isinstance(result.stderr, (bytes, str)) else b''
        record = dict(command=[str(c) for c in command], cwd=str(kwargs.get('cwd') or os.getcwd()),
                      exit_code=result.returncode, elapsed_seconds=round(elapsed, 3))
        (self.evidence / 'commands').mkdir(exist_ok=True)
        (self.evidence / 'commands' / (name + '.json')).write_text(json.dumps(record, indent=1) + '\n')
        for suffix, data in (('stdout', out), ('stderr', err)):
            if data:
                mode = 'wb' if isinstance(data, bytes) else 'w'
                with open(self.evidence / 'commands' / (name + '.' + suffix), mode) as f:
                    f.write(data)
        if depfile and Path(depfile).exists():
            text = Path(depfile).read_text().replace('\\\n', ' ')
            for item in shlex.split(text.split(':', 1)[1]) if ':' in text else []:
                p = Path(item)
                if p.is_file():
                    self.dependencies[str(p.resolve())] = None
        if check and result.returncode:
            raise RuntimeError('command failed (%s): %s\n%s' % (name, ' '.join(record['command']),
                               err.decode() if isinstance(err, bytes) else err))
        return result

    def compile(self, command, label=None):
        """Compile with a dependency file; -MD does not change the object."""
        command = [str(c) for c in command]
        if '-c' in command and '-o' in command and '-MD' not in command and '-E' not in command:
            obj = command[command.index('-o') + 1]
            command = command[:1] + ['-MD', '-MF', obj + '.d'] + command[1:]
            return self.run(command, label, depfile=obj + '.d')
        return self.run(command, label)


class SubprocessShim:
    """Route an imported builder's subprocess calls through the recorder."""

    def __init__(self, recorder, module):
        self.recorder, self.module = recorder, module

    def run(self, command, check=False, capture_output=False, text=False, **kwargs):
        command = [str(c) for c in command]
        if command[0].startswith('clang') and '-c' in command:
            result = self.recorder.compile(command, self.module + '-' + Path(command[-1]).stem)
        else:
            depfile = command[command.index('-MF') + 1] if '-MF' in command else None
            result = self.recorder.run(command, self.module, check=False, depfile=depfile, **kwargs)
        if check and result.returncode:
            raise subprocess.CalledProcessError(result.returncode, command)
        if text:
            result.stdout = result.stdout.decode() if isinstance(result.stdout, bytes) else result.stdout
            result.stderr = result.stderr.decode() if isinstance(result.stderr, bytes) else result.stderr
        return result

    def check_output(self, command, text=False, **kwargs):
        return subprocess.check_output(command, text=text, **kwargs)


class quiet:
    """Send an imported builder's printed report to the evidence folder."""

    def __init__(self, evidence, name):
        self.path = evidence / (name + '.stdout.json')

    def __enter__(self):
        import contextlib
        self.stream = open(self.path, 'a')
        self.redirect = contextlib.redirect_stdout(self.stream)
        self.redirect.__enter__()

    def __exit__(self, *exc):
        self.redirect.__exit__(*exc)
        self.stream.close()


def with_shim(recorder, module, label):
    module.subprocess = SubprocessShim(recorder, label)
    return module


def set_platform(path, platform):
    from tools.patch_darling_kernel import set_platform as setp
    setp(Path(path), platform)


def git_archive(repo, ref, paths, destination):
    destination.mkdir(parents=True, exist_ok=True)
    data = subprocess.check_output(['git', '-C', str(repo), 'archive', ref, *paths])
    tarfile.open(fileobj=io.BytesIO(data)).extractall(destination, filter='data')


# ----------------------------------------------------------------- inputs

def prepare_inputs(out, rec):
    inputs = out / 'inputs'
    inputs.mkdir()
    pins = {}
    for key, (path, digest) in STAGE_INPUTS.items():
        if not path.exists():
            raise SystemExit('missing input %s: %s' % (key, path))
        if digest and sha(path) != digest:
            raise SystemExit('input %s changed: %s' % (key, path))
        pins[key] = dict(path=str(path), sha256=digest or (sha(path) if path.is_file() else None))
    # Fork: full export of the tag (generator, include) and the shared headers.
    commit = subprocess.check_output(['git', '-C', str(FORK), 'rev-parse', '--verify',
                                      FORK_TAG + '^{commit}'], text=True).strip()
    git_archive(FORK, commit, [], inputs / 'fork')
    headers = inputs / 'fork-headers'
    headers.mkdir()
    for name in SHARED_HEADERS:
        data = subprocess.check_output(['git', '-C', str(FORK), 'show', '%s:xsim/%s' % (commit, name)])
        (headers / name).write_bytes(data)
        if data != (ROOT / 'native' / name).read_bytes():
            raise SystemExit('fork copy of %s (%s %s) differs from native/%s; the fork owns this '
                             'header: reconcile native/ first' % (name, FORK_TAG, commit[:8], name))
    # Repository sources at HEAD and two older single-file revisions.
    head = subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True).strip()
    git_archive(ROOT, head, ['native', 'tools/proc_info_platform_trace.c'], inputs / 'repo-HEAD')
    for name in SHARED_HEADERS:  # quoted includes must fall through to the fork copy
        (inputs / 'repo-HEAD/native' / name).unlink()
    for commit_ in (FILESYSTEM_COMMIT, PROC_INFO_COMMIT):
        git_archive(ROOT, commit_, ['native'], inputs / ('repo-' + commit_))
    # Stock Darling files from the release packages.
    stock = inputs / 'stock'
    for deb in DEB_SHA256:
        rec.run(['dpkg-deb', '-x', DEBS / deb, stock], 'dpkg-deb')
        pins['deb:' + deb] = dict(path=str(DEBS / deb), sha256=sha(DEBS / deb))
    system = stock / 'usr/libexec/darling'
    for name, digest in STOCK_SHA256.items():
        if sha(system / name) != digest:
            raise SystemExit('stock %s differs from the recorded release file' % name)
    if not (RUNTIME_ROOT / 'usr/lib/system/libsystem_sim_kernel.dylib').exists():
        raise SystemExit('runtime image not mounted read-only at ' + str(RUNTIME_ROOT))
    return dict(inputs=inputs, fork=inputs / 'fork', fork_commit=commit, fork_headers=headers,
                head=head, src=inputs / 'repo-HEAD', system=system, pins=pins)


# ----------------------------------------------------------------- pieces

def image_defines(system):
    from xsim.macho import MachO
    image = MachO.open(system / 'usr/lib/system/libsystem_kernel.dylib')
    platform = MachO.open(system / 'usr/lib/system/libsystem_platform.dylib')
    anchor = image.symbols['___linux_syscall']
    d = lambda s: image.symbols[s] - anchor
    afunix = {'EXPAND': 'vchroot_expand', 'UNEXPAND': 'vchroot_unexpand', 'ATFD': 'atfd',
              'ERRNO': 'errno_linux_to_bsd', 'CANCELED': 'sys_pthread_canceled', 'BIND': 'sys_bind',
              'CONNECT': 'sys_connect_nocancel', 'GETSOCKNAME': 'sys_getsockname',
              'GETPEERNAME': 'sys_getpeername', 'ACCEPT': 'sys_accept_nocancel',
              'SENDTO': 'sys_sendto_nocancel', 'RECVFROM': 'sys_recvfrom_nocancel',
              'SENDMSG': 'sys_sendmsg_nocancel', 'RECVMSG': 'sys_recvmsg_nocancel',
              'FLAGS': 'msgflags_bsd_to_linux'}
    filesystem = ['-D%s=%dLL' % (n, d(s)) for n, s in (
        ('XSIM_VCHROOT_POINTER_DELTA', '_vchroot_expand'), ('XSIM_ATFD_POINTER_DELTA', '_atfd'),
        ('XSIM_UNEXPAND_POINTER_DELTA', '_vchroot_unexpand'),
        ('XSIM_GETATTRLISTAT_POINTER_DELTA', '_sys_getattrlistat'),
        ('XSIM_ERRNO_POINTER_DELTA', '_errno_linux_to_bsd'))] + ['-DXSIM_FILEPORT_BACKEND']
    # Same flag logic as tools/build_native_kernel.py with every feature enabled.
    extra = {
        'voucher': ['-DXSIM_VOUCHER_POINTER_DELTA=%dULL' % (image.symbols['__libkernel_voucher_functions'] - image.symbols['_mach_msg'])],
        'spawn_ports': ['-DXSIM_WATCHPORTS_ENABLED'],
        'spawnattr': ['-DXSIM_WATCHPORTS_ENABLED'],
        'platform_compat': ['-DXSIM_PLATFORM_PFZ_POINTER_DELTA=%dULL' % (platform.symbols['___pfz_setup'] - platform.symbols['___libplatform_init'])]
            + ['-D%s=%dULL' % (n, platform.symbols[s] - platform.symbols['___libplatform_init']) for n, s in
               (('XSIM_PLATFORM_UNFAIR_LOCK_POINTER_DELTA', '_os_unfair_lock_lock'),
                ('XSIM_PLATFORM_UNFAIR_UNLOCK_POINTER_DELTA', '_os_unfair_lock_unlock'))],
        'workqueue': ['-DXSIM_WORKQUEUE_ENABLE_FEATURES', '-DXSIM_WORKLOOP_ENABLE_FEATURES'],
        'workloop': ['-DXSIM_SYNC_IPC_VALIDATION', '-DXSIM_SYNC_IPC_BACKEND'],
        'ulock': ['-D%s=%dLL' % (n, d(s)) for n, s in (('XSIM_ULOCK_WAIT_DELTA', '_sys_ulock_wait'), ('XSIM_ULOCK_WAKE_DELTA', '_sys_ulock_wake'))],
        'proc_info': ['-DXSIM_PROC_INFO_POINTER_DELTA=%dLL' % d('_sys_proc_info')],
        'credentials': ['-DXSIM_BSDTHREAD_CREATE_POINTER_DELTA=%dLL' % d('_sys_bsdthread_create')],
        'bootargs': ['-DXSIM_SYSCTL_POINTER_DELTA=%dLL' % d('_sys_sysctlbyname')],
        'bootargs_sysctl': ['-DXSIM_SYSCTL_MIB_POINTER_DELTA=%dLL' % d('_sys_sysctl')],
        'kernel_init': ['-DXSIM_KERNEL_INIT_CONTINUATION_DELTA=%d' % (image.symbols['___libkernel_init'] + 8 - image.symbols['_mach_msg']),
                        '-DXSIM_SYS_POSIX_SPAWN_POINTER_DELTA=%dLL' % d('_sys_posix_spawn'),
                        '-DXSIM_KERNEL_INIT_SPAWNATTR', '-DXSIM_KERNEL_INIT_KQUEUE'],
        'afunix': ['-DXSIM_AF_%s=%dLL' % (n, d('_' + s)) for n, s in afunix.items()],
        'anonymous_vm': ['-mstackrealign', '-DXSIM_VM_DEALLOCATE_MIG_DELTA=%dLL' % d('__kernelrpc_mach_vm_deallocate'), '-DXSIM_SANDBOX_BACKEND'],
        'filesystem': filesystem,
    }
    forward = []
    for symbol, prologue, define in (
            ('_mach_vm_map', '554889e54156534883ec60', 'XSIM_VM_MAP_CONTINUATION_DELTA'),
            ('_mach_vm_deallocate', '554889e54883ec20', 'XSIM_VM_DEALLOCATE_CONTINUATION_DELTA'),
            ('_sys_fork', '554889e54883ec30', 'XSIM_VM_FORK_CONTINUATION_DELTA'),
            ('_sys_mmap', '554889e54883ec40', 'XSIM_VM_MMAP_CONTINUATION_DELTA'),
            ('_sys_munmap', '554889e54883ec20', 'XSIM_VM_MUNMAP_CONTINUATION_DELTA'),
            ('_mach_make_memory_entry_64', '554889e54881eca0000000', 'XSIM_VM_MAKE_ENTRY_CONTINUATION_DELTA'),
            ('_sys_mprotect', '554889e54883ec30', 'XSIM_VM_MPROTECT_CONTINUATION_DELTA'),
            ('_mach_vm_protect', '554889e54883ec30', 'XSIM_VM_PROTECT_CONTINUATION_DELTA')):
        expected = bytes.fromhex(prologue)
        start = image.file_offset(image.symbols[symbol])
        if image.data[start:start + len(expected)] != expected:
            raise ValueError('unexpected Darling prologue: ' + symbol)
        forward.append('-D%s=%d' % (define, image.symbols[symbol] + len(expected) - anchor))
    process = ['-DXSIM_PROC_INFO_CONTINUATION=%dLL' % (0xb2000 - anchor),  # __XSIM_TERM, fixed address
               '-DXSIM_ERRNO_DELTA=%dLL' % d('_errno_linux_to_bsd')]
    return image, extra, forward, process


def build_watchports(rec, destination, image, server_source):
    from tools import build_watchports
    with_shim(rec, build_watchports, 'watchports')
    build_watchports.build_objects(destination, image, server_source)
    return destination


def build_kqueue_stage(destination):
    """Sub-mode run inside bwrap: build libkqueue objects at `destination`."""
    from tools import build_native_kqueue
    evidence = Path(os.environ['XSIM_KQUEUE_EVIDENCE'])
    evidence.mkdir(parents=True, exist_ok=True)
    rec = Recorder(evidence)
    with_shim(rec, build_native_kqueue, 'kqueue')
    build_native_kqueue.build_objects(Path(destination), with_workloop=True)
    (evidence / 'dependencies.json').write_text(json.dumps(sorted(rec.dependencies), indent=1) + '\n')


def build_base(out, ctx, rec, defines):
    image, extra, forward, _ = defines
    work = out / 'work/kernel-base'
    objects = work / 'objects'
    (objects / 'kqueue').mkdir(parents=True)
    include = ['-I', ctx['fork_headers']]
    src = ctx['src'] / 'native'
    for name in BASE_OBJECTS:
        if '/' in name or name in ('anonymous_vm_forward', 'proc_info_platform_trace'):
            continue
        source = src / (name + '.c')
        if name == 'filesystem':
            source = ctx['inputs'] / ('repo-%s/native/filesystem.c' % FILESYSTEM_COMMIT)
        if name == 'proc_info':
            source = ctx['inputs'] / ('repo-%s/native/proc_info.c' % PROC_INFO_COMMIT)
        rec.compile(['clang-19', *BASE_FLAGS, *extra.get(name, []), *include, '-c', source,
                     '-o', objects / (name + '.o')], 'base-' + name)
    # Recorded by tools/build_proc_info_platform_trace.py: keep the retained entry.
    rec.run(['llvm-objcopy-19', '--redefine-sym', '_xsim_sys_proc_info=_xsim_retained_proc_info',
             objects / 'proc_info.o'], 'base-proc_info-rename')
    rec.compile(['clang-19', *BASE_FLAGS, '-c', ctx['inputs'] / 'repo-HEAD/tools/proc_info_platform_trace.c',
                 '-o', objects / 'proc_info_platform_trace.o'], 'base-proc_info_platform_trace')
    rec.compile(['clang-19', '--target=x86_64-apple-macos11.0', '-fPIC', *forward, '-c',
                 src / 'anonymous_vm_forward.S', '-o', objects / 'anonymous_vm_forward.o'], 'base-anonymous_vm_forward')
    # Raw spawn and its helpers from the fork's RPC table; the watchports RPC
    # client object from the v80 table it was generated from.
    fork_wp = build_watchports(rec, work / 'watchports-fork', image, ctx['fork'])
    v80 = STAGE_INPUTS['v80_rpc_generator'][0].parents[1]
    v80_wp = build_watchports(rec, work / 'watchports-v80', image, v80)
    (objects / 'watchports').mkdir()
    shutil.copyfile(fork_wp / 'posix_spawn.o', objects / 'watchports/posix_spawn.o')
    shutil.copyfile(fork_wp / 'helpers.o', objects / 'watchports/helpers.o')
    shutil.copyfile(v80_wp / 'watchports_rpc.o', objects / 'watchports/watchports_rpc.o')
    # libkqueue at the path compiled into its assert() strings, in a private
    # mount namespace; the real directory is never written.
    kq = work / 'kqueue'
    kq.mkdir()
    kq_evidence = rec.evidence / 'kqueue'
    if KQUEUE_RECORDED_PATH.is_dir():
        command = ['bwrap', '--dev-bind', '/', '/', '--unshare-net', '--bind', kq, KQUEUE_RECORDED_PATH,
                   '--setenv', 'XSIM_KQUEUE_EVIDENCE', kq_evidence, '--',
                   sys.executable, Path(__file__).resolve(), '--kqueue-stage', KQUEUE_RECORDED_PATH]
    else:
        command = [sys.executable, Path(__file__).resolve(), '--kqueue-stage', kq]
    rec.run(command, 'kqueue-bwrap', env=dict(os.environ, XSIM_KQUEUE_EVIDENCE=str(kq_evidence)))
    for path in kq.glob('*.o'):
        shutil.copyfile(path, objects / 'kqueue' / path.name)
    for dep in json.loads((kq_evidence / 'dependencies.json').read_text()):
        rec.dependencies[dep.replace(str(KQUEUE_RECORDED_PATH), str(kq))] = None
    system = ctx['system']
    # lld mixes the output file name into LC_UUID; the recorded name is linked.dylib.
    linked = work / 'linked.dylib'
    rec.run(['ld64.lld', '-dylib', '-arch', 'x86_64', '-platform_version', 'macos', '11.0', '11.0',
             '-syslibroot', system, '-L' + str(system / 'usr/lib/system'), '-L' + str(system / 'usr/lib'),
             '-lsystem_kernel', '-ldyld', '-lsystem_c', '-lsystem_malloc', '-lsystem_pthread',
             '-lsystem_platform', '-current_version', '1.0', '-compatibility_version', '1.0',
             '-install_name', '/usr/lib/system/libxsim_kernel.dylib', '-o', linked,
             *[objects / (n + '.o') for n in BASE_OBJECTS]], 'base-link')
    rec.run(['llvm-install-name-tool-19', '-id', '/usr/lib/system/libxsim_kernel_base.dylib', linked], 'base-id')
    shutil.copyfile(linked, out / 'libxsim_kernel_base.dylib')
    shutil.copyfile(linked, out / 'libxsim_kernel_base_sim.dylib')
    set_platform(out / 'libxsim_kernel_base_sim.dylib', 7)


def build_kernel(out, ctx, rec, defines):
    image, extra, _, _ = defines
    work = out / 'work/kernel'
    work.mkdir(parents=True)
    src = ctx['src'] / 'native'
    identity = extra['filesystem'] + ['-DXSIM_FILESYSTEM_IDENTITY']
    units = [('filesystem', 'filesystem.c', identity), ('filesystem_identity', 'filesystem_identity.c', identity),
             ('filesystem_private_dispatch', 'filesystem_private_dispatch.c', identity),
             ('interpose-host', 'filesystem_api_interpose.c', ['-DXSIM_DISABLE_PUBLIC_INTERPOSE']),
             ('interpose-sim', 'filesystem_api_interpose.c', ['-DXSIM_SIMULATOR_PUBLIC'])]
    for name, source, flags in units:
        rec.compile(['clang-19', *BASE_FLAGS, *flags, '-I', ctx['fork_headers'], '-c', src / source,
                     '-o', work / (name + '.o')], 'kernel-' + name)
    v85 = STAGE_INPUTS['v85_rpc_generator'][0].parents[1]
    rpc = build_watchports(rec, work / 'rpc', image, v85)
    system = ctx['system']
    platform1 = work / 'libxsim_kernel_base_sim-platform1.dylib'
    shutil.copyfile(out / 'libxsim_kernel_base_sim.dylib', platform1)
    set_platform(platform1, 1)  # as recorded: link the sim variant against a macOS-tagged copy
    for variant, base, interpose in (('libxsim_kernel.dylib', out / 'libxsim_kernel_base.dylib', 'interpose-host'),
                                     ('libxsim_kernel_sim.dylib', platform1, 'interpose-sim')):
        rec.run(['ld64.lld', '-dylib', '-arch', 'x86_64', '-platform_version', 'macos', '11.0', '11.0',
                 '-syslibroot', system, '-L' + str(system / 'usr/lib/system'), '-L' + str(system / 'usr/lib'),
                 '-lsystem_kernel', '-lsystem_c', '-lsystem_platform', '-lsystem_malloc', '-ldyld',
                 '-reexport_library', base, '-install_name', '/usr/lib/system/libxsim_kernel.dylib',
                 '-o', out / variant, rpc / 'watchports_rpc.o', rpc / 'helpers.o', work / 'filesystem.o',
                 work / 'filesystem_identity.o', work / 'filesystem_private_dispatch.o', work / (interpose + '.o')],
                'kernel-link-' + variant)
    set_platform(out / 'libxsim_kernel_sim.dylib', 7)


def build_sim_kernel(out, ctx, rec):
    from tools import build_sim_kernel_bridge
    work = out / 'work/sim-kernel'
    work.mkdir(parents=True)
    with_shim(rec, build_sim_kernel_bridge, 'sim-kernel-bridge')
    with quiet(rec.evidence, 'sim-kernel-bridge'):
        build_sim_kernel_bridge.build(RUNTIME_ROOT, work / 'bridge', MOUNTED_ROOT, ctx['system'])
    rec.compile(['clang-19', '--target=x86_64-apple-macos11.0', '-std=c11', '-O2', '-ffreestanding', '-fPIC',
                 '-Wall', '-Wextra', '-Werror', '-fno-stack-protector', '-c',
                 ctx['src'] / 'native/filesystem_enumeration_bridge.c', '-o', work / 'enumeration.o'],
                'sim-kernel-enumeration')
    link_dir = work / 'link'
    link_dir.mkdir()
    for name in ('libxsim_kernel.dylib', 'libxsim_kernel_base.dylib'):  # lld resolves the re-export here
        shutil.copyfile(out / name, link_dir / name)
    system = ctx['system']
    rec.run(['ld64.lld', '-dylib', '-arch', 'x86_64', '-platform_version', 'macos', '11.0', '11.0',
             '-syslibroot', system, '-L' + str(link_dir), '-L' + str(system / 'usr/lib/system'),
             '-L' + str(system / 'usr/lib'), '-lxsim_kernel', '-lsystem_kernel', '-ldyld',
             '-reexport_library', work / 'bridge/original-sim-kernel.tbd',
             '-install_name', '/usr/lib/system/libsystem_sim_kernel.dylib',
             '-compatibility_version', '1.0', '-current_version', '1.0',
             '-o', out / 'libsystem_sim_kernel.dylib', work / 'bridge/sim_kernel_init.o', work / 'enumeration.o'],
            'sim-kernel-link')
    set_platform(out / 'libsystem_sim_kernel.dylib', 7)


def build_small(out, ctx, rec, defines):
    image, _, _, process = defines
    system = ctx['system']
    work = out / 'work/small'
    work.mkdir(parents=True)
    src = ctx['src'] / 'native'
    for name, source, flags in (('process', 'process_lifecycle.c', process), ('remap', 'remap_mmap.c', [])):
        obj = work / (source[:-2] + '.o')
        rec.compile(['clang-19', *BASE_FLAGS, *flags, '-I', ctx['fork_headers'], '-c', src / source, '-o', obj],
                    name + '-compile')
        lib = out / ('libxsim_%s.dylib' % name)
        rec.run(['ld64.lld', '-dylib', '-arch', 'x86_64', '-platform_version', 'macos', '11.0', '11.0',
                 '-install_name', '/usr/lib/system/libxsim_%s.dylib' % name, '-L' + str(system / 'usr/lib/system'),
                 '-lsystem_kernel', '-ldyld', '-o', lib, obj], name + '-link')
        shutil.copyfile(lib, out / ('libxsim_%s_sim.dylib' % name))
        set_platform(out / ('libxsim_%s_sim.dylib' % name), 7)
    # mk_timer: the fork's RPC table (it adds mk_timer_arm_leeway).
    from tools.build_filesystem_identity import protocol_table
    timer = work / 'mk-timer'
    timer.mkdir()
    protocol_table(ctx['fork'] / 'scripts/generate-rpc-wrappers.py', timer / 'protocol')
    full = (timer / 'protocol/rpc.c').read_text()
    (timer / 'rpc.c').write_text(full[:full.index('int dserver_rpc_explicit_checkin(')] +
                                 full[full.index('int dserver_rpc_explicit_mk_timer_arm_leeway('):])
    shutil.copyfile(src / 'mk_timer_arm_leeway.c', timer / 'entry.c')
    definitions = SDK_INCLUDE / 'darling/emulation/linux_premigration/resources/dserver-rpc-defs.h'
    flags = ['--target=x86_64-apple-macos11.0', '-std=gnu11', '-O2', '-fPIC', '-fno-stack-protector', '-nostdinc',
             '-D_DARWIN_C_SOURCE', '-DDARLING', '-Wno-nullability-completeness', '-Wno-expansion-to-defined',
             '-Wno-macro-redefined', '-Wno-availability', '-Wno-error=int-conversion',
             '-I' + str(timer / 'protocol'), '-I' + str(SDK_INCLUDE), '-I' + str(HEADER_TREE / 'src/external/xnu'),
             '-I' + str(ctx['fork'] / 'include'),
             '-I' + str(ROOT / '.cache/large/native-mldr-lifecycle-reproducible/source/elfcalls'),
             '-I' + str(ROOT / '.cache/large/native-watchports-v22-server-build/src/startup'),
             '-isystem', subprocess.check_output(['clang-19', '-print-resource-dir'], text=True).strip() + '/include',
             '-DXSIM_LIBKERNEL_FUNCTIONS_DELTA=%d' % (image.symbols['__libkernel_functions'] - image.symbols['___linux_syscall'])]
    helpers, objects = {}, []
    for stem in ('rpc', 'entry'):
        source, obj = timer / (stem + '.c'), timer / (stem + '.o')
        extra = ['-include', str(definitions)] if stem == 'rpc' else []
        rec.compile(['clang-19', *flags, *extra, '-c', source, '-o', obj], 'mk-timer-%s-initial' % stem)
        names = [l.split()[-1] for l in subprocess.check_output(['llvm-nm-19', '--undefined-only', str(obj)],
                                                                text=True).splitlines() if l.strip()]
        aliases = {}
        for name in names:
            if name in ('___linux_syscall', '_dserver_rpc_mk_timer_arm_leeway'):
                continue
            aliases[name[1:]] = 'xsim_timer_raw_' + name[1:]
            helpers[aliases[name[1:]]] = image.symbols[name] - image.symbols['___linux_syscall']
        rec.run(['clang-19', *flags, *extra, *['-D%s=%s' % kv for kv in aliases.items()], '-E', source,
                 '-o', timer / (stem + '.i')], 'mk-timer-%s-preprocess' % stem)
        rec.run(['clang-19', '--target=x86_64-apple-macos11.0', '-O2', '-fPIC', '-fno-stack-protector',
                 '-Wno-error=int-conversion', '-x', 'cpp-output', '-c', timer / (stem + '.i'), '-o', obj],
                'mk-timer-%s-compile' % stem)
        objects.append(obj)
    asm = timer / 'helpers.S'
    asm.write_text('.text\n' + ''.join(
        '.globl _%s\n.private_extern _%s\n_%s:\n movq ___linux_syscall@GOTPCREL(%%rip), %%r11\n addq $%d, %%r11\n jmp *%%r11\n'
        % (n, n, n, delta) for n, delta in sorted(helpers.items())))
    rec.run(['clang-19', '--target=x86_64-apple-macos11.0', '-c', asm, '-o', timer / 'helpers.o'], 'mk-timer-helpers')
    objects.append(timer / 'helpers.o')
    rec.run(['ld64.lld', '-dylib', '-arch', 'x86_64', '-platform_version', 'macos', '11.0', '11.0',
             '-install_name', '/usr/lib/system/libxsim_mk_timer.dylib', '-L' + str(system / 'usr/lib/system'),
             '-lsystem_kernel', '-o', out / 'libxsim_mk_timer.dylib', *objects], 'mk-timer-link')
    shutil.copyfile(out / 'libxsim_mk_timer.dylib', out / 'libxsim_mk_timer_sim.dylib')
    set_platform(out / 'libxsim_mk_timer_sim.dylib', 7)


def build_stock_edits(out, ctx, rec):
    """dyld and libsystem_platform: HEAD patchers applied to the stock files."""
    from tools import patch_darling_dyld, patch_darling_provider
    with_shim(rec, patch_darling_dyld, 'dyld')
    system = ctx['system']
    work = out / 'work/stock-edits'
    work.mkdir(parents=True)
    with quiet(rec.evidence, 'dyld-patch'):
        patch_darling_dyld.patch(system / 'usr/lib/dyld', work / 'dyld', work / 'dyld-adapter', allow_interposing=True)
    shutil.copyfile(work / 'dyld', out / 'dyld')
    patch_darling_provider.patch(system / 'usr/lib/system/libsystem_platform.dylib', work / 'libsystem_platform.dylib',
                                 platform_init=True)
    shutil.copyfile(work / 'libsystem_platform.dylib', out / 'libsystem_platform.dylib')


def build_pthread(out, ctx, rec):
    """Darling libpthread 99902928 + outside-QoS helper patch, relinked with
    header padding, then the HEAD workqueue entry redirects."""
    from tools.patch_darling_provider import patch
    work = out / 'work/pthread'
    (work / 'src').mkdir(parents=True)
    shutil.copyfile(LIBPTHREAD / 'src/pthread.c', work / 'src/pthread.c')
    rec.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', work, '-i', STAGE_INPUTS['pthread_patch'][0]], 'pthread-patch')
    patched = work / 'src/pthread.c'
    recorded = STAGE_INPUTS['pthread_with_helper_c'][0]
    note = 'patch output equals recorded pthread-with-helper.c'
    if sha(patched) != sha(recorded):
        note = ('patch output differs from recorded pthread-with-helper.c (%s vs %s); compiled the patch output'
                % (sha(patched)[:12], sha(recorded)[:12]))
    headers = work / 'headers'
    (headers / 'os').mkdir(parents=True)
    shutil.copyfile(STAGE_INPUTS['pthread_dlfcn_h'][0], headers / 'dlfcn.h')
    shutil.copyfile(STAGE_INPUTS['pthread_alloc_once_private_h'][0], headers / 'os/alloc_once_private.h')
    (headers / 'System').symlink_to(VIBEDARLING / 'src/external/xnu/osfmk')
    flags = ['-DDARLING=1', '-Wno-error=int-conversion', '-I' + str(LIBPTHREAD), '-I' + str(LIBPTHREAD / 'private'),
             '-Wno-availability', '-I' + str(headers), '--target=x86_64-apple-macos11', '-nostdinc', '-std=gnu11',
             '-DPRIVATE', '-D__LIBC__', '-D__DARWIN_UNIX03=1', '-D__DARWIN_64_BIT_INO_T=1',
             '-D__DARWIN_NON_CANCELABLE=1', '-D__DARWIN_VERS_1050=1', '-D_FORTIFY_SOURCE=0',
             '-D__PTHREAD_BUILDING_PTHREAD__=1', '-D__PTHREAD_EXPOSE_INTERNALS__', '-D__POSIX_LIB__',
             '-Wno-expansion-to-defined', '-Wno-macro-redefined', '-Wno-nullability-completeness',
             '-I' + str(LIBPTHREAD / 'src'), '-I' + str(LIBPTHREAD / 'include'), '-I' + str(SDK_INCLUDE),
             '-I' + str(HEADER_TREE / 'src/external/xnu'), '-isystem', '/usr/lib/llvm-19/lib/clang/19/include',
             '-I' + str(LIBPTHREAD / 'src/resolver'), '-fstack-protector-strong']
    sources = ['pthread_atfork.c', 'pthread.c', 'pthread_cond.c', 'pthread_cwd.c', 'pthread_dependency.c',
               'pthread_mutex.c', 'pthread_rwlock.c', 'pthread_tsd.c', 'pthread_cancelable.c', 'qos.c',
               'resolver/resolver.c', 'pthread_asm.S', 'variants/pthread_cancelable_cancel.c']
    aliases = {'pthread.c': ['PTHREAD_CANCEL', 'PTHREAD_SETCANCELSTATE', 'PTHREAD_SETCANCELTYPE', 'PTHREAD_SIGMASK', 'PTHREAD_TESTCANCEL'],
               'pthread_cancelable.c': ['PTHREAD_COND_TIMEDWAIT', 'PTHREAD_COND_WAIT', 'PTHREAD_JOIN', 'SIGWAIT'],
               'pthread_cond.c': ['PTHREAD_COND_TIMEDWAIT', 'PTHREAD_COND_INIT', 'PTHREAD_COND_WAIT'],
               'pthread_rwlock.c': ['PTHREAD_RWLOCK_INIT', 'PTHREAD_RWLOCK_RDLOCK', 'PTHREAD_RWLOCK_WRLOCK', 'PTHREAD_RWLOCK_TRYRDLOCK',
                                    'PTHREAD_RWLOCK_TRYWRLOCK', 'PTHREAD_RWLOCK_UNLOCK', 'PTHREAD_RWLOCK_DESTROY']}
    objects = []
    for name in sources:
        source = patched if name == 'pthread.c' else LIBPTHREAD / 'src' / name
        obj = work / (name.replace('/', '_').rsplit('.', 1)[0] + '.o')
        rec.compile(['clang-19', *flags, *['-DLIBC_ALIAS_' + a for a in aliases.get(name, [])], '-c', source,
                     '-o', obj], 'pthread-' + obj.stem)
        objects.append(obj)
    # Exports: every export of the stock library plus the one helper.
    trie = subprocess.check_output(['llvm-objdump-19', '--macho', '--exports-trie',
                                    str(ctx['system'] / 'usr/lib/system/libsystem_pthread.dylib')], text=True)
    import re
    names = sorted(set(re.findall(r'^0x[0-9A-Fa-f]+\s+(\S+)', trie, re.M)) | {'_xsim_pthread_workloop_outside_qos'})
    (work / 'exports.list').write_text(''.join(n + '\n' for n in names))
    system = ctx['system']
    (work / 'link').mkdir()
    linked = work / 'link/libsystem_pthread.dylib'  # recorded output name (enters LC_UUID)
    rec.run(['ld64.lld', '-dylib', '-arch', 'x86_64', '-platform_version', 'macos', '11.0', '11.0',
             '-install_name', '/usr/lib/system/libsystem_pthread.dylib', '-current_version', '0.0',
             '-compatibility_version', '1.0', '-L' + str(system / 'usr/lib/system'), '-L' + str(system / 'usr/lib'),
             *objects, '-lsystem_kernel', '-ldyld', '-lsystem_c', '-lsystem_platform',
             '-exported_symbols_list', work / 'exports.list', '-headerpad', '0x400', '-o', linked], 'pthread-link')
    redirects = {'__pthread_workqueue_supported': '_xsim_pthread_workqueue_supported',
                 '_pthread_workqueue_setup': '_xsim_pthread_workqueue_setup',
                 '__pthread_workqueue_addthreads': '_xsim_pthread_workqueue_addthreads',
                 '__pthread_workqueue_set_event_manager_priority': '_xsim_pthread_workqueue_set_event_manager_priority'}
    patch(linked, out / 'libsystem_pthread.dylib', redirects=redirects)
    return note


def build_host_launchd(out, ctx, rec, migcom):
    """tools/build_host_launchd.py as of c86d7cd4 (importance-watch gate only;
    HEAD also removes the Darwin PID ceiling, which the provider does not have)."""
    from tools.build_host_launchd import CORE_SHA
    provenance = json.loads(STAGE_INPUTS['launchd_provenance'][0].read_text())
    work = out / 'work/host-launchd'
    source = work / 'source'
    source.mkdir(parents=True)
    git_archive(VIBEDARLING, DARLING_PIN, ['src/launchd'], source)
    tree = source / 'src/launchd'
    core = tree / 'src/core.c'
    if sha(core) != CORE_SHA:
        raise ValueError('pinned Darling core source mismatch')
    text = core.read_text()
    start = text.index('\tmach_port_array_t sports = NULL;')
    end = text.index('\n#if TARGET_OS_EMBEDDED', start)
    text = text[:start] + ('/* This host backend has no importance-watch implementation.\n'
        ' * Gate construction before acquiring optional watch rights.\n'
        ' * Listener/context RPCs elsewhere retain their real behavior. */\n'
        'kern_return_t kr;\n#if XSIM_HOST_HAS_IMPORTANCE_WATCH\n') + text[start:end] + '\n#endif\n' + text[end:]
    text = text.replace('kern_return_t kr = vproc_mig_get_listener_port_rights', 'kr = vproc_mig_get_listener_port_rights')
    core.write_text(text)
    if sha(core) != provenance['patched_core_sha256']:
        raise ValueError('edited core.c differs from the provider build')
    # Every recorded input outside the October build folder must be unchanged.
    v21 = str(STAGE_INPUTS['launchd_provenance'][0].parent)
    darling_root = str(ROOT / '.cache/darling-root/usr/libexec/darling') + '/'
    for path, digest in provenance['build_inputs'].items():
        if path.startswith(v21) or path.endswith('/migcom'):
            continue
        actual = ctx['system'] / path[len(darling_root):] if path.startswith(darling_root) else Path(path)
        if sha(actual) != digest:
            raise ValueError('host launchd input changed: ' + path)
    # Upstream dependency archives at their pins (downloaded once in October).
    deps_in = STAGE_INPUTS['launchd_dependencies'][0]
    deps = work / 'dependencies'
    deps.mkdir()
    for name, digest in provenance['dependency_archives'].items():
        if sha(deps_in / name) != digest:
            raise ValueError('dependency archive changed: ' + name)
        with tarfile.open(deps_in / name) as archive:
            archive.extractall(deps, filter='data')
    pins = provenance['dependency_pins']
    malloc = 'darling-libmalloc-' + pins['libmalloc']
    for entry in json.loads((deps_in / 'libmalloc-tree.json').read_text())['tree']:
        if entry['type'] != 'blob' or not entry['path'].startswith('include/'):
            continue
        blob = (deps_in / malloc / entry['path']).read_bytes()
        if hashlib.sha1(b'blob %d\0' % len(blob) + blob).hexdigest() != entry['sha']:
            raise ValueError('pinned malloc header blob mismatch')
        target = deps / malloc / entry['path']
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blob)
    sdk = VIBEDARLING / 'Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk'
    includes = []
    for name, pin in pins.items():
        includes += ['-isystem', str(deps / ('darling-%s-%s' % (name, pin)) / {
            'libdispatch': '', 'bsm': 'openbsm', 'Libinfo': 'lookup.subproj',
            'syslog': 'libsystem_asl.tproj/include', 'libplatform': 'private'}.get(name, 'include'))]
    includes += ['-isystem', str(deps / ('darling-libpthread-' + pins['libpthread']) / 'include/pthread')]
    includes += ['-isystem', str(deps / ('darling-Libc-' + pins['Libc']))]
    includes += ['-isystem', str(deps / ('darling-Libinfo-' + pins['Libinfo']) / 'gen.subproj'),
                 '-isystem', str(deps / ('darling-libplatform-' + pins['libplatform']) / 'include')]
    generated = work / 'generated'
    generated.mkdir()
    flags = ['--target=x86_64-apple-macos10.10', '-nostdinc', '-isystem', str(sdk / 'usr/include'),
             '-isystem', subprocess.check_output(['clang-19', '-print-resource-dir'], text=True).strip() + '/include',
             *includes, '-I' + str(VIBEDARLING / 'framework-include'), '-I' + str(VIBEDARLING / 'framework-private-include'),
             '-I' + str(tree / 'src'), '-I' + str(tree / 'liblaunch'), '-I' + str(generated),
             '-DPRIVATE', '-DDARLING', '-Dxpc_domain_server=job_server', '-DXSIM_HOST_HAS_IMPORTANCE_WATCH=0']
    for name in ['job', 'helper', 'internal', 'job_forward', 'job_reply', 'mach_exc', 'notify']:
        definition = tree / 'src' / (name + '.defs')
        if not definition.exists():
            definition = sdk / 'usr/include/mach' / (name + '.defs')
        with (generated / (name + '.i')).open('wb') as output:
            rec.run(['clang-19', *flags, '-E', '-x', 'c', '-D__MIG__', definition], 'launchd-mig-cpp-' + name,
                    stdout=output, stderr=subprocess.PIPE)
        with (generated / (name + '.i')).open('rb') as input_file:
            rec.run([migcom, '-header', generated / (name + '.h'), '-sheader', generated / (name + 'Server.h'),
                     '-user', generated / (name + 'User.c'), '-server', generated / (name + 'Server.c')],
                    'launchd-migcom-' + name, stdin=input_file, cwd=generated)
    inputs = [tree / 'src' / (n + '.c') for n in ['core', 'ipc', 'kill2', 'ktrace', 'launchd', 'log', 'runtime']]
    inputs += [generated / (n + '.c') for n in ['jobServer', 'helperUser', 'internalServer', 'internalUser',
                                                'notifyServer', 'job_forwardUser', 'job_replyUser', 'mach_excServer']]
    objects = []
    for path in inputs:
        obj = work / (path.stem + '.o')
        objects.append(obj)
        rec.run(['clang-19', *flags, '-fblocks', '-fno-stack-protector', '-O0', '-w', '-include',
                 sdk / 'usr/include/sys/fileport.h', '-MD', '-MF', str(obj) + '.d', '-c', path, '-o', obj],
                'launchd-' + path.stem, depfile=str(obj) + '.d')
    rec.run(['ld64.lld', '-arch', 'x86_64', '-platform_version', 'macos', '10.10', '10.10',
             '-syslibroot', ctx['system'], '-o', out / 'host-launchd', *objects, '-lSystem', '-lbsm'], 'launchd-link')


def build_mldr(out, ctx, rec):
    """tools/build_native_mldr.py --static --commit-main-image with the v59
    protocol, as built for c14abf16; same container paths, no network."""
    stage = DATA / 'native-csops-status-v59-protocol-r1'
    dest = out / 'work/mldr'
    dest.mkdir(parents=True)
    generated = dest / 'source'
    shutil.copytree(MLDR_SOURCE / 'src/startup/mldr', generated, symlinks=True)
    if subprocess.check_output(['git', '-C', str(MLDR_SOURCE), 'rev-parse', 'HEAD'], text=True).strip() != DARLING_PIN:
        raise ValueError('unexpected Darling loader source revision')
    if subprocess.check_output(['git', '-C', str(MLDR_SOURCE), 'diff', 'HEAD', '--', 'src/startup/mldr',
                                'src/startup/rtsig.c'], text=True):
        raise ValueError('loader source contains unrecorded edits')
    for link in list((generated / 'include').rglob('*')):
        if not link.is_symlink():
            continue
        original = MLDR_SOURCE / 'src/startup/mldr/include' / link.relative_to(generated / 'include')
        target = HEADER_TREE / original.resolve().relative_to(MLDR_SOURCE)
        link.unlink()
        if target.is_dir():
            shutil.copytree(target, link, ignore_dangling_symlinks=True)
        else:
            shutil.copyfile(target, link)
    for patch in ('mldr-thread-lifecycle.patch', 'mldr-ui-spawn-state-v31.patch',
                  'mldr-main-image-descriptor.patch', 'mldr-main-image-commit.patch'):
        rec.run(['patch', '--batch', '--fuzz=0', '-p4', '-d', generated, '-i', ctx['src'] / 'native' / patch], 'mldr-' + patch)
    shutil.copyfile(ctx['src'] / 'native/main_image_descriptor.h', generated / 'main_image_descriptor.h')
    shutil.copyfile(ctx['src'] / 'native/startup_commit.h', generated / 'startup_commit.h')
    mounts = ['--mount', 'type=bind,source=%s,target=/workspace,readonly' % ROOT,
              '--mount', 'type=bind,source=%s,target=/build' % dest]
    for path in (MLDR_SOURCE, VIBEDARLING, stage, DATA / 'native-server-build', DATA / 'native-server-sources',
                 DATA / 'native-proc-credentials-initialized-server-build'):
        mounts += ['--mount', 'type=bind,source=%s,target=%s,readonly' % (path, path)]
    base = ['docker', 'run', '--rm', '--network', 'none', '--user', '%d:%d' % (os.getuid(), os.getgid()),
            *mounts, BUILDER_IMAGE]
    ws = '/workspace/.cache/large/'
    includes = ['-I' + ws + stage.name + '/server/include', '-I' + ws + stage.name + '/include',
                '-I/build/source/include',
                '-I/workspace/.cache/evidence/workqueue-source/header-tree/src/external/xnu/EXTERNAL_HEADERS',
                '-I' + ws + 'native-server-build/server/include',
                '-I' + ws + 'native-server-sources/darlingserver/include',
                '-I/build', '-I' + ws + 'native-proc-credentials-initialized-server-build/include']
    flags = ['clang-18', '-g', '-O0', '-D_GNU_SOURCE', '-MMD', '-DINSTALL_PREFIX="/usr"', *includes, '-pthread']
    rec.run(base + ['clang-18', str(MLDR_SOURCE / 'src/startup/rtsig.c'), '-o', '/build/rtsig'], 'mldr-rtsig')
    rec.run(base + ['/build/rtsig', '/build/rtsig.h'], 'mldr-rtsig-h')
    rec.run(base + flags + ['-include', '/build/source/resources/dserver-rpc-defs.h', '-c',
                            ws + stage.name + '/server/src/rpc.c', '-o', '/build/rpc.o'], 'mldr-rpc')
    names = ['mldr', 'commpage', 'elfcalls/elfcalls', 'elfcalls/threads']
    for name in names:
        rec.run(base + flags + ['-c', '/build/source/' + name + '.c', '-o', '/build/' + name.replace('/', '_') + '.o'],
                'mldr-' + name.replace('/', '_'))
    rec.run(base + ['clang-18', '-static', '-g', '-pthread', *['/build/' + n.replace('/', '_') + '.o' for n in names],
                    '/build/rpc.o', '-lrt', '-ldl', '-lm', '-o', '/build/mldr'], 'mldr-link')
    shutil.copyfile(dest / 'mldr', out / 'mldr')
    return dest


# The 12 recorded edit steps from the stock file to provider b6c033f7, with the
# input and output SHA-256 each stage recorded (see
# .cache/evidence/clean-build/20261112-clients-r1/libsystem_kernel-chain.md).
KERNEL_STEPS = (
    ('01-adapter-reexport', 'native-credential-corrections-20261023-sol-r1/kernel-r4',
     '2e237e1b52b48f626ef50029af1a18aaed9dd72c0d2dbd841e6e996b91748f11',  # x86_64 slice of the stock file
     '276cff0b77a404baab222659e9c2f9b48e580c97544c0fd3240f59abc54cc52d'),
    ('02-fcntl-protection', 'native-fcntl-protectionclass-20261024-sol-r2',
     '276cff0b77a404baab222659e9c2f9b48e580c97544c0fd3240f59abc54cc52d',
     '98906c79be0171ba5c5f10ed5462ec9083edc0c75898cd311e0d5fb364cc1d69'),
    ('03-fcntl-ofd', 'bootstrap-sqlite-delete-20261025-r40',
     '98906c79be0171ba5c5f10ed5462ec9083edc0c75898cd311e0d5fb364cc1d69',
     '8a2a96f9533d19acc1c1d907ee463585d0a916fc8280d8ee4bbf948268bb69a0'),
    ('04-proc-terminate', 'native-proc-terminate-20261025-r1',
     '8a2a96f9533d19acc1c1d907ee463585d0a916fc8280d8ee4bbf948268bb69a0',
     'c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61'),
    ('05-renameatx-488', 'native-store-replace-v87',
     'c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61',
     '46f6160404cf871e976b520e00ff854059785526e8aba507e7b5f32dcc0a0b83'),
    ('06-access-extended-284', 'native-access-extended-v88',
     '46f6160404cf871e976b520e00ff854059785526e8aba507e7b5f32dcc0a0b83',
     '9a1c51161cf92a0ff1a6aa5639c49862d3c4f8b81a3ce897a359ac6169595c5a'),
    ('07-listxattr', 'kernel-listxattr-path-20261107-r1',
     '9a1c51161cf92a0ff1a6aa5639c49862d3c4f8b81a3ce897a359ac6169595c5a',
     '85882aba9e592206de012c9466299e508d00411cae118e9954556bca11427d50'),
    ('08-setattrlist', 'kernel-setattrlist-einval-20261107-r1/provider-r2',
     '85882aba9e592206de012c9466299e508d00411cae118e9954556bca11427d50',
     '822e78a5a9a359fdc9f9651b2cd268d36ddf24cb4de8c631faed47cd21eb1813'),
    ('09-mincore', 'kernel-mincore-sqlite-20261108-r1/provider-final',
     '822e78a5a9a359fdc9f9651b2cd268d36ddf24cb4de8c631faed47cd21eb1813',
     'a56c7f72bc35b3450f6ed6e98930d584eb1307bee78a78dc9e5c4c574bb0b2bc'),
    ('10-mk-timer-trap95', 'kernel-mk-timer-arm-leeway-20261109-r1',
     'a56c7f72bc35b3450f6ed6e98930d584eb1307bee78a78dc9e5c4c574bb0b2bc',
     '635a2432a336446d7d8893e51e271fc99df88720b359c7901f9bfea54ab17617'),
    ('11-process-lifecycle', 'kernel-sigterm-dirty-control-20261110-r1',
     '635a2432a336446d7d8893e51e271fc99df88720b359c7901f9bfea54ab17617',
     '49329ed6b2c9f25b3f3bbeb492d61402b1bfeaa0cc719419ec0ca922a947d052'),
    ('12-remap', 'kernel-remap-fixed-overwrite-20261110-r1',
     '49329ed6b2c9f25b3f3bbeb492d61402b1bfeaa0cc719419ec0ca922a947d052',
     'b6c033f79998d5130e1ab4ccc449cab1592b37ffc89dfb9e05cee028e733e537'),
)


def proc_terminate_client(original, destination, build, source, rec):
    """Step 4, copied out of native-proc-terminate-20261025-r1/evidence/build-client.py
    (that script exists only in its stage folder): route proc_info call 7 to a
    freestanding payload in a new __XSIM_TERM segment; other calls replay the
    original eight-byte prologue."""
    from xsim.macho import MachO
    data = Path(original).read_bytes()
    m = MachO(data)
    link = next(s for s in m.segments if s.name == '__LINKEDIT')
    entry, off = link.address, link.file_offset
    raw = m.symbols['_sys_proc_info']
    raw_off = m.file_offset(raw)
    if data[raw_off:raw_off + 8].hex() != '554889e54883ec50':
        raise ValueError('unexpected proc_info prologue')
    D = Path(build)
    D.mkdir(parents=True)
    (D / 'proc_info.c').write_bytes(Path(source).read_bytes())
    (D / 'payload.c').write_text('#pragma GCC visibility push(hidden)\n#include "proc_info.c"\n')
    (D / 'entry.S').write_text('.text\n.global xsim_proc_entry\nxsim_proc_entry:\ncmpl $7, %edi\njne original_route\n'
                               'subq $8,%rsp\ncall xsim_sys_proc_info\naddq $8,%rsp\n.global xsim_proc_result\n'
                               'xsim_proc_result:\nret\noriginal_route:\npushq %rbp\nmovq %rsp,%rbp\n'
                               'subq $0x50,%rsp\njmp original_continue\n')
    flags = ['-O2', '-std=c11', '-Wall', '-Wextra', '-Werror', '-fPIC', '-ffreestanding', '-fno-builtin',
             '-fno-stack-protector', '-fno-asynchronous-unwind-tables', '-fno-unwind-tables', '-mno-red-zone']
    rec.run(['cc', *flags, '-DXSIM_PROC_INFO_POINTER_DELTA=%dLL' % (raw - m.symbols['___linux_syscall']),
             '-c', D / 'payload.c', '-o', D / 'payload.o'], 'kernel-04-cc')
    rec.run(['cc', '-c', D / 'entry.S', '-o', D / 'entry.o'], 'kernel-04-as')
    names = ['__linux_syscall', 'getpid', 'mach_task_self_', 'mig_get_reply_port', 'mig_put_reply_port',
             'mig_dealloc_reply_port', 'mach_msg', 'mach_msg_destroy']
    script = ('SECTIONS { . = ' + str(entry) + '; .text : { ' + str(D / 'entry.o') + '(.text) *(.text*) } '
              '.rodata : { *(.rodata*) } /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) } }\n')
    script += '\n'.join(n + ' = ' + str(m.symbols['_' + n]) + ';' for n in names) + '\noriginal_continue = ' + str(raw + 8) + ';\n'
    (D / 'payload.ld').write_text(script)
    rec.run(['ld', '--no-undefined', '-nostdlib', '-T', D / 'payload.ld', '-e', 'xsim_proc_entry', '-o',
             D / 'payload.elf', D / 'entry.o', D / 'payload.o'], 'kernel-04-ld')
    rec.run(['objcopy', '-O', 'binary', D / 'payload.elf', D / 'payload.bin'], 'kernel-04-objcopy')
    payload = (D / 'payload.bin').read_bytes()
    if len(payload) >= 4096:
        raise ValueError('proc_info payload exceeds one page')
    output = bytearray(data)
    output[raw_off:raw_off + 8] = b'\xe9' + struct.pack('<i', entry - (raw + 5)) + b'\x90' * 3
    end = 32 + m.command_size
    if any(output[end:end + 72]) or end + 72 > 4096:
        raise ValueError('no load-command padding')
    lc = next(o for k, o, s in m.commands if k == 0x19 and output[o + 8:o + 24].rstrip(b'\0') == b'__LINKEDIT')
    if lc + 72 != end:
        raise ValueError('__LINKEDIT must be the last load command')
    for k, o, s in m.commands:
        for f in {0x80000022: (8, 16, 24, 32, 40), 0x22: (8, 16, 24, 32, 40), 0x2: (8, 16),
                  0xb: (32, 40, 48, 56, 64, 72), 0x1e: (8,), 0x26: (8,), 0x29: (8,)}.get(k, ()):
            v = struct.unpack_from('<I', output, o + f)[0]
            if v:
                if not off <= v < len(data):
                    raise ValueError('unexpected non-linkedit offset')
                struct.pack_into('<I', output, o + f, v + 4096)
    struct.pack_into('<Q', output, lc + 24, link.address + 4096)
    struct.pack_into('<Q', output, lc + 40, off + 4096)
    output[lc + 72:lc + 144] = output[lc:lc + 72]
    output[lc:lc + 72] = struct.pack('<II16s4Q4I', 0x19, 72, b'__XSIM_TERM', entry, 4096, off, 4096, 5, 5, 0, 0)
    struct.pack_into('<II', output, 16, m.command_count + 1, m.command_size + 72)
    output[off:off] = payload.ljust(4096, b'\0')
    MachO(bytes(output))
    Path(destination).write_bytes(output)


def build_libsystem_kernel(out, ctx, rec):
    """Replay the 12 recorded edit steps on the stock file. Each step gets its
    input path as an argument; every input and output hash is checked, and the
    first mismatch stops the chain. Returns (path or None, per-step records)."""
    from tools import (patch_darling_kernel, patch_fcntl_protection, patch_fcntl_ofd, build_store_replace_v87,
                       build_listxattr_path, build_setattrlist_metadata, build_mincore_provider,
                       build_mk_timer_leeway, build_proc_shutdown, build_vm_remap)
    from xsim.macho import MachO
    work = out / 'work/libsystem_kernel'
    work.mkdir(parents=True)
    stock = ctx['system'] / 'usr/lib/system/libsystem_kernel.dylib'
    records = []
    current = stock

    def run_step(index, fn):
        nonlocal current
        name, stage, want_in, want_out = KERNEL_STEPS[index]
        got_in = hashlib.sha256(MachO.open(current).data).hexdigest() if index == 0 else sha(current)
        destination = work / (name + '.dylib')
        record = dict(step=name, recorded_stage=str(DATA / stage), input_sha256=got_in,
                      recorded_input_sha256=want_in, recorded_output_sha256=want_out)
        records.append(record)
        if got_in != want_in:
            record['result'] = 'input differs from the recorded input'
            return False
        with quiet(rec.evidence, 'kernel-' + name):
            fn(current, destination, work / (name + '-build'))
        record['output_sha256'] = sha(destination)
        record['result'] = 'identical' if record['output_sha256'] == want_out else 'output differs'
        current = destination
        return record['result'] == 'identical'

    def bytes_step(delta):
        def fn(src, dst, build):
            dst.write_bytes(delta(src.read_bytes()))
        return fn

    def rename_step(number, target):
        def fn(src, dst, build):
            build.mkdir()
            shutil.copyfile(src, build / 'libsystem_kernel.dylib')  # the binder's pin: its own input
            build_store_replace_v87.bind_rename(src, dst, number=number, target=target, base=build)
        return fn

    def mincore(src, dst, build):
        data = src.read_bytes()
        image = MachO(data)
        m = build_mincore_provider
        if (image.symbols['_sys_mincore'] != m.START or image.symbols['_linux_syscall'] != 0x4df42
                or image.symbols['_errno_linux_to_bsd'] != 0x4a930):
            raise ValueError('mincore symbol mismatch')
        off = image.file_offset(m.START)
        if data[off:off + len(m.OLD)] != m.OLD:
            raise ValueError('mincore preimage mismatch')
        new = m.replacement()
        dst.write_bytes(data[:off] + new + data[off + len(new):])

    def mk_timer(src, dst, build):
        build.mkdir()
        (build / 'snapshot.json').write_text(json.dumps({'files': {'libsystem_kernel.dylib': sha(src)}}))
        saved = build_mk_timer_leeway.PARENT
        build_mk_timer_leeway.PARENT = build  # the binder's pin: its own input
        try:
            build_mk_timer_leeway.bind_client(src, dst)
        finally:
            build_mk_timer_leeway.PARENT = saved

    for module, label in ((patch_darling_kernel, 'kernel-01'), (patch_fcntl_protection, 'kernel-02'),
                          (patch_fcntl_ofd, 'kernel-03'), (build_mincore_provider, 'kernel-09')):
        with_shim(rec, module, label)
    steps = [
        lambda src, dst, build: patch_darling_kernel.patch(
            src, dst, True, True, True, True, True, True, True, True, True, True, False, True, True,
            True, True, True, with_thread_credentials=True),
        lambda src, dst, build: patch_fcntl_protection.patch(src, dst, build),
        lambda src, dst, build: patch_fcntl_ofd.patch(src, dst, build),
        lambda src, dst, build: proc_terminate_client(src, dst, build, ctx['src'] / 'native/proc_info.c', rec),
        rename_step(488, '_xsim_sys_renameatx_np'),
        rename_step(284, '_xsim_sys_access_extended'),
        bytes_step(build_listxattr_path.client_delta),
        bytes_step(build_setattrlist_metadata.client_delta),
        mincore,
        mk_timer,
        lambda src, dst, build: build_proc_shutdown.bind_client(src, dst),
        lambda src, dst, build: build_vm_remap.bind_client(src, dst),
    ]
    for index, fn in enumerate(steps):
        if not run_step(index, fn):
            (rec.evidence / 'libsystem_kernel-steps.json').write_text(json.dumps(records, indent=2) + '\n')
            return None, records
    shutil.copyfile(current, out / 'libsystem_kernel.dylib')
    (rec.evidence / 'libsystem_kernel-steps.json').write_text(json.dumps(records, indent=2) + '\n')
    return out / 'libsystem_kernel.dylib', records


# ----------------------------------------------------------------- driver

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--evidence', type=Path)
    parser.add_argument('--kqueue-stage', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.kqueue_stage:
        build_kqueue_stage(args.kqueue_stage)
        return
    if not args.output or not args.evidence:
        parser.error('--output and --evidence are required')
    out, evidence = args.output.resolve(), args.evidence.resolve()
    for path in (out, evidence):
        if path.exists():
            raise SystemExit('refusing to reuse ' + str(path))
    out.mkdir(parents=True)
    evidence.mkdir(parents=True)
    rec = Recorder(evidence)
    started = time.monotonic()
    ctx = prepare_inputs(out, rec)
    defines = image_defines(ctx['system'])
    notes = {}
    build_stock_edits(out, ctx, rec)
    notes['libsystem_pthread.dylib'] = build_pthread(out, ctx, rec)
    build_base(out, ctx, rec, defines)
    build_kernel(out, ctx, rec, defines)
    build_sim_kernel(out, ctx, rec)
    build_small(out, ctx, rec, defines)
    # MIG for host launchd: migcom from tools/build_clean_server.sh (fork tag).
    server = out / 'work/server-for-migcom'
    rec.run(['bash', ROOT / 'tools/build_clean_server.sh', FORK, FORK_TAG, server], 'clean-server')
    build_host_launchd(out, ctx, rec, server / 'build/bootstrap/migcom')
    build_mldr(out, ctx, rec)
    kernel, kernel_steps = build_libsystem_kernel(out, ctx, rec)
    elapsed = time.monotonic() - started

    handoff = json.loads((PROVIDER / 'handoff.json').read_text())
    reference = handoff['provider_sha256']
    results = {}
    for name in sorted(reference):
        if name == 'darlingserver':
            continue
        built = out / name
        results[name] = dict(built_sha256=sha(built) if built.exists() else None,
                             provider_sha256=reference[name])
        results[name]['identical'] = results[name]['built_sha256'] == reference[name]
        if name in notes:
            results[name]['note'] = notes[name]
    results['libsystem_kernel.dylib']['steps'] = kernel_steps
    if kernel is None:
        failed = kernel_steps[-1]
        results['libsystem_kernel.dylib']['note'] = ('not reproduced: step %s (%s): %s'
                                                     % (failed['step'], failed['recorded_stage'], failed['result']))
    dependencies = sorted(rec.dependencies)
    stage_paths = sorted({p for p in dependencies if p.startswith(str(DATA)) and not p.startswith(str(out))
                          and 'kernel-combined' not in p})
    tools = {name: subprocess.check_output([name, '--version'], text=True, stderr=subprocess.STDOUT).splitlines()[0]
             for name in ('clang-19', 'ld64.lld', 'cc', 'ld', 'objcopy', 'llvm-objcopy-19', 'bwrap')}
    receipt = dict(output=str(out), evidence=str(evidence), elapsed_seconds=round(elapsed, 1),
                   repo_head=ctx['head'], fork=str(FORK), fork_tag=FORK_TAG, fork_commit=ctx['fork_commit'],
                   provider=str(PROVIDER), provider_handoff_sha256=sha(PROVIDER / 'handoff.json'),
                   pinned_inputs=ctx['pins'], tools=tools,
                   builder_image_id=subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{.Id}}', BUILDER_IMAGE], text=True).strip(),
                   older_repo_revisions={'native/filesystem.c (libxsim_kernel_base)': FILESYSTEM_COMMIT,
                                         'native/proc_info.c (libxsim_kernel_base)': PROC_INFO_COMMIT},
                   results=results, compile_dependencies=len(dependencies),
                   dependencies_in_earlier_stage_folders=stage_paths,
                   commands_recorded=rec.count, live_run=False, installed=False,
                   apple_files_modified=False)
    (evidence / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    (evidence / 'dependencies.json').write_text(json.dumps(dependencies, indent=1) + '\n')
    (out / 'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    width = max(map(len, results))
    for name, r in results.items():
        print('%-*s %-9s %s' % (width, name, 'IDENTICAL' if r['identical'] else 'DIFFERENT',
                                 (r['built_sha256'] or '-')[:16]))
    print('elapsed %.1f s; receipt %s' % (elapsed, evidence / 'receipt.json'))


if __name__ == '__main__':
    main()
