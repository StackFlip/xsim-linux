"""Offline host build and freeze over saved-reply provider 816d6820."""
from pathlib import Path
import json
import shutil
import subprocess
import difflib
import os
from tools.build_filesystem_identity import sha, verify_snapshot
from tools.build_semaphore_wait_result_v90_server import inventory
from tools.build_startup_binding_v57 import hashes
ROOT = Path(__file__).resolve().parents[1]
DATA = Path('/mnt/DATA/xsim-linux-cache')
BASE = DATA / 'kernel-saved-reply-capture-20261108-r2'
WORK = DATA / 'kernel-springboard-csidentity-20261109-r1'
PIN = '816d6820f0f1cdc76155d3c4575973dab0c9caf16595fc82918039660afb7638'


def build():
    parent = BASE / 'provider-final'
    verify_snapshot(parent)
    assert sha(parent / 'snapshot.json') == PIN
    manifest = json.loads((parent / 'build-provenance.json').read_text())
    before = inventory(BASE / 'source')
    assert before == manifest['saved_reply_source_after']
    patch = ROOT / 'native/patches/darlingserver-springboard-load-validity.patch'
    if not (WORK / 'source').exists():
        for name in ('source', 'wrapper'):
            subprocess.run(['cp', '-a', '--reflink=auto', str(BASE / name), str(WORK / name)], check=True)
        subprocess.run(['patch', '--batch', '--fuzz=0', '-p1', '-d', str(WORK / 'source/darlingserver'), '-i', str(patch)], check=True)
    delta = ''
    for name in ('internal-include/darlingserver/process.hpp', 'src/process.cpp'):
        delta += ''.join(difflib.unified_diff((BASE / 'source/darlingserver' / name).read_text().splitlines(True),
                                             (WORK / 'source/darlingserver' / name).read_text().splitlines(True),
                                             fromfile='a/' + name, tofile='b/' + name))
    assert delta == patch.read_text()
    shutil.copy2(ROOT / 'native/springboard_load_validity.hpp', WORK / 'wrapper/native/springboard_load_validity.hpp')
    after = inventory(WORK / 'source')
    assert set(before) == set(after)
    assert {k for k in before if before[k] != after[k]} == {'darlingserver/src/process.cpp', 'darlingserver/internal-include/darlingserver/process.hpp'}
    command = ['cmake', '-S', str(WORK / 'wrapper/native/darlingserver'), '-B', str(WORK / 'build'), '-G', 'Ninja',
               '-DCMAKE_BUILD_TYPE=Debug', '-DCMAKE_C_COMPILER=clang-18', '-DCMAKE_CXX_COMPILER=clang++-18',
               '-DDARLING_SERVER_SOURCE=' + str(WORK / 'source/darlingserver'),
               '-DBOOTSTRAP_CMDS_SOURCE=' + str(WORK / 'source/bootstrap_cmds'),
               '-DDARLING_SUPPORT_SOURCE=' + str(WORK / 'source/support'),
               '-DXSIM_DORMANT_SERVER_COMPONENTS=OFF',
               '-DXSIM_STARTUP_LOADER_SHA256=c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',
               '-DXSIM_MAIN_VERDICT_HEADER=' + str(WORK / 'source/main-verdict.hpp')]
    local_tools = WORK / 'host-tools/usr'
    env = dict(os.environ, PATH=str(local_tools / 'bin') + os.pathsep + os.environ['PATH'],
               BISON_PKGDATADIR=str(local_tools / 'share/bison'))
    subprocess.run(command, check=True, env=env)
    subprocess.run(['cmake', '--build', str(WORK / 'build'), '--target', 'darlingserver', '--parallel', '4'], check=True, env=env)
    assert hashes(WORK / 'build') == hashes(BASE / 'build')
    manifest.update(binary=str(WORK / 'build/server/darlingserver'),
                    binary_sha256=sha(WORK / 'build/server/darlingserver'),
                    configure_command=command,
                    builder_kind='host clang-18; no container',
                    springboard_parent_sha256=PIN, springboard_source_before=before,
                    springboard_source_after=after, springboard_wrapper=inventory(WORK / 'wrapper'),
                    springboard_host_configure=command, springboard_patch_sha256=sha(patch),
                    springboard_toolchain_sha256=sha(WORK / 'toolchain/snapshot.json'),
                    springboard_binary_sha256=sha(WORK / 'build/server/darlingserver'))
    (WORK / 'build/build-provenance.json').write_text(json.dumps(manifest, indent=2) + '\n')


def freeze():
    parent = BASE / 'provider-final'
    provider = WORK / 'provider-final'
    provider.mkdir()
    for name in json.loads((parent / 'snapshot.json').read_text())['files']:
        source = WORK / 'build/server/darlingserver' if name == 'darlingserver' else WORK / 'build/build-provenance.json' if name == 'build-provenance.json' else parent / name
        shutil.copy2(source, provider / name)
    for source in (ROOT / 'native/patches/darlingserver-springboard-load-validity.patch', ROOT / 'native/springboard_load_validity.hpp', ROOT / 'tools/validate_springboard_signing.py', ROOT / 'tools/build_springboard_csidentity.py'):
        shutil.copy2(source, provider / source.name)
    # The separately frozen verifier capsule is itself a provider dependency.
    # Include every file in this snapshot, while preserving its canonical path.
    shutil.copytree(WORK / 'toolchain', provider / 'toolchain', copy_function=shutil.copy2)
    manifest = dict(parent_snapshot_sha256=PIN, runtime_changed=['darlingserver'],
                    verifier_canonical_path=str(WORK / 'toolchain'),
                    runtime_apple_files_modified=False,
                    files={str(p.relative_to(provider)): sha(p) for p in sorted(provider.rglob('*')) if p.is_file()})
    (provider / 'snapshot.json').write_text(json.dumps(manifest, indent=2) + '\n')
    for path in [*provider.rglob('*'), provider]:
        path.chmod(path.stat().st_mode & ~0o222)
    verify_snapshot(provider)
    print(json.dumps(dict(snapshot=str(provider), sha256=sha(provider / 'snapshot.json'))))


if __name__ == '__main__':
    import sys
    (freeze if sys.argv[1:] == ['--freeze'] else build)()
