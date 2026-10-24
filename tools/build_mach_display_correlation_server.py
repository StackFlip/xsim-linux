#!/usr/bin/env python3
"""Build only the bounded diagnostic over the retained f6a7f7d9 source.

Never installs. The source copy, protocol equality and changed file inventory
are recorded on DATA. The pinned source and existing provider files are read-only
inputs to this command.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = Path('/mnt/DATA/xsim-linux-cache')
PIN = BASE / 'native-sandbox-audit-token-check-20261024-sol-r2/server-final'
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
    coverage = json.loads((ROOT / '.cache/evidence/bootstrap-display-query-routing-20261024-r24/logger-coverage.json').read_text())
    for rel, item in coverage['source_files'].items():
        assert sha(PIN / 'source/darlingserver' / rel) == item['sha256'], rel
    manifest = json.loads((PIN / 'build/build-provenance.json').read_text())
    assert manifest['binary_sha256'] == sha(PIN / 'build/server/darlingserver') == 'f6a7f7d9a220e52e5dadd3044ddb7700d9039adffd0c7ebc13c5a3b07096de02'
    before = inventory(PIN / 'source')
    shutil.copytree(PIN / 'source', output / 'source', symlinks=True)
    source = output / 'source/darlingserver'
    patch = ROOT / 'native/patches/darlingserver-mach-display-correlation.patch'
    subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(source), '-i', str(patch)], check=True)
    for rel in ('src/xsim-mach-correlation.h', 'duct-tape/xnu/osfmk/ipc/xsim-mach-correlation.h'):
        shutil.copyfile(ROOT / 'native/xsim-mach-correlation.h', source / rel)
    shutil.copyfile(ROOT / 'native/mach-correlation-recorder.cpp', source / 'src/mach-correlation-recorder.cpp')
    after = inventory(output / 'source')
    changed = [rel for rel in before if before[rel] != after[rel]]
    assert sorted(changed) == sorted('darlingserver/' + rel for rel in (
        'src/logging.cpp', 'src/process.cpp', 'duct-tape/src/misc.c',
        'duct-tape/xnu/osfmk/ipc/ipc_kmsg.c', 'duct-tape/xnu/osfmk/ipc/ipc_mqueue.c',
        'duct-tape/xnu/osfmk/ipc/mach_msg.c')), changed
    manifest.update(diagnostic_only=True, base_server_sha256=manifest['binary_sha256'],
                    pinned_source=str(PIN / 'source'), source_before_sha256=before,
                    source_after_sha256=after, diagnostic_changed_files=changed,
                    diagnostic_inputs={str(p.relative_to(ROOT)): sha(p) for p in
                        (patch, ROOT / 'native/xsim-mach-correlation.h', ROOT / 'native/mach-correlation-recorder.cpp')})
    abi = hashes(PIN / 'build')
    result = server.build(output / 'source', output / 'build', 'xsim-native-builder:24.04', 6,
                          manifest, startup_loader_sha256='c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',
                          main_verdict_header=True)
    assert hashes(output / 'build') == abi
    assert inventory(PIN / 'source') == before
    (output / 'protocol-equality.json').write_text(json.dumps(abi, indent=2) + '\n')
    print(json.dumps({'binary':result['binary'], 'sha256':result['binary_sha256'], 'changed':changed}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output)
