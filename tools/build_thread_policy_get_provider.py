"""Freeze non-aborting thread_policy_get errors over display's authenticated lineage."""
from pathlib import Path
import json
import shutil
import subprocess
from tools import prepare_native_server as server
from tools.build_filesystem_identity import sha, verify_snapshot
from tools.build_semaphore_wait_result_v90_server import inventory
from tools.build_startup_binding_v57 import hashes
ROOT=Path(__file__).resolve().parents[1]
DATA=Path('/mnt/DATA/xsim-linux-cache')
BASE=DATA/'kernel-mincore-sqlite-20261108-r1/provider-final'
SOURCE=DATA/'kernel-thread-info-flavor-20261108-r1'
WORK=DATA/'kernel-thread-policy-get-20261108-r1'
PIN='9b5836ea85163496be2a4ed92f32a7a091632ec427a3ab936dfdc66bea010f5b'
def build():
    verify_snapshot(BASE)
    assert sha(BASE/'snapshot.json')==PIN
    manifest=json.loads((BASE/'build-provenance.json').read_text())
    before=inventory(SOURCE/'source')
    assert before==manifest['thread_info_source_after']
    assert sha(SOURCE/'build/server/darlingserver')==sha(BASE/'darlingserver')
    WORK.mkdir()
    for d in ('source','wrapper'):
        subprocess.run(['cp','-a','--reflink=auto',str(SOURCE/d),str(WORK/d)],check=True)
    patch=ROOT/'native/patches/darlingserver-thread-policy-get.patch'
    subprocess.run(['patch','--batch','--fuzz=0','-p1','-d',str(WORK/'source/darlingserver'),'-i',str(patch)],check=True)
    after=inventory(WORK/'source')
    assert sorted(k for k in before if before[k]!=after[k])==['darlingserver/duct-tape/src/thread.c']
    manifest.update(thread_policy_get_source_before=before,thread_policy_get_source_after=after,thread_policy_get_base_sha256=PIN)
    manifest['patches_sha256'][patch.name]=sha(patch)
    server.ROOT=WORK/'wrapper'
    server.build(WORK/'source',WORK/'build','xsim-native-builder:24.04',4,manifest,startup_loader_sha256='c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',main_verdict_header=True)
    assert hashes(WORK/'build')==hashes(SOURCE/'build')
    p=WORK/'provider';p.mkdir()
    for name in json.loads((BASE/'snapshot.json').read_text())['files']:
        src=WORK/'build/server/darlingserver' if name=='darlingserver' else WORK/'build/build-provenance.json' if name=='build-provenance.json' else BASE/name
        shutil.copy2(src,p/name)
    shutil.copy2(patch,p/patch.name)
    m=dict(kind='Non-aborting thread_policy_get defaults and errors',source_snapshot_sha256=PIN,runtime_apple_files_modified=False,runtime_changed=['darlingserver'],files={x.name:sha(x) for x in sorted(p.iterdir())})
    (p/'snapshot.json').write_text(json.dumps(m,indent=2)+'\n')
    for x in p.iterdir():x.chmod(0o444)
    p.chmod(0o555);verify_snapshot(p)
    print(json.dumps(dict(snapshot=str(p),sha256=sha(p/'snapshot.json'))))
if __name__=='__main__':build()
