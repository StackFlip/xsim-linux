#!/usr/bin/env python3
"""Compose the qualified mapdb v2 observer onto the retained call-7 server.

Builds in a fresh DATA directory. Never installs, starts, or fetches anything.
"""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
DATA = Path('/mnt/DATA/xsim-linux-cache')
BASE = DATA / 'native-proc-terminate-20261025-r1'
QUALIFIED = DATA / 'native-mapdb-routing-contract-20261024-r2-provider'
SERVER = 'ab12ac1683a5bf566895ac7c7465e33df6606878cfc46ab4f767ae780e53cbbe'
CLIENT = 'c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61'
COMPOSITION = '90b810d9dabc0324cfeb452116c7dfbb20f937d6383fbf2ec9cdf142dd1db1b5'
V2 = '97454e10d7e006c9cd4c5573ca08806a4ac91416fbbae201466df4edecc9ed87'
DELTA = '7ed478469be17033ceb11f4c0011726b0a045e19b5252ab92724b4b5f020cb58'
PATCH = 'e55f089c4b29f96eed8a2574df01af714d4b778624f86a3ff68d7d9b4ee7f352'
WRAPPER = '1a1c64b5d2fa3362c2946a9736361434f68c4d98cfe99b89042635cf8ff37c5a'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(root):
    return {str(p.relative_to(root)): 'symlink:' + os.readlink(p)
            if p.is_symlink() else sha(p)
            for p in sorted(root.rglob('*')) if p.is_symlink() or p.is_file()}


def verify_snapshot(root, digest):
    assert sha(root / 'snapshot.json') == digest, root
    for name, expected in json.loads((root / 'snapshot.json').read_text())['files'].items():
        assert sha(root / name) == expected, name


def mig_code(path):
    """MIG emits a wall-clock comment; retain every other byte for comparison."""
    data = path.read_bytes()
    return re.sub(rb'(?m)^ \* stub generated [^\n]*\n', b'', data)


def compose(source, target, patch, expected):
    """Authenticate before copying and prove exact forward/reverse recovery."""
    assert inventory(source) == expected, 'base source differs'
    shutil.copytree(source, target, symlinks=True)
    command = ['patch', '--batch', '--fuzz=0', '--no-backup-if-mismatch',
               '-p1', '-d', str(target / 'darlingserver'), '-i', str(patch)]

    def apply(reverse=False):
        r = subprocess.run([*command, *(['--reverse'] if reverse else [])],
                           capture_output=True, text=True, check=True)
        print(r.stdout, end='')
        assert not r.stderr and 'offset' not in r.stdout and 'fuzz' not in r.stdout

    apply()
    after = inventory(target)
    changed = sorted(n for n in expected.keys() | after.keys()
                     if expected.get(n) != after.get(n))
    assert changed and all(n.startswith('darlingserver/') for n in changed)
    assert not any('/mach/' in n or 'thread.cpp' in n or 'kqchan.cpp' in n
                   or n.endswith('process.hpp') for n in changed), changed
    apply(True)
    assert inventory(target) == expected, 'reverse did not recover base'
    apply()
    assert inventory(target) == after
    assert inventory(source) == expected, 'base mutated'
    return after, changed


def build(output):
    sys.path.insert(0, str(ROOT))
    from tools import prepare_native_server as server
    from tools.build_startup_binding_v57 import hashes

    output = output.resolve()
    if not output.is_relative_to(DATA) or output.exists():
        raise ValueError('Use a fresh DATA output directory')
    verify_snapshot(BASE / 'composition-r2', COMPOSITION)
    verify_snapshot(QUALIFIED, V2)
    assert sha(BASE / 'build/server/darlingserver') == SERVER
    assert sha(BASE / 'client/libsystem_kernel.dylib') == CLIENT
    receipt = BASE / 'evidence/source-delta.json'
    assert sha(receipt) == DELTA
    before = json.loads(receipt.read_text())['candidate']
    wrapper = inventory(BASE / 'build-root')
    assert hashlib.sha256(json.dumps(wrapper, sort_keys=True).encode()).hexdigest() == WRAPPER
    patch = ROOT / 'native/patches/darlingserver-mapdb-routing-current.patch'
    assert sha(patch) == PATCH
    after, changed = compose(BASE / 'source', output / 'source', patch, before)
    shutil.copytree(BASE / 'build-root', output / 'build-root', symlinks=True)
    manifest = json.loads((BASE / 'build/build-provenance.json').read_text())
    manifest.update(diagnostic_only=True, diagnostic_kind='mapdb v2 on retained call7 base',
                    base_server_sha256=SERVER, paired_client_sha256=CLIENT,
                    base_composition_sha256=COMPOSITION, qualified_v2_snapshot_sha256=V2,
                    source_before_sha256=before, source_after_sha256=after,
                    diagnostic_changed_files=changed, current_patch_sha256=PATCH)
    server.ROOT = output / 'build-root'
    result = server.build(output / 'source', output / 'build',
                          'xsim-native-builder:24.04', 6, manifest,
                          startup_loader_sha256='c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',
                          main_verdict_header=True)
    assert result['builder_image_id'] == manifest['builder_image_id']
    assert result['builder_packages'] == manifest['builder_packages']
    assert inventory(output / 'build-root') == wrapper
    assert hashes(output / 'build') == hashes(BASE / 'build')
    # This MIG is outside hashes()'s three RPC products. It contains call 7.
    mig = 'server/duct-tape/xnu/osfmk/mach/mach_eventlink_server.c'
    assert mig_code(output / 'build' / mig) == mig_code(BASE / 'build' / mig)
    proof = dict(rpc=hashes(output / 'build'),
                 eventlink_mig_base_sha256=sha(BASE / 'build' / mig),
                 eventlink_mig_new_sha256=sha(output / 'build' / mig),
                 eventlink_mig_code_sha256=hashlib.sha256(mig_code(BASE / 'build' / mig)).hexdigest(),
                 eventlink_difference='only the generated wall-clock comment is excluded',
                 paired_client_sha256=CLIENT, wrapper_inventory=wrapper,
                 retained_fixes='signal counts, deque lock repair, call7; host timed OFD unchanged')
    (output / 'protocol-equality.json').write_text(json.dumps(proof, indent=2) + '\n')
    print(json.dumps(dict(binary=result['binary'], sha256=result['binary_sha256'],
                          changed=changed), indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    build(parser.parse_args().output)
