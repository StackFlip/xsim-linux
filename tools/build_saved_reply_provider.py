"""Freeze reply ownership diagnostics over display's authenticated lineage."""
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
BASE=DATA/'kernel-thread-policy-get-20261108-r1/provider'
SOURCE=DATA/'kernel-thread-policy-get-20261108-r1'
WORK=DATA/'kernel-saved-reply-capture-20261108-r2'
PIN='325aded335085c9831b893534e58b21c5daca9bd11e75d01227857839fa27a84'
def build():
    verify_snapshot(BASE)
    assert sha(BASE/'snapshot.json')==PIN
    manifest=json.loads((BASE/'build-provenance.json').read_text())
    before=inventory(SOURCE/'source')
    assert before==manifest['thread_policy_get_source_after']
    assert sha(SOURCE/'build/server/darlingserver')==sha(BASE/'darlingserver')
    WORK.mkdir(exist_ok=True)
    for d in ('source','wrapper'):
        if (WORK/d).exists(): continue
        subprocess.run(['cp','-a','--reflink=auto',str(SOURCE/d),str(WORK/d)],check=True)
    from tools.observe_saved_reply import instrument
    # Restore only the three authored instrumentation inputs on a build retry.
    for name in ('src/thread.cpp','src/call.cpp','internal-include/darlingserver/thread.hpp'):
        shutil.copy2(SOURCE/'source/darlingserver'/name,WORK/'source/darlingserver'/name)
    instrument(WORK/'source/darlingserver')
    after=inventory(WORK/'source')
    changed={k for k in set(before)|set(after) if before.get(k)!=after.get(k)}
    assert changed=={'darlingserver/src/thread.cpp','darlingserver/src/call.cpp',
        'darlingserver/internal-include/darlingserver/thread.hpp',
        'darlingserver/internal-include/darlingserver/saved_reply_ring.hpp'}
    manifest.update(saved_reply_source_before=before,saved_reply_source_after=after,saved_reply_base_sha256=PIN)
    server.ROOT=WORK/'wrapper'
    server.build(WORK/'source',WORK/'build','xsim-native-builder:24.04',4,manifest,startup_loader_sha256='c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106',main_verdict_header=True)
    assert hashes(WORK/'build')==hashes(SOURCE/'build')
    p=WORK/'provider-final';p.mkdir()
    for name in json.loads((BASE/'snapshot.json').read_text())['files']:
        src=WORK/'build/server/darlingserver' if name=='darlingserver' else WORK/'build/build-provenance.json' if name=='build-provenance.json' else BASE/name
        shutil.copy2(src,p/name)
    m=dict(kind='Saved reply ownership diagnostics',source_snapshot_sha256=PIN,runtime_apple_files_modified=False,runtime_changed=['darlingserver'],files={x.name:sha(x) for x in sorted(p.iterdir())})
    (p/'snapshot.json').write_text(json.dumps(m,indent=2)+'\n')
    for x in p.iterdir():x.chmod(0o444)
    p.chmod(0o555);verify_snapshot(p)
    print(json.dumps(dict(snapshot=str(p),sha256=sha(p/'snapshot.json'))))
if __name__=='__main__':build()
