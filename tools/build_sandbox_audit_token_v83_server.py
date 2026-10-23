#!/usr/bin/env python3
"""Build the v83 server: authenticated v82 plus the audit-token subject fix.

The v83 change is server-only: the Sandbox call-2 handler learns the
audit-token subject variant the original library marshals (subject-type word
0x40000000 and pidversion at +0x30), resolves the token against a registered
Process, and answers the truthful unconfined result for a NONE subject on
CoreFoundation's three measured operation shapes. Only
darlingserver/src/sandbox.cpp changes relative to the v82 source lineage.
Never installs.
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


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def build(output):
    output = output.resolve()
    if not output.is_relative_to(BASE) or output.exists():
        raise ValueError('Use a fresh output directory under .cache/large')
    v82 = BASE / 'native-sandbox-call12-v82-provider-r1'
    assert sha(v82 / 'snapshot.json') == '33e0b408f3913b9039f3de975f135e6c17d7aa1a0cd21898118041c510c0eefd'
    for rel, digest in json.loads((v82 / 'snapshot.json').read_text())['files'].items():
        assert sha(v82 / rel) == digest, rel
    v78 = BASE / 'native-sandbox-subject-v78-provider-r1/server-source-archive.json'
    archive = json.loads(v78.read_text())
    assert archive['sha256'] == sha(archive['archive']) == '09825b983a07f8ce6b3bbad74a46cdce92a643d3b4bae576a2ccda8a2247fe1e'
    source = output / 'source'
    source.mkdir(parents=True)
    subprocess.run(['tar', 'xzf', archive['archive'], '-C', str(source)], check=True)
    for rel, entry in archive['entries'].items():
        path = source / rel
        if 'sha256' in entry:
            assert sha(path) == entry['sha256'], rel
        elif 'symlink' in entry:
            assert path.is_symlink() and str(path.readlink()) == entry['symlink']
    patches = [ROOT / 'native/patches' / name for name in (
        'darlingserver-sandbox-call12-v79.patch',
        'darlingserver-memory-entry-data-v71.patch',
        'darlingserver-memory-entry-map-v74.patch',
        'darlingserver-sandbox-call12-v82-eacces.patch')]
    manifest = json.loads((v82 / 'build/build-provenance.json').read_text())
    for patch in patches:
        assert sha(patch) == manifest['patches_sha256'][patch.name], patch.name
        subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d',
                        str(source / 'darlingserver'), '-i', str(patch)], check=True)
    # The four base patches must reproduce the exact v82 source state that
    # built the frozen v82 server.
    v82_source = BASE / 'native-sandbox-call12-eacces-20261023-glm-r1/server-source/darlingserver'
    for path in (source / 'darlingserver').rglob('*'):
        if path.is_file() and not path.is_symlink():
            rel = path.relative_to(source / 'darlingserver')
            assert sha(path) == sha(v82_source / rel), rel
    v83 = ROOT / 'native/patches/darlingserver-sandbox-audit-token-v83.patch'
    subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d',
                    str(source / 'darlingserver'), '-i', str(v83)], check=True)
    changed = []
    for path in (source / 'darlingserver').rglob('*'):
        if path.is_file() and not path.is_symlink() and path.name != 'sources.json':
            rel = path.relative_to(source / 'darlingserver')
            if sha(path) != sha(v82_source / rel):
                changed.append(str(rel))
    assert sorted(changed) == ['src/sandbox.cpp'], changed
    manifest = {key: manifest[key] for key in (
        'darling_revision', 'repositories', 'support_sha256', 'patches_sha256')}
    manifest['patches_sha256'][v83.name] = sha(v83)
    manifest.update(base_v82_snapshot_sha256=sha(v82 / 'snapshot.json'),
                    authenticated_archive_sha256=archive['sha256'],
                    base_source_reproduced='the four v82 lineage patches reproduce the v82 round source tree byte-for-byte',
                    changed_v82_source_files=changed)
    (source / 'sources.json').write_text(json.dumps(manifest, indent=1) + '\n')
    protocol = BASE / 'native-runningboard-sync-ipc-v64-protocol-r1'
    abi = json.loads((protocol / 'protocol.json').read_text())['sha256']
    assert hashes(protocol) == abi
    result = server.build(source, output / 'build', 'xsim-native-builder:24.04', 6,
                          manifest, startup_loader_sha256='c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',
                          main_verdict_header=True)
    assert hashes(output / 'build') == abi
    print(json.dumps(dict(binary=result['binary'], binary_sha256=result['binary_sha256'],
                          changed_v82_source_files=changed), indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output)
