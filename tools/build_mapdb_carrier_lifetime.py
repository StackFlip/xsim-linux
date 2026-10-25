#!/usr/bin/env python3
"""Build bounded receive-carrier observation on the frozen r3 source; never install."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
DATA = Path('/mnt/DATA/xsim-linux-cache')
R3 = DATA / 'native-mapdb-receive-route-20261025-r3/provider'
SNAPSHOT = '47d95c8cf6634d464c14d063b9e5527be0e76d8038f8fdbd9716d3c9fee219ff'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(output):
    from tools.build_mapdb_routing_current import compose, inventory, mig_code, verify_snapshot
    from tools import prepare_native_server as server
    from tools.build_startup_binding_v57 import hashes
    output = output.resolve()
    if not output.is_relative_to(DATA) or output.exists():
        raise ValueError('Use a fresh output directory on DATA')
    verify_snapshot(R3, SNAPSHOT)
    manifest = json.loads((R3 / 'snapshot.json').read_text())['files']
    assert set(inventory(R3)) == set(manifest) | {'snapshot.json'}
    output.mkdir()
    for archive in ['qualified-source.tar', 'wrapper.tar']:
        with tarfile.open(R3 / archive) as source:
            for item in source:
                assert not item.name.startswith('/') and '..' not in Path(item.name).parts
            source.extractall(output / 'authenticated', filter='fully_trusted')
    before = inventory(output / 'authenticated/source')
    patch = ROOT / 'native/patches/darlingserver-mapdb-carrier-lifetime.patch'
    after, changed = compose(output / 'authenticated/source', output / 'source', patch, before)
    shutil.copytree(output / 'authenticated/build-root', output / 'build-root', symlinks=True)
    wrapper = inventory(output / 'build-root')
    provenance = json.loads((R3 / 'proof/build-provenance.json').read_text())
    provenance.update(diagnostic_only=True, diagnostic_kind='receive-carrier lifetime history',
                      r3_snapshot_sha256=SNAPSHOT, source_before_sha256=before,
                      source_after_sha256=after, diagnostic_changed_files=changed,
                      carrier_patch_sha256=sha(patch))
    server.ROOT = output / 'build-root'
    result = server.build(output / 'source', output / 'build', 'xsim-native-builder:24.04',
                          6, provenance,
                          startup_loader_sha256='c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',
                          main_verdict_header=True)
    assert result['builder_image_id'] == provenance['builder_image_id']
    assert result['builder_packages'] == provenance['builder_packages']
    assert inventory(output / 'build-root') == wrapper
    base = DATA / 'native-mapdb-receive-route-20261025-r3/current-build-r2/build'
    assert hashes(output / 'build') == hashes(base)
    mig = 'server/duct-tape/xnu/osfmk/mach/mach_eventlink_server.c'
    assert mig_code(output / 'build' / mig) == mig_code(base / mig)
    (output / 'protocol-equality.json').write_text(json.dumps(dict(
        rpc=hashes(output / 'build'), eventlink_code_sha256=hashlib.sha256(mig_code(base / mig)).hexdigest(),
        eventlink_base_sha256=sha(base / mig), eventlink_new_sha256=sha(output / 'build' / mig),
        paired_client_sha256=sha(R3 / 'production/libsystem_kernel.dylib'),
        retained='signal counts, deque repair, call7; client timed OFD unchanged',
        changed=changed), indent=2) + '\n')
    print(json.dumps(dict(binary=result['binary'], sha256=result['binary_sha256'], changed=changed)))


if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    build(parser.parse_args().output)
