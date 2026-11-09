"""Offline named-entry server build and immutable provider handoff; never installs."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
from tools.build_filesystem_identity import ROOT, sha, verify_snapshot, protocol_table
from tools.build_semaphore_wait_result_v90_server import inventory
from tools import build_mk_timer_leeway as receipt

DATA = Path('/mnt/DATA/xsim-linux-cache')
BASE = DATA / 'kernel-mk-timer-arm-leeway-20261109-r1'
WORK = DATA / 'kernel-memory-entry-named-create-20261109-r1'
PARENT = BASE / 'provider-final'
PIN = '0faf6d9264d0b5e531be8c61d842a3932189fcb5309eef500268dee5d9d1fe6b'
EVIDENCE = ROOT / '.cache/evidence/kernel-memory-entry-named-create-20261109-r1'
PATCH = ROOT / 'native/patches/darlingserver-memory-entry-named-create.patch'
HEADER = ROOT / 'native/darlingserver/named-create.h'
receipt.EVIDENCE = EVIDENCE
run = receipt.run


def prepare():
    verify_snapshot(PARENT)
    assert sha(PARENT/'snapshot.json') == PIN
    provenance = json.loads((PARENT/'build-provenance.json').read_text())
    assert inventory(BASE/'source') == provenance['timer_source_after']
    WORK.mkdir(exist_ok=True)
    if (WORK/'source').exists(): raise ValueError('source already exists')
    for name in ('source', 'wrapper'):
        run('copy-'+name, ['cp', '-a', '--reflink=auto', str(BASE/name), str(WORK/name)])
    run('patch', ['patch', '--batch', '--fuzz=0', '-p1', '-d', str(WORK/'source/darlingserver'), '-i', str(PATCH)])
    shutil.copy2(HEADER, WORK/'source/darlingserver/duct-tape/src/named-create.h')
    old = protocol_table(BASE/'source/darlingserver/scripts/generate-rpc-wrappers.py', WORK/'old-protocol')
    new = protocol_table(WORK/'source/darlingserver/scripts/generate-rpc-wrappers.py', WORK/'protocol')
    assert old == new
    (WORK/'protocol-check.json').write_text(json.dumps(new, indent=2)+'\n')


def server():
    provenance = json.loads((PARENT/'build-provenance.json').read_text())
    before = provenance['timer_source_after']
    after = inventory(WORK/'source')
    assert set(after)-set(before) == {'darlingserver/duct-tape/src/named-create.h'}
    assert {k for k in before if before[k] != after[k]} == {
        'darlingserver/duct-tape/src/memory.c', 'darlingserver/duct-tape/xnu/osfmk/vm/vm_map.h'}
    command = [arg.replace(str(BASE), str(WORK)) for arg in provenance['timer_configure']]
    env = dict(os.environ, PATH=str(DATA/'kernel-springboard-csidentity-20261109-r1/host-tools/usr/bin')+os.pathsep+os.environ['PATH'], BISON_PKGDATADIR=str(DATA/'kernel-springboard-csidentity-20261109-r1/host-tools/usr/share/bison'))
    run('configure', command, env=env)
    run('build-server', ['cmake', '--build', str(WORK/'build'), '--target', 'darlingserver', '--parallel', '4'], env=env)
    provenance.update(named_create_parent_sha256=PIN, named_create_source_after=after,
        named_create_configure=command, binary=str(WORK/'build/server/darlingserver'),
        binary_sha256=sha(WORK/'build/server/darlingserver'))
    (WORK/'build/build-provenance.json').write_text(json.dumps(provenance, indent=2)+'\n')


def freeze():
    original = verify_snapshot(PARENT)
    assert sha(PARENT/'snapshot.json') == PIN
    out = WORK/'provider-final'
    out.mkdir()
    replacements = {'darlingserver': WORK/'build/server/darlingserver',
        'build-provenance.json': WORK/'build/build-provenance.json'}
    for name in original['files']:
        dest = out/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(replacements.get(name, PARENT/name), dest)
    for src in (PATCH, HEADER, Path(__file__), ROOT/'tests/test_memory_entry_named_create.py', ROOT/'tests/fixtures/named_create_host.c', WORK/'protocol-check.json'):
        shutil.copy2(src, out/('named-create-protocol-check.json' if src.name == 'protocol-check.json' else src.name))
    metadata = {k:v for k,v in original.items() if k != 'files'}
    metadata.update(parent_snapshot_sha256=PIN,
        source_commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
        model_id='gpt-6.1-sol', runtime_changed=['darlingserver'],
        runtime_apple_files_modified=False,
        files={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file()})
    (out/'snapshot.json').write_text(json.dumps(metadata, indent=2)+'\n')
    for p in [*out.rglob('*'), out]: p.chmod(p.stat().st_mode & ~0o222)
    verify_snapshot(out)
    changed = [n for n in original['files'] if metadata['files'][n] != original['files'][n]]
    assert sorted(changed) == ['build-provenance.json', 'darlingserver']
    result = dict(snapshot=str(out), sha256=sha(out/'snapshot.json'), changed_parent_files=changed,
        payload_count=len(metadata['files']), all_readonly=True)
    (EVIDENCE/'freeze-verification.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))


if __name__ == '__main__':
    {'prepare':prepare, 'server':server, 'freeze':freeze}[sys.argv[1]]()
