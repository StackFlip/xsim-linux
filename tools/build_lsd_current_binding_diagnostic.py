#!/usr/bin/env python3
"""Build a diagnostic-only lsd comparison from authenticated frozen source. Never installs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DATA = Path('/mnt/DATA/xsim-linux-cache')
sys.path.insert(0, str(ROOT))
from tools import prepare_native_server as server
from tools.build_startup_binding_v57 import hashes
from tools.run_simulator_bootstrap import verify_snapshot


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(root):
    return {str(p.relative_to(root)): sha(p) for p in sorted(root.rglob('*'))
            if p.is_file() and not p.is_symlink()}


def build(output, expected):
    output = output.resolve()
    if not output.is_relative_to(DATA) or output.exists():
        raise ValueError('Use fresh DATA output')
    v82 = DATA / 'native-sandbox-call12-v82-provider-r1'
    assert sha(v82 / 'snapshot.json') == '33e0b408f3913b9039f3de975f135e6c17d7aa1a0cd21898118041c510c0eefd'
    verify_snapshot(v82)
    archive_record = DATA / 'native-sandbox-subject-v78-provider-r1/server-source-archive.json'
    archive = json.loads(archive_record.read_text())
    assert sha(Path(archive['archive'])) == archive['sha256'] == '09825b983a07f8ce6b3bbad74a46cdce92a643d3b4bae576a2ccda8a2247fe1e'
    source = output / 'source'
    source.mkdir(parents=True)
    subprocess.run(['tar', 'xzf', archive['archive'], '-C', str(source)], check=True)
    for rel, entry in archive['entries'].items():
        path = source / rel
        if 'sha256' in entry:
            assert sha(path) == entry['sha256'], rel
        elif 'symlink' in entry:
            assert path.is_symlink() and str(path.readlink()) == entry['symlink'], rel
    manifest = json.loads((v82 / 'build/build-provenance.json').read_text())
    lineage = [ROOT / 'native/patches' / name for name in (
        'darlingserver-sandbox-call12-v79.patch', 'darlingserver-memory-entry-data-v71.patch',
        'darlingserver-memory-entry-map-v74.patch', 'darlingserver-sandbox-call12-v82-eacces.patch')]
    for patch in lineage:
        assert sha(patch) == manifest['patches_sha256'][patch.name], patch.name
        subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(source / 'darlingserver'), '-i', str(patch)], check=True)
    v83 = DATA / 'native-sandbox-audit-token-v83-provider-r1'
    verify_snapshot(v83)
    v83_manifest = json.loads((v83 / 'build/build-provenance.json').read_text())
    patch = ROOT / 'native/patches/darlingserver-sandbox-audit-token-v83.patch'
    assert sha(patch) == v83_manifest['patches_sha256'][patch.name]
    subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(source / 'darlingserver'), '-i', str(patch)], check=True)
    pinned = DATA / 'native-sandbox-audit-token-check-20261024-sol-r2/server-final'
    # Reconstructed source must reproduce the qualified v83 source, rather than
    # accepting an unversioned mutable directory as its provenance.
    before = inventory(source)
    for rel, digest in before.items():
        if rel.startswith(('darlingserver/', 'bootstrap_cmds/', 'support/')):
            assert sha(pinned / 'source' / rel) == digest, rel
    original_approval = (source / 'main-verdict.hpp').read_bytes()
    assert hashlib.sha256(original_approval).hexdigest() == 'e95f75ca2b5ce9ae773ea12480b31412ed69816b1124d139e0b23cf22081cc83'
    from tools.compile_main_verdict_v2 import compile_record
    # The new compiler generates only diagnosticExpectedMain. It never emits
    # approvedStartupMain, platform proof or production policy.
    compiled = compile_record(expected, source)
    (source / 'diagnostic-main-wrapper.hpp').write_text('#include \"main-verdict.hpp\"\n#include \"diagnostic-expected.hpp\"\n')
    diagnostic = ROOT / 'native/patches/darlingserver-lsd-current-binding-diagnostic.patch'
    subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(source / 'darlingserver'), '-i', str(diagnostic)], check=True)
    assert (source / 'main-verdict.hpp').read_bytes() == original_approval
    query_patch = ROOT / 'native/patches/darlingserver-lsd-current-query-diagnostic.patch'
    subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(source / 'darlingserver'), '-i', str(query_patch)], check=True)
    after = inventory(source)
    changed = sorted(p for p in before if before[p] != after[p])
    assert changed == ['darlingserver/src/process.cpp'], changed
    manifest = dict(v83_manifest, diagnostic_only=True,
                    base_v83_snapshot_sha256=sha(v83 / 'snapshot.json'),
                    source_archive_sha256=archive['sha256'],
                    reconstructed_base_source_sha256=before,
                    diagnostic_source_sha256=after,
                    diagnostic_patch_sha256=sha(diagnostic),
                    diagnostic_query_patch_sha256=sha(query_patch),
                    diagnostic_expected=compiled,
                    original_production_approval_sha256=hashlib.sha256(original_approval).hexdigest(),
                    runtime_status_authority=False)
    original_run = server.run
    build_commands = []
    def diagnostic_run(command, **kwargs):
        command = list(command)
        command = [('-DXSIM_MAIN_VERDICT_HEADER=/sources/diagnostic-main-wrapper.hpp'
                    if arg == '-DXSIM_MAIN_VERDICT_HEADER=/sources/main-verdict.hpp' else arg)
                   for arg in command]
        build_commands.append(command)
        return original_run(command, **kwargs)
    server.run = diagnostic_run
    result = server.build(source, output / 'build', 'xsim-native-builder:24.04', 6, manifest,
                          startup_loader_sha256='c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',
                          main_verdict_header=True)
    server.run = original_run
    (output / 'actual-build-commands.json').write_text(json.dumps(build_commands, indent=2) + '\n')
    assert hashes(output / 'build') == hashes(pinned / 'build')
    assert inventory(source) == after
    assert sha(query_patch) == manifest['diagnostic_query_patch_sha256']
    assert sha(diagnostic) == manifest['diagnostic_patch_sha256']
    assert (source / 'main-verdict.hpp').read_bytes() == original_approval
    (output / 'protocol-equality.json').write_text(json.dumps(hashes(output / 'build'), indent=2) + '\n')
    print(json.dumps({'binary': result['binary'], 'sha256': result['binary_sha256'],
                      'diagnostic_only': True, 'runtime_status_authority': False}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--verifier-snapshot', type=Path, required=True)
    args = parser.parse_args()
    build(args.output, args.verifier_snapshot)
