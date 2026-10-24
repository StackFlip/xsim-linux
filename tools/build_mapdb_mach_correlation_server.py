#!/usr/bin/env python3
"""Build a mapdb diagnostic from the qualified r3 source. Never installs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('/mnt/DATA/xsim-linux-cache')
PIN = BASE / 'native-mach-display-correlation-20261024-r3/server-final'
RELEASE = BASE / 'native-mach-display-correlation-20261024-r3-provider'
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
    assert sha(RELEASE / 'snapshot.json') == '53dd67f0334e5664c2ccbb07071ebb2cfcae18546c110f5e8c5191f45917b94b'
    frozen = json.loads((RELEASE / 'snapshot.json').read_text())
    for rel, digest in frozen['files'].items():
        assert sha(RELEASE / rel) == digest, rel
    manifest = json.loads((PIN / 'build/build-provenance.json').read_text())
    assert sha(PIN / 'build/server/darlingserver') == manifest['binary_sha256'] == '640cbab903f018bd26492c13f543d184fca0b4f48bc3f46cd716c9d3924877e2'
    before = inventory(PIN / 'source')
    assert before == manifest['source_after_sha256']
    for name, digest in manifest['wrapper_sha256'].items():
        assert sha(ROOT / 'native/darlingserver' / name) == digest, name
    shutil.copytree(PIN / 'source', output / 'source', symlinks=True)
    patch = ROOT / 'native/patches/darlingserver-mapdb-mach-correlation.patch'
    subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d',
                    str(output / 'source/darlingserver'), '-i', str(patch)], check=True)
    after = inventory(output / 'source')
    changed = sorted(rel for rel in before.keys() | after.keys()
                     if before.get(rel) != after.get(rel))
    assert changed and all(rel.startswith('darlingserver/') for rel in changed)
    manifest.update(
        diagnostic_only=True, diagnostic_kind='bounded mapdb transport recorder',
        base_server_sha256=manifest['binary_sha256'],
        qualified_r3_snapshot_sha256=sha(RELEASE / 'snapshot.json'),
        pinned_source=str(PIN / 'source'), source_before_sha256=before,
        source_after_sha256=after, diagnostic_changed_files=changed,
        mapdb_inputs={str(p.relative_to(ROOT)): sha(p) for p in (patch, Path(__file__))})
    result = server.build(output / 'source', output / 'build',
                          'xsim-native-builder:24.04', 6, manifest,
                          startup_loader_sha256='c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',
                          main_verdict_header=True)
    abi = hashes(PIN / 'build')
    assert hashes(output / 'build') == abi
    assert inventory(PIN / 'source') == before
    (output / 'protocol-equality.json').write_text(json.dumps(abi, indent=2) + '\n')
    print(json.dumps({'binary': result['binary'], 'sha256': result['binary_sha256'],
                      'changed': changed}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output)
