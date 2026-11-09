"""Host-only pending-call diagnostic build; never installs or launches a provider."""
from pathlib import Path
import json
import difflib
import os
import shutil
import subprocess
from tools.build_filesystem_identity import sha, verify_snapshot
from tools.build_semaphore_wait_result_v90_server import inventory
from tools.build_startup_binding_v57 import hashes
ROOT = Path(__file__).resolve().parents[1]
DATA = Path('/mnt/DATA/xsim-linux-cache')
BASE = DATA / 'kernel-springboard-csidentity-20261109-r1'
WORK = DATA / 'kernel-pending-call-overwrite-20261109-r1'
PIN = '0858ed08508e64339a0834091017e41b6de6a1fbdf3268e13e8ff371d3d672f8'


def build():
    parent = BASE / 'provider-final'
    verify_snapshot(parent)
    assert sha(parent / 'snapshot.json') == PIN
    before = inventory(BASE / 'source')
    manifest = json.loads((parent / 'build-provenance.json').read_text())
    assert before == manifest['springboard_source_after']
    WORK.mkdir(exist_ok=True)
    if not (WORK / 'source').exists():
        for name in ('source', 'wrapper'):
            subprocess.run(['cp', '-a', '--reflink=auto', str(BASE / name), str(WORK / name)], check=True)
        subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(WORK / 'source/darlingserver'),
                        '-i', str(ROOT / 'native/patches/darlingserver-pending-call-diagnostic.patch')], check=True)
    delta = ''
    for name in ('internal-include/darlingserver/call.hpp', 'src/thread.cpp'):
        delta += ''.join(difflib.unified_diff((BASE / 'source/darlingserver' / name).read_text().splitlines(True),
                                             (WORK / 'source/darlingserver' / name).read_text().splitlines(True),
                                             fromfile='a/' + name, tofile='b/' + name))
    assert delta == (ROOT / 'native/patches/darlingserver-pending-call-diagnostic.patch').read_text()
    after = inventory(WORK / 'source')
    assert {k for k in before if before[k] != after[k]} == {
        'darlingserver/src/thread.cpp', 'darlingserver/internal-include/darlingserver/call.hpp'}
    command = ['cmake', '-S', str(WORK / 'wrapper/native/darlingserver'), '-B', str(WORK / 'build'), '-G', 'Ninja',
               '-DCMAKE_BUILD_TYPE=Debug', '-DCMAKE_C_COMPILER=clang-18', '-DCMAKE_CXX_COMPILER=clang++-18',
               '-DDARLING_SERVER_SOURCE=' + str(WORK / 'source/darlingserver'),
               '-DBOOTSTRAP_CMDS_SOURCE=' + str(WORK / 'source/bootstrap_cmds'),
               '-DDARLING_SUPPORT_SOURCE=' + str(WORK / 'source/support'), '-DXSIM_DORMANT_SERVER_COMPONENTS=OFF',
               '-DXSIM_STARTUP_LOADER_SHA256=c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',
               '-DXSIM_MAIN_VERDICT_HEADER=' + str(WORK / 'source/main-verdict.hpp')]
    env = dict(os.environ, PATH=str(BASE / 'host-tools/usr/bin') + os.pathsep + os.environ['PATH'],
               BISON_PKGDATADIR=str(BASE / 'host-tools/usr/share/bison'))
    subprocess.run(command, check=True, env=env)
    subprocess.run(['cmake', '--build', str(WORK / 'build'), '--target', 'darlingserver', '--parallel', '4'], check=True, env=env)
    assert hashes(WORK / 'build') == hashes(BASE / 'build')
    manifest.update(binary=str(WORK / 'build/server/darlingserver'), binary_sha256=sha(WORK / 'build/server/darlingserver'),
                    pending_call_parent_sha256=PIN, pending_call_source_before=before, pending_call_source_after=after,
                    pending_call_configure=command, pending_call_patch_sha256=sha(ROOT / 'native/patches/darlingserver-pending-call-diagnostic.patch'),
                    builder_kind='host clang-18; no container')
    (WORK / 'build/build-provenance.json').write_text(json.dumps(manifest, indent=2) + '\n')


def freeze():
    parent = BASE / 'provider-final'
    verify_snapshot(parent)
    assert sha(parent / 'snapshot.json') == PIN
    provider = WORK / 'provider-final'
    provider.mkdir()
    for name in json.loads((parent / 'snapshot.json').read_text())['files']:
        src = WORK / 'build/server/darlingserver' if name == 'darlingserver' else WORK / 'build/build-provenance.json' if name == 'build-provenance.json' else parent / name
        target = provider / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, target)
    for src in (ROOT / 'native/patches/darlingserver-pending-call-diagnostic.patch', Path(__file__), ROOT / 'tests/test_pending_call_diagnostic.py'):
        shutil.copy2(src, provider / src.name)
    manifest = dict(parent_snapshot_sha256=PIN, runtime_changed=['darlingserver'], runtime_apple_files_modified=False,
                    verifier_canonical_path=str(BASE / 'toolchain'),
                    files={str(p.relative_to(provider)): sha(p) for p in sorted(provider.rglob('*')) if p.is_file()})
    (provider / 'snapshot.json').write_text(json.dumps(manifest, indent=2) + '\n')
    for p in [*provider.rglob('*'), provider]:
        p.chmod(p.stat().st_mode & ~0o222)
    verify_snapshot(provider)
    print(json.dumps(dict(snapshot=str(provider), sha256=sha(provider / 'snapshot.json'))))


if __name__ == '__main__':
    import sys
    (freeze if sys.argv[1:] == ['--freeze'] else build)()
