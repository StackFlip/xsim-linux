#!/usr/bin/env python3
"""Reconstruct authenticated f6 source and build a diagnostic-only semaphore record.

Never installs. All output must be fresh and under DATA. The original converter
returns and fatal abort remain unchanged; no RPC sources or generated ABI change.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = (ROOT / '.cache/large').resolve()
sys.path.insert(0, str(ROOT))
from tools import prepare_native_server as server
from tools.build_startup_binding_v57 import hashes

F6 = 'f6a7f7d9a220e52e5dadd3044ddb7700d9039adffd0c7ebc13c5a3b07096de02'
IMAGE = 'sha256:52b9db8af7d5cdfd3879068dea3c82756165ff69e8c32735a0b9e7c317933597'


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def build(output, prepare_only=False):
    output = output.resolve()
    if not output.is_relative_to(BASE) or output.exists():
        raise ValueError('Use a fresh output directory under .cache/large')
    release = BASE / 'native-sandbox-audit-token-v83-provider-r1'
    assert sha(release / 'snapshot.json') == 'f88a802dd622855dd64f9961194ef843c6daabc024de4843a8c39224dba22438'
    for name, digest in json.loads((release / 'snapshot.json').read_text())['files'].items():
        assert sha(release / name) == digest, name
    provenance = json.loads((release / 'build/build-provenance.json').read_text())
    assert provenance['binary_sha256'] == F6
    image = json.loads(subprocess.check_output(['docker', 'image', 'inspect', 'xsim-native-builder:24.04']))[0]
    assert image['Id'] == provenance['builder_image_id'] == IMAGE
    # Verify every wrapper input against the actual f6 build, not a nearby builder.
    for name, digest in provenance['wrapper_sha256'].items():
        assert sha(ROOT / 'native/darlingserver' / name) == digest, name
    for name, digest in provenance['wrapper_headers_sha256'].items():
        assert sha(ROOT / 'native' / name) == digest, name
    index = json.loads((BASE / 'native-sandbox-subject-v78-provider-r1/server-source-archive.json').read_text())
    assert sha(index['archive']) == index['sha256'] == provenance['authenticated_archive_sha256']
    source = output / 'source'
    source.mkdir(parents=True)
    subprocess.run(['tar', 'xzf', index['archive'], '-C', str(source)], check=True)
    for name, entry in index['entries'].items():
        path = source / name
        if 'sha256' in entry:
            assert sha(path) == entry['sha256'], name
        else:
            assert path.is_symlink() and str(path.readlink()) == entry['symlink'], name
    for name in ['darlingserver-sandbox-call12-v79.patch', 'darlingserver-memory-entry-data-v71.patch',
                 'darlingserver-memory-entry-map-v74.patch', 'darlingserver-sandbox-call12-v82-eacces.patch',
                 'darlingserver-sandbox-audit-token-v83.patch']:
        patch = ROOT / 'native/patches' / name
        assert sha(patch) == provenance['patches_sha256'][name], name
        subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(source / 'darlingserver'), '-i', str(patch)], check=True)
    original = BASE / 'native-sandbox-audit-token-check-20261024-sol-r2/server-final/source'
    baseline_files = {}
    for path in source.rglob('*'):
        if path.is_file() and not path.is_symlink() and path.name != 'sources.json':
            rel = path.relative_to(source)
            assert sha(path) == sha(original / rel), str(rel)
            baseline_files[str(rel)] = sha(path)
    patch = ROOT / 'native/patches/darlingserver-semaphore-panic-record.patch'
    fingerprint = hashlib.sha256(json.dumps(dict(source=baseline_files, patch_sha256=sha(patch),
        wrapper_sha256=provenance['wrapper_sha256'], builder_image_id=IMAGE), sort_keys=True).encode()).hexdigest()
    subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(source / 'darlingserver'), '-i', str(patch)], check=True)
    header = source / 'darlingserver/src/semaphore-panic-record.h'
    text = header.read_text()
    assert text.count('@XSIM_SEMAPHORE_BUILD@') == 1
    header.write_text(text.replace('@XSIM_SEMAPHORE_BUILD@', fingerprint))
    changed = []
    final_files = {}
    for path in source.rglob('*'):
        if path.is_file() and not path.is_symlink() and path.name != 'sources.json':
            rel = str(path.relative_to(source)); final_files[rel] = sha(path)
            if final_files[rel] != baseline_files.get(rel):
                changed.append(rel)
    assert sorted(changed) == ['darlingserver/duct-tape/xnu/osfmk/kern/sync_sema.c',
        'darlingserver/internal-include/darlingserver/thread.hpp', 'darlingserver/src/semaphore-panic-record.h',
        'darlingserver/src/thread.cpp'], changed
    manifest = {key: provenance[key] for key in ('darling_revision', 'repositories', 'support_sha256', 'patches_sha256')}
    manifest['patches_sha256'][patch.name] = sha(patch)
    manifest.update(authenticated_archive_sha256=index['sha256'], baseline_binary_sha256=F6,
        baseline_source_files=baseline_files, source_files=final_files, diagnostic_build_fingerprint=fingerprint,
        fingerprint_meaning='sha256 of reconstructed baseline source hashes, diagnostic patch, f6 wrapper and builder image; not binary SHA',
        changed_f6_source_files=changed, diagnostic_only=True)
    (source / 'sources.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (output / 'source-proof.json').write_text(json.dumps(manifest, indent=2) + '\n')
    protocol = BASE / 'native-runningboard-sync-ipc-v64-protocol-r1'
    abi = json.loads((protocol / 'protocol.json').read_text())['sha256']
    assert hashes(protocol) == abi
    if prepare_only:
        return manifest
    result = server.build(source, output / 'build', 'xsim-native-builder:24.04', 6, manifest,
        startup_loader_sha256='c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106', main_verdict_header=True)
    assert result['builder_image_id'] == IMAGE
    assert result['builder_packages'] == provenance['builder_packages']
    assert result['wrapper_sha256'] == provenance['wrapper_sha256']
    assert hashes(output / 'build') == abi
    (output / 'rpc-proof.json').write_text(json.dumps(dict(unchanged=True, generated=abi), indent=2) + '\n')
    print(json.dumps(dict(binary=result['binary'], binary_sha256=result['binary_sha256'],
        diagnostic_build_fingerprint=fingerprint, changed_f6_source_files=changed), indent=2))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    build(args.output, args.prepare_only)
