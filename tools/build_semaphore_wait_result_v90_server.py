#!/usr/bin/env python3
"""Build only the semaphore wait-result correction over the v89 server lineage.

Uses the v83 CMake builder with the sealed v89 source/wrapper, preserving all
later server fixes and the complete numbered RPC protocol. The v90 patch makes
the wait-result conversion name an out-of-range value before its panic, ends a
released or terminating waiter's duct-taped wait with THREAD_INTERRUPTED per
XNU, and reports destroyed/timed-out duct-tape semaphore waits truthfully.
Never installs. All large outputs must be under the canonical cache root.
"""
import argparse
import json
from pathlib import Path
import subprocess
import tarfile

from tools import prepare_native_server as server
from tools.build_filesystem_identity import sha
from tools.build_startup_binding_v57 import hashes

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path('/mnt/DATA/xsim-linux-cache')
BASE = CACHE / 'native-sandbox-posix-shm-v89/snapshot'
BASE_PIN = '2a5d782f1945fe80ef9e73539ce1a7bb97255cc77c981b5f314b8b5d2c6881e3'
ARCHIVE_PIN = 'e54c065378ef922d2159d08bb133eecc256668a5acf4f9048f0e348e1188df46'
CHANGED = ['darlingserver/duct-tape/include/darlingserver/duct-tape.h',
           'darlingserver/duct-tape/include/darlingserver/duct-tape/types.h',
           'darlingserver/duct-tape/src/semaphore.c',
           'darlingserver/duct-tape/src/thread.c',
           'darlingserver/duct-tape/xnu/osfmk/kern/sync_sema.c',
           'darlingserver/src/thread.cpp']


def inventory(root):
    return {str(p.relative_to(root)): {'symlink': str(p.readlink())} if p.is_symlink()
            else {'sha256': sha(p)} for p in sorted(root.rglob('*'))
            if p.is_symlink() or p.is_file()}


def prepare(output, patch_name='darlingserver-semaphore-wait-result-v90.patch',
            label='semaphore_wait_result_v90', changed_expected=None):
    output = output.resolve()
    if not output.is_relative_to(CACHE) or output.exists():
        raise ValueError('Use a fresh output directory on DATA')
    if sha(BASE / 'snapshot.json') != BASE_PIN:
        raise ValueError('base snapshot changed')
    files = json.loads((BASE / 'snapshot.json').read_text())['files']
    for name in ('server-source.tar.gz', 'build-provenance.json', 'darlingserver'):
        if sha(BASE / name) != files[name]:
            raise ValueError('base payload changed: ' + name)
    if files['server-source.tar.gz'] != ARCHIVE_PIN:
        raise ValueError('source archive changed')
    output.mkdir(parents=True)
    with tarfile.open(BASE / 'server-source.tar.gz') as archive:
        # This SHA-pinned source archive contains upstream SDK-relative
        # symlinks outside the build tree; preserve them just as v83 does.
        for member in archive:
            if member.name.startswith('/') or '..' in Path(member.name).parts:
                raise ValueError('unsafe archive member')
        archive.extractall(output, filter='fully_trusted')
    source, wrapper = output / 'source', output / 'wrapper'
    before = inventory(source)
    wrapper_before = inventory(wrapper)
    patch = ROOT / 'native/patches' / patch_name
    subprocess.run(['patch', '--batch', '--fuzz=0', '--no-backup-if-mismatch', '-p1', '-d',
                    str(source / 'darlingserver'), '-i', str(patch)], check=True)
    after = inventory(source)
    changed = sorted(name for name in before if before[name] != after.get(name))
    expected = changed_expected if changed_expected is not None else CHANGED
    if set(before) != set(after) or changed != expected:
        raise ValueError('unexpected source delta: ' + repr(changed))
    manifest = json.loads((BASE / 'build-provenance.json').read_text())
    if manifest['binary_sha256'] != files['darlingserver']:
        raise ValueError('base server lineage mismatch')
    manifest['patches_sha256'][patch.name] = sha(patch)
    manifest.update(**{label + '_base_snapshot_sha256': BASE_PIN,
                       label + '_archive_sha256': ARCHIVE_PIN,
                       label + '_source_before': before,
                       label + '_source_after': after,
                       label + '_changed': changed})
    (output / 'inputs.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return source, wrapper, wrapper_before, manifest, label


def build(output, patch_name='darlingserver-semaphore-wait-result-v90.patch',
          label='semaphore_wait_result_v90', changed_expected=None):
    source, wrapper, wrapper_before, manifest, label = prepare(output, patch_name, label, changed_expected)
    server.ROOT = wrapper
    result = server.build(source, output / 'build', 'xsim-native-builder:24.04', 6,
                          manifest, startup_loader_sha256='c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',
                          main_verdict_header=True)
    if inventory(wrapper) != wrapper_before:
        raise ValueError('frozen build wrapper changed')
    prior = Path(manifest['binary']).parents[1]
    if hashes(output / 'build') != hashes(prior):
        raise ValueError('numbered RPC protocol changed')
    (output / 'protocol-equality.json').write_text(json.dumps(hashes(output / 'build'), indent=2) + '\n')
    print(json.dumps(dict(binary=result['binary'], sha256=result['binary_sha256'],
                          changed=manifest[label + '_changed'])))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--patch', default='darlingserver-semaphore-wait-result-v90.patch')
    parser.add_argument('--label', default='semaphore_wait_result_v90')
    a = parser.parse_args()
    build(a.output.resolve(), a.patch, a.label)
