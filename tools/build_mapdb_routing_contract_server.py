#!/usr/bin/env python3
"""Build the v2 mapdb diagnostic from the immutable qualified r1 archive.

This command never installs or starts a server.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('/mnt/DATA/xsim-linux-cache')
RELEASE = BASE / 'native-mapdb-mach-correlation-20261024-r1-provider'
SNAPSHOT = 'a767534d2405695b37852c7ad09dac064123666d59ee1860298f528976ea0026'
SERVER = '46d17937e22152267a0676b9a71da68a396646bab441f667e9a9d6bf09218155'
sys.path.insert(0, str(ROOT))
from tools import prepare_native_server as server
from tools.build_startup_binding_v57 import hashes


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(root):
    return {str(p.relative_to(root)): sha(p) for p in sorted(root.rglob('*'))
            if p.is_file() and not p.is_symlink()}


def build(output):
    output = output.resolve()
    if not output.is_relative_to(BASE) or output.exists():
        raise ValueError('Use a fresh DATA output directory')
    assert sha(RELEASE / 'snapshot.json') == SNAPSHOT
    frozen = json.loads((RELEASE / 'snapshot.json').read_text())
    for rel, digest in frozen['files'].items():
        assert sha(RELEASE / rel) == digest, rel
    assert sha(RELEASE / 'darlingserver') == SERVER
    manifest = json.loads((RELEASE / 'build/build-provenance.json').read_text())
    image = 'xsim-native-builder:24.04'
    image_id = json.loads(subprocess.check_output(['docker', 'image', 'inspect', image]))[0]['Id']
    assert image_id == manifest['builder_image_id']
    for name, digest in manifest['wrapper_sha256'].items():
        assert sha(ROOT / 'native/darlingserver' / name) == digest, name
    for name, digest in manifest['wrapper_headers_sha256'].items():
        assert sha(ROOT / 'native' / name) == digest, name
    output.mkdir()
    with tarfile.open(RELEASE / 'qualified-source.tar') as archive:
        # These paths and link targets are authenticated by the frozen digest.
        archive.extractall(output, filter='fully_trusted')
    before = inventory(output / 'source')
    assert before == manifest['source_after_sha256']
    patch = ROOT / 'native/patches/darlingserver-mapdb-routing-contract-v2.patch'
    command = ['patch', '--batch', '--fuzz=0', '-p1', '-d',
               str(output / 'source/darlingserver'), '-i', str(patch)]
    def apply(reverse=False):
        run = subprocess.run([*command, *(['--reverse'] if reverse else [])],
                             check=True, capture_output=True, text=True)
        print(run.stdout, end='')
        assert not run.stderr and 'offset' not in run.stdout and 'fuzz' not in run.stdout
    apply()
    after = inventory(output / 'source')
    apply(reverse=True)
    assert inventory(output / 'source') == before
    apply()
    assert inventory(output / 'source') == after
    changed = sorted(p for p in before.keys() | after.keys() if before.get(p) != after.get(p))
    assert changed and all(p.startswith('darlingserver/') for p in changed)
    manifest.update(
        diagnostic_kind='bounded mapdb routing contract v2',
        diagnostic_only=True, base_server_sha256=SERVER,
        qualified_mapdb_r1_snapshot_sha256=SNAPSHOT,
        authenticated_archive_sha256=sha(RELEASE / 'qualified-source.tar'),
        source_before_sha256=before, source_after_sha256=after,
        routing_contract_changed_files=changed,
        routing_contract_inputs={str(p.relative_to(ROOT)): sha(p) for p in (patch, Path(__file__))})
    result = server.build(output / 'source', output / 'build',
                          image, 6, manifest,
                          startup_loader_sha256='c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',
                          main_verdict_header=True)
    assert result['builder_image_id'] == manifest['builder_image_id']
    assert result['builder_packages'] == manifest['builder_packages']
    abi = hashes(output / 'build')
    assert abi == json.loads((RELEASE / 'build/protocol-equality.json').read_text())
    (output / 'protocol-equality.json').write_text(json.dumps(abi, indent=2) + '\n')
    print(json.dumps(dict(binary=result['binary'], sha256=result['binary_sha256'],
                          changed=changed), indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output)
