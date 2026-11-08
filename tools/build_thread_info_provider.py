"""Freeze non-aborting thread_info errors over display's authenticated lineage."""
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
BASE=DATA/'kernel-workloop-registry-20261108-r1/provider'
SOURCE=DATA/'kernel-installd-csidentity-20261107-r1'
WORK=DATA/'kernel-thread-info-flavor-20261108-r1'
PIN='69a39b5bf8e3b29b5807c90050d9c2a75fa33bdb0955ed654091fedc838234bc'
def build():
    verify_snapshot(BASE)
    assert sha(BASE/'snapshot.json')==PIN
    manifest=json.loads((BASE/'build-provenance.json').read_text())
    before=inventory(SOURCE/'source')
    assert before==manifest['installd_source_after']
    assert sha(SOURCE/'build/server/darlingserver')==sha(BASE/'darlingserver')
    WORK.mkdir()
    for d in ('source','wrapper'):
        subprocess.run(['cp','-a','--reflink=auto',str(SOURCE/d),str(WORK/d)],check=True)
    patch=ROOT/'native/patches/darlingserver-thread-info-errors.patch'
    subprocess.run(['patch','--batch','--fuzz=0','-p1','-d',str(WORK/'source/darlingserver'),'-i',str(patch)],check=True)
    after=inventory(WORK/'source')
    assert sorted(k for k in before if before[k]!=after[k])==['darlingserver/duct-tape/src/thread.c']
    manifest.update(thread_info_source_before=before,thread_info_source_after=after,thread_info_base_sha256=PIN)
    manifest['patches_sha256'][patch.name]=sha(patch)
    server.ROOT=WORK/'wrapper'
    server.build(WORK/'source',WORK/'build','xsim-native-builder:24.04',4,manifest,startup_loader_sha256='c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',main_verdict_header=True)
    assert hashes(WORK/'build')==hashes(SOURCE/'build')
    p=WORK/'provider';p.mkdir()
    for name in json.loads((BASE/'snapshot.json').read_text())['files']:
        src=WORK/'build/server/darlingserver' if name=='darlingserver' else WORK/'build/build-provenance.json' if name=='build-provenance.json' else BASE/name
        shutil.copy2(src,p/name)
    shutil.copy2(patch,p/patch.name)
    m=dict(kind='Non-aborting thread_info error handling',source_snapshot_sha256=PIN,runtime_apple_files_modified=False,runtime_changed=['darlingserver'],files={x.name:sha(x) for x in sorted(p.iterdir())})
    (p/'snapshot.json').write_text(json.dumps(m,indent=2)+'\n')
    for x in p.iterdir():x.chmod(0o444)
    p.chmod(0o555);verify_snapshot(p)
    print(json.dumps(dict(snapshot=str(p),sha256=sha(p/'snapshot.json'))))
if __name__=='__main__':build()
