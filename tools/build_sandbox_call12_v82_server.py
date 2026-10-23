#!/usr/bin/env python3
"""Build the v82 server: authenticated v80 plus the call-12 credential fix.

The v82 change is server-only: the parent-directory authorization in the
Sandbox call-12 path uses the operating (Linux thread) credential that
performs the file operations, read through the server's process identity,
instead of the Darwin subject credential (the measured EACCES correction).
Only darlingserver/src/sandbox.cpp changes relative to the v80 source
lineage, plus the repository header native/darlingserver/sandbox-call12.hpp
compiled in through the workspace mount. Never installs.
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
    v80 = BASE / 'native-integrated-v80-provider-r1'
    assert sha(v80 / 'snapshot.json') == 'ca313a28dab047842f209df6dd2d6a811c65e037d1ec3bc3b608b8c2c6e50ec2'
    for rel, digest in json.loads((v80 / 'snapshot.json').read_text())['files'].items():
        assert sha(v80 / rel) == digest, rel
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
    manifest = json.loads((v80 / 'build/build-provenance.json').read_text())
    manifest = {key: manifest[key] for key in (
        'darling_revision', 'repositories', 'support_sha256', 'patches_sha256')}
    for patch in patches:
        if patch != patches[-1]:
            assert sha(patch) == manifest['patches_sha256'][patch.name]
        subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d',
                        str(source / 'darlingserver'), '-i', str(patch)], check=True)
        manifest['patches_sha256'][patch.name] = sha(patch)
    # Compare every v80 source payload, allowing only this patch's file.
    prior = BASE / 'native-integrated-v80-20261023-glm-r3/server-source'
    changed = []
    for path in source.rglob('*'):
        if path.is_file() and not path.is_symlink() and path.name != 'sources.json':
            rel = path.relative_to(source)
            if sha(path) != sha(prior / rel):
                changed.append(str(rel))
    assert sorted(changed) == ['darlingserver/src/sandbox.cpp'], changed
    manifest.update(base_v80_snapshot_sha256=sha(v80 / 'snapshot.json'),
                    authenticated_archive_sha256=archive['sha256'],
                    changed_v80_source_files=changed)
    (source / 'sources.json').write_text(json.dumps(manifest, indent=1) + '\n')
    protocol = BASE / 'native-runningboard-sync-ipc-v64-protocol-r1'
    abi = json.loads((protocol / 'protocol.json').read_text())['sha256']
    assert hashes(protocol) == abi
    result = server.build(source, output / 'build', 'xsim-native-builder:24.04', 6,
                          manifest, startup_loader_sha256='c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',
                          main_verdict_header=True)
    assert hashes(output / 'build') == abi
    print(json.dumps(dict(binary=result['binary'], binary_sha256=result['binary_sha256'],
                          changed_v80_source_files=changed), indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output)
