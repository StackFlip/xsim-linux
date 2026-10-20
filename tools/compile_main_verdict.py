#!/usr/bin/env python3
"""Compile one approved frozen verifier record into evidence-only server inputs.

This grants no signing/platform flags. No runtime caller supplies a verdict.
"""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.run_simulator_bootstrap import verify_snapshot

APPROVED_SNAPSHOT = '360b2719a521275597abd6cf44ae30a553c8c121313cadf40829ce77634dcf36'
APPROVED_VERDICT = 'c9877c23ce2d88ec5fed75c0b3f892e5b095dcca85850ebfced83d02a600390b'
APPROVED_POLICY = '71dbe4d4a1327749342c6d898c61b02e2c5419e0c6ff074d2dd8d16df4430f79'
APPROVED_VALIDATOR = '75f2eb56f89cfce4291f8a2f035dd0d5b21e1e122d4444c998b59c32bbe2a2e9'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def record(snapshot):
    if digest(snapshot / 'snapshot.json') != APPROVED_SNAPSHOT:
        raise ValueError('Unapproved verifier capture')
    verify_snapshot(snapshot)
    verdict = snapshot / 'evidence/original-verdict-aux-r3.json'
    if digest(verdict) != APPROVED_VERDICT:
        raise ValueError('Unapproved or changed verdict')
    value = json.loads(verdict.read_text())
    policy_hash = hashlib.sha256(json.dumps(value['policy'], sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    if policy_hash != APPROVED_POLICY or value['policy_sha256'] != policy_hash:
        raise ValueError('Unapproved policy')
    if value['validator_sha256'] != APPROVED_VALIDATOR or digest(snapshot/'tools/validate_apple_software_signing.py') != APPROVED_VALIDATOR:
        raise ValueError('Unapproved validator')
    if value['verdict'] != 'ACCEPT' or value['classification'] != 'production_apple_software_signing' or value['runtime_status_granted'] is not False:
        raise ValueError('Verdict has no approved evidence-only classification')
    if value['policy']['runtime_status_authority'] is not False or value['toolchain']['verified'] is not True:
        raise ValueError('Missing frozen toolchain proof or unexpected authority')
    checks = value['checks']
    chain = checks['certificates']
    cms = checks['cms']
    if len(chain) != 3 or checks['official_root_pin'] != 'PASS' or checks['chain_predicates'] != 'PASS':
        raise ValueError('Missing approved production chain proof')
    if not all(c['constraints_verified'] and c['signature_verified'] and c['key_bits'] >= 2048 for c in chain):
        raise ValueError('Incomplete certificate proof')
    if '1.2.840.113635.100.6.22' not in chain[0]['extension_oids']:
        raise ValueError('Missing production marker')
    if not all(cms[k] is True for k in ['signature_math', 'authenticated_content_digest', 'signed_agility1', 'signed_agility2']):
        raise ValueError('Incomplete CMS binding')
    if cms['exact_primary_cd_sha256'] != checks['codedirectory']['sha256'] or not all(p['matched'] for p in checks['code_pages']):
        raise ValueError('Incomplete page/CodeDirectory binding')
    if not all(p['result'] in ['MATCH', 'ABSENT'] for p in checks['special_slots']):
        raise ValueError('Incomplete special-slot proof')
    # CodeSigning EKU is validated by the exact pinned validator/chain policy;
    # the immutable approved record and verifier source bind that predicate.
    image = value['inputs']
    selected = value['checks']['slice']
    return dict(imageHash=image['image_sha256'], sliceHash=selected['sha256'], verdictHash=APPROVED_VERDICT,
                policyHash=APPROVED_POLICY, validatorHash=APPROVED_VALIDATOR,
                fileSize=image['image_size'], offset=selected['offset'], size=selected['size'],
                toolchainHash=value['input_files']['toolchain_manifest']['sha256'])


def compile_record(snapshot, output):
    value = record(snapshot)
    fields = ['imageHash', 'sliceHash', 'verdictHash', 'policyHash', 'validatorHash']
    for name in fields + ['toolchainHash']:
        if len(value[name]) != 64 or any(c not in '0123456789abcdef' for c in value[name]):
            raise ValueError('Noncanonical digest')
    numbers = [value[name] for name in ['fileSize', 'offset', 'size']]
    if any(type(n) is not int or n <= 0 or n > 32*1024*1024 for n in numbers):
        raise ValueError('Unsupported approved image bounds')
    text = '/* Approved cryptographic proof input. Runtime policy is separate. */\n#include <production_apple_policy.hpp>\n'
    text += 'namespace Xsim { inline const ApprovedMainVerdict approvedStartupMain{\n'
    text += ',\n'.join('    '+json.dumps(value[name]) for name in fields)+',\n'
    text += '    '+', '.join(str(n) for n in numbers)+'\n};\n'
    text += 'inline const ApplePlatformProof approvedStartupPlatformProof{\n'
    text += '    AppleSignerClass::ProductionSoftwareSigning,\n'
    text += '    '+json.dumps('b0b1730ecbc7ff4505142c49f1295e6eda6bcaed7e2c68c5be91b5a11001f024')+',\n'
    text += '    '+json.dumps(value['policyHash'])+',\n    '+json.dumps(value['validatorHash'])+',\n'
    text += '    true, true, true, true, true\n}; }\n'
    if output.exists():
        if output.read_text() != text:
            raise ValueError('Refuse to overwrite different generated verdict')
    else:
        output.write_text(text)
    return dict(approved_verifier_snapshot_sha256=APPROVED_SNAPSHOT, record=value,
                header_sha256=digest(output), runtime_status_authority=False)
