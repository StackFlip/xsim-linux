#!/usr/bin/env python3
"""Prepare a pinned DIAGNOSTIC expected-image comparison, without runtime authority.

This reads the archived proof; it does not rerun cryptography or Apple's selector.
It never imports the production compiler or emits a platform proof.
"""
import argparse
import hashlib
import json
from pathlib import Path
import stat

SNAPSHOT = '98ea8269fbbcd6b7ecd48ab497f1746cd242c02adfc96ef3773eb78554179632'
VERDICT = 'dae32321afdfb845c17c8aac55b571f07cc4deb0e6138e28503d60edb8de08f3'
POLICY = '7d7e4c4950af227d2d9e5b7e43e7d16d6b94adde480cf2d423469f3a4e0995c0'
VALIDATOR = '16effeae79cd5e2e40cc2e40a87c7a7ebdbd66696037275459e188a8232dcaec'
TOOLCHAIN = '69d8458f78577f9c07d72ea2e12afc92f1708489395062cfd8f53a2ed7d605fc'
IMAGE = 'c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1'
SLICE = '8ff00c4781ee301b5cdc2ee604241815cdeb9f2ea960e6f7171e783a1e652b79'
ROOT = 'b0b1730ecbc7ff4505142c49f1295e6eda6bcaed7e2c68c5be91b5a11001f024'
ANCESTOR = '75f2eb56f89cfce4291f8a2f035dd0d5b21e1e122d4444c998b59c32bbe2a2e9'


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(path):
    return json.loads(path.read_text())


def verify_tree(base, files):
    """No symlinks, writable entries, omitted payloads or special files."""
    seen = set()
    for path in [base, *base.rglob('*')]:
        mode = path.lstat().st_mode
        require(not mode & 0o222, f'writable entry: {path}')
        require(stat.S_ISDIR(mode) or stat.S_ISREG(mode), f'nonregular entry: {path}')
        if stat.S_ISREG(mode):
            name = path.relative_to(base).as_posix()
            if name == 'snapshot.json':
                continue
            require(name in files, f'unlisted payload: {name}')
            require(digest(path) == files[name], f'payload mismatch: {name}')
            seen.add(name)
    require(seen == set(files), 'missing payloads')


