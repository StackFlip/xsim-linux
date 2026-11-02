#!/usr/bin/env python3
"""Build only file-read-data over the currently installed server lineage.

Uses the v83 CMake builder with the sealed filesystem-identity source/wrapper,
preserving all later server fixes and the complete numbered RPC protocol.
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
BASE = CACHE / 'native-stat-family-device-v1/snapshot'
BASE_PIN = '66527e47a87c62b2dd9e9225daa41e5db7330862d6fb072a135c413aa220d9af'
ARCHIVE_PIN = '3ea686d1e2072aff16f918922d9b07fd6b4feba6a2ce112c3be28a10f8b92915'


def inventory(root):
    return {str(p.relative_to(root)): {'symlink': str(p.readlink())} if p.is_symlink()
            else {'sha256': sha(p)} for p in sorted(root.rglob('*'))
            if p.is_symlink() or p.is_file()}


def prepare(output):
    output = output.resolve()
    if not output.is_relative_to(CACHE) or output.exists():
        raise ValueError('Use a fresh output directory on DATA')
    if sha(BASE / 'snapshot.json') != BASE_PIN:
        raise ValueError('base snapshot changed')
    files = json.loads((BASE / 'snapshot.json').read_text())['files']
    for name in ('identity-server-source.tar.gz', 'identity-server-build.json', 'darlingserver'):
        if sha(BASE / name) != files[name]:
            raise ValueError('base payload changed: ' + name)
    if files['identity-server-source.tar.gz'] != ARCHIVE_PIN:
        raise ValueError('source archive changed')
    output.mkdir(parents=True)
    with tarfile.open(BASE / 'identity-server-source.tar.gz') as archive:
        # This SHA-pinned source archive contains upstream SDK-relative
        # symlinks outside the build tree; preserve them just as v83 does.
        for member in archive:
            if member.name.startswith('/') or '..' in Path(member.name).parts:
                raise ValueError('unsafe archive member')
        archive.extractall(output, filter='fully_trusted')
    source, wrapper = output / 'source', output / 'wrapper'
    before = inventory(source)
    wrapper_before = inventory(wrapper)
    patch = ROOT / 'native/patches/darlingserver-sandbox-file-read-v84.patch'
    subprocess.run(['patch', '--batch', '--fuzz=0', '--no-backup-if-mismatch', '-p1', '-d',
                    str(source / 'darlingserver'), '-i', str(patch)], check=True)
    after = inventory(source)
    changed = [name for name in before if before[name] != after.get(name)]
    if set(before) != set(after) or changed != ['darlingserver/src/sandbox.cpp']:
        raise ValueError('unexpected source delta: ' + repr(changed))
    manifest = json.loads((BASE / 'identity-server-build.json').read_text())
    if manifest['binary_sha256'] != files['darlingserver']:
        raise ValueError('base server lineage mismatch')
    manifest['patches_sha256'][patch.name] = sha(patch)
    manifest.update(file_read_v84_base_snapshot_sha256=BASE_PIN,
                    file_read_v84_archive_sha256=ARCHIVE_PIN,
                    file_read_v84_source_before=before,
                    file_read_v84_source_after=after,
                    file_read_v84_changed=changed)
    (output / 'inputs.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return source, wrapper, wrapper_before, manifest


def build(output):
    source, wrapper, wrapper_before, manifest = prepare(output)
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
                          changed=manifest['file_read_v84_changed'])))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output.resolve())
