"""Rebuild the sealed v92 source with only installd load validation added."""
from pathlib import Path
import json
import shutil
import subprocess
from tools import prepare_native_server as server
from tools.build_filesystem_identity import sha, verify_snapshot
from tools.build_startup_binding_v57 import hashes
from tools.build_semaphore_wait_result_v90_server import inventory

ROOT = Path(__file__).resolve().parents[1]
CACHE = Path('/mnt/DATA/xsim-linux-cache')
BASE = CACHE / 'kernel-semaphore-recurrence-20261107-r1'
WORK = CACHE / 'kernel-installd-csidentity-20261107-r1'
PIN = '179b58138fd62d7dc000f2e77a798dd246d8ffd2041ca61b93f8dc303a1ed9b0'


def build():
    verify_snapshot(BASE / 'provider')
    assert sha(BASE / 'provider/snapshot.json') == PIN
    if WORK.exists():
        raise ValueError('fresh output required')
    WORK.mkdir()
    for directory in ('source', 'wrapper'):
        subprocess.run(['cp', '-a', '--reflink=auto', str(BASE / 'server' / directory), str(WORK / directory)], check=True)
    source, wrapper = WORK / 'source', WORK / 'wrapper'
    before = inventory(source)
    manifest = json.loads((BASE / 'provider/build-provenance.json').read_text())
    assert before == manifest['semaphore_entry_wait_v92_source_after']
    patch = ROOT / 'native/patches/darlingserver-installd-load-validity.patch'
    subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(source / 'darlingserver'), '-i', str(patch)], check=True)
    shutil.copy2(ROOT / 'native/installd_load_validity.hpp', wrapper / 'native/installd_load_validity.hpp')
    after = inventory(source)
    changed = sorted(k for k in before if before[k] != after[k])
    assert changed == ['darlingserver/internal-include/darlingserver/process.hpp', 'darlingserver/src/process.cpp']
    manifest = json.loads((BASE / 'provider/build-provenance.json').read_text())
    manifest.update(installd_base_snapshot_sha256=PIN, installd_source_before=before, installd_source_after=after,
                    installd_wrapper=inventory(wrapper))
    manifest['patches_sha256'][patch.name] = sha(patch)
    server.ROOT = wrapper
    result = server.build(source, WORK / 'build', 'xsim-native-builder:24.04', 6, manifest,
                          startup_loader_sha256='c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106', main_verdict_header=True)
    assert hashes(WORK / 'build') == hashes(BASE / 'server/build')
    (WORK / 'protocol-equality.json').write_text(json.dumps(hashes(WORK / 'build'), indent=2)+'\n')
    print(json.dumps({'binary': result['binary'], 'sha256': result['binary_sha256']}))


if __name__ == '__main__':
    build()


def freeze():
    """Keep all v92 runtime payloads except the rebuilt server byte-identical."""
    provider=WORK/'provider'
    if provider.exists():
        raise ValueError('fresh provider required')
    provider.mkdir()
    manifest=json.loads((BASE/'provider/snapshot.json').read_text())
    for name in manifest['files']:
        source=BASE/'provider'/name
        if name=='darlingserver':
            source=WORK/'build/server/darlingserver'
        elif name=='build-provenance.json':
            source=WORK/'build/build-provenance.json'
        shutil.copy2(source,provider/name)
    for source in [ROOT/'native/patches/darlingserver-installd-load-validity.patch',ROOT/'native/installd_load_validity.hpp',WORK/'protocol-equality.json']:
        target=provider/source.name
        if target.exists(): target.chmod(0o644)
        shutil.copy2(source,target)
    manifest.update(base_snapshot_sha256=PIN, runtime_changed=['darlingserver'])
    manifest['files']={p.name:sha(p) for p in sorted(provider.iterdir()) if p.is_file()}
    (provider/'snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for p in provider.iterdir():
        p.chmod(0o555 if p.name in ('darlingserver','mldr','dyld','host-launchd') else 0o444)
    verify_snapshot(provider)
    print(json.dumps({'snapshot':str(provider),'sha256':sha(provider/'snapshot.json')}))