def check_proof(value, manifest):
    require(value['verdict'] == 'ACCEPT' and value['classification'] == 'production_apple_software_signing', 'classification mismatch')
    require(value['runtime_status_granted'] is False and value['policy']['runtime_status_authority'] is False, 'runtime authority forbidden')
    policy_digest = hashlib.sha256(json.dumps(value['policy'], sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    require(value['policy_sha256'] == policy_digest == POLICY, 'policy mismatch')
    require(value['validator_sha256'] == VALIDATOR, 'validator mismatch')
    require(value['source_provenance']['ancestor_validator_sha256'] == ANCESTOR, 'ancestor mismatch')
    require(value['inputs']['image_sha256'] == IMAGE and value['inputs']['image_size'] == 117504, 'image mismatch')
    require(value['inputs']['root_der_sha256'] == ROOT, 'root mismatch')
    c = value['checks']
    require(c['slice'] == dict(cputype=16777223, cpusubtype=3, offset=16384, size=35456, sha256=SLICE), 'slice mismatch')
    require(c['official_root_pin'] == c['chain_predicates'] == 'PASS', 'chain proof missing')
    require(len(c['certificates']) == 3 and c['certificates'][-1]['der_sha256'] == ROOT, 'chain/root mismatch')
    for cert in c['certificates']:
        require(cert['constraints_verified'] is True and cert['signature_verified'] is True and cert['key_bits'] >= 2048, 'certificate proof missing')
        require(cert['temporal_validity_evaluated'] is False, 'unexpected temporal claim')
    require('1.2.840.113635.100.6.22' in c['certificates'][0]['extension_oids'], 'production marker missing')
    require(all(c['cms'][k] is True for k in ['signature_math', 'authenticated_content_digest', 'signed_agility1', 'signed_agility2']), 'CMS proof missing')
    require(c['cms']['exact_primary_cd_sha256'] == c['codedirectory']['sha256'], 'CMS/CD mismatch')
    require(len(c['code_pages']) == 5 and all(p['matched'] is True for p in c['code_pages']), 'page proof missing')
    require(len(c['special_slots']) == 7 and all(p['result'] in ('MATCH', 'ABSENT') for p in c['special_slots']), 'special-slot proof missing')
    metadata, = c['metadata_sources']
    require(metadata['sha256'] == metadata['expected_sha256'] == 'a9489938f2a232bb485ff1a4a3765b03158de4ddadd3e0c4ef0e976bc3802afe', 'metadata mismatch')
    require(metadata['cms_authenticated'] is True and metadata['code_page_hashes_verified'] is True and metadata['external_files_used'] is False, 'metadata association missing')
    require(value['representation']['kind'] == 'standalone-file' and value['representation']['runtime_selector_evaluated'] is False, 'unexpected representation claim')
    require(c['revocation']['state'] == 'UNKNOWN' and c['revocation']['network_performed'] is False, 'unexpected revocation claim')
    t = value['toolchain']
    require(t['verified'] is True and t['manifest_sha256'] == value['input_files']['toolchain_manifest']['sha256'] == TOOLCHAIN, 'toolchain proof missing')
    require(all(t[k] is True for k in ['environment_is_exact', 'no_bytecode_write', 'no_site', 'safe_path']), 'isolation proof missing')
    for key in ['executable', 'validator']:
        entry = t[key]
        require(manifest['files'].get(entry['relative_path']) == entry['sha256'], 'toolchain executable/validator mismatch')
    for collection in ['module_inputs']:
        for entry in t[collection].values():
            require(manifest['files'].get(entry['relative_path']) == entry['sha256'], 'toolchain module mismatch')
    for name, sha in t['mapped_files'].items():
        require(manifest['files'].get(name) == sha, 'toolchain mapped ELF mismatch')


def record(snapshot):
    require(digest(snapshot / 'snapshot.json') == SNAPSHOT, 'wrong artifact snapshot')
    s = read_json(snapshot / 'snapshot.json')
    require(s['runtime_status_authority'] is False and s['apple_runtime_selector_executed'] is False and s['apple_process_executed'] is False, 'unexpected artifact authority')
    verify_tree(snapshot, s['files'])
    inventory = read_json(snapshot / 'inventory.json')['payload_inventory']
    actual = {p.relative_to(snapshot).as_posix() for p in snapshot.rglob('*')} - {'snapshot.json', 'inventory.json'}
    require(actual == {i['path'] for i in inventory}, 'inventory mismatch')
    for item in inventory:
        p = snapshot / item['path']
        require(stat.S_IMODE(p.stat().st_mode) == int(item['mode'], 8), 'inventory mode mismatch')
        if item['kind'] == 'file':
            require(p.stat().st_size == item['size'] and s['files'][item['path']] == item['sha256'], 'inventory file mismatch')
    verdict_path = snapshot / 'qualification/runs/aux-lsd-v2.stdout'
    require(digest(verdict_path) == VERDICT, 'wrong verdict')
    tc = snapshot / 'qualification/toolchain-v2'
    require(digest(tc / 'snapshot.json') == TOOLCHAIN, 'wrong toolchain')
    manifest = read_json(tc / 'snapshot.json')
    verify_tree(tc, manifest['files'])
    require(digest(tc / 'tools/validate_apple_software_signing_v2.py') == VALIDATOR, 'wrong source')
    require(digest(snapshot / 'reference/AppleIncRootCertificate.cer') == ROOT, 'wrong root bytes')
    value = read_json(verdict_path)
    check_proof(value, manifest)
    run = read_json(snapshot / 'qualification/runs/aux-lsd-v2.json')
    require(run['exit_code'] == 0 and run['stdout_sha256'] == VERDICT and run['stderr_sha256'] == digest(snapshot / 'qualification/runs/aux-lsd-v2.stderr'), 'run proof mismatch')
    return dict(kind='DIAGNOSTIC expected-image comparison only', artifact_snapshot_sha256=SNAPSHOT,
                runtime_status_authority=False, runtime_status_granted=False,
                runtime_selector_executed=False, temporal_validity_evaluated=False, revocation='UNKNOWN',
                cryptography_reexecuted=False, toolchain_snapshot_sha256=TOOLCHAIN,
                ancestor_validator_sha256=ANCESTOR, root_der_sha256=ROOT,
                record=dict(imageHash=IMAGE, sliceHash=SLICE, verdictHash=VERDICT,
                            policyHash=POLICY, validatorHash=VALIDATOR,
                            fileSize=117504, offset=16384, size=35456),
                metadata_source=value['checks']['metadata_sources'][0],
                codedirectory=value['checks']['codedirectory'],
                source_proof='Exact pinned archived verdict and exhaustive read-only artifact hashes; no runtime approval inheritance')


def header(value):
    fields = ['imageHash', 'sliceHash', 'verdictHash', 'policyHash', 'validatorHash']
    r = value['record']
    return ('/* DIAGNOSTIC expected image only. No runtime status or platform authority.\n'
            ' * Runtime selector unexecuted; temporal validity unevaluated; revocation UNKNOWN.\n'
            ' * Artifact SHA256: ' + SNAPSHOT + '\n */\n'
            '#ifndef XSIM_DIAGNOSTIC_EXPECTED_MAIN_HPP\n#define XSIM_DIAGNOSTIC_EXPECTED_MAIN_HPP\n'
            '#include <main_image_join.hpp>\nnamespace Xsim {\n'
            'inline const ApprovedMainVerdict diagnosticExpectedMain{\n' +
            ',\n'.join('    ' + json.dumps(r[f]) for f in fields) + ',\n' +
            '    117504, 16384, 35456\n};\n}\n#endif\n')


def compile_record(snapshot, output):
    value = record(snapshot)
    outputs = {output / 'diagnostic-expected.hpp': header(value),
               output / 'diagnostic-expected.json': json.dumps(value, indent=2, sort_keys=True) + '\n'}
    # Check every existing destination before writing either file.
    for path, content in outputs.items():
        require(not path.is_symlink(), 'output symlink forbidden')
        require(not path.exists() or path.read_text() == content, 'refuse different existing output')
    output.mkdir(parents=True, exist_ok=True)
    for path, content in outputs.items():
        if not path.exists():
            with path.open('x') as destination:
                destination.write(content)
    return {path.name: digest(path) for path in outputs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    print(json.dumps(compile_record(args.snapshot, args.output), sort_keys=True))


if __name__ == '__main__':
    main()
