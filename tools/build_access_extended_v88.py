"""Rebuild the syscall284 provider from the immutable v87 composition."""
import json
import shutil
from pathlib import Path
from tools import build_store_replace_v87 as old
from tools.build_filesystem_identity import ROOT, sha, verify_snapshot
from tools.observe_native_getcwd import record
from tools.patch_darling_kernel import set_platform
BASE=Path('/mnt/DATA/xsim-linux-cache/native-store-replace-v87/snapshot-r2')
PIN='d4d19675f25b19f20a05c45e7ecd652ccac557cbd3de6a19c3a169c499658366'
WORK=Path('/mnt/DATA/xsim-linux-cache/native-access-extended-v88')

def build():
    if sha(BASE/'snapshot.json')!=PIN:raise ValueError('v87 changed')
    verify_snapshot(BASE)
    out=WORK/'adapter-build';shutil.copytree(BASE/'store-build',out)
    for p in [out,*out.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    prior=json.loads((out/'store-build.json').read_text())
    before=str(Path(prior['commands'][0][-1]).parent)
    commands=[[a.replace(before,str(out)) for a in c] for c in prior['commands']]
    expected={str(p.relative_to(out)):sha(p) for p in out.rglob('*.o') if p.name!='filesystem.o'}
    for name in ('filesystem.c','access_extended.h'):shutil.copyfile(ROOT/'native'/name,out/'source'/name)
    record(out,'compile-v88',commands[0]).check_returncode()
    set_platform(out/'libxsim_kernel_base_sim.dylib',1)
    for i,c in enumerate(commands[1:]):record(out,'link-v88-'+str(i),c).check_returncode()
    set_platform(out/'libxsim_kernel_base_sim.dylib',7);set_platform(out/'libxsim_kernel_sim.dylib',7)
    if expected!={str(p.relative_to(out)):sha(p) for p in out.rglob('*.o') if p.name!='filesystem.o'}:raise ValueError('unrelated object changed')
    binding=old.bind_rename(BASE/'libsystem_kernel.dylib',out/'libsystem_kernel.dylib',number=284,target='_xsim_sys_access_extended',base=BASE)
    receipt=dict(commands=commands,binding=binding,unchanged_objects=expected,source_sha256=sha(out/'source/filesystem.c'))
    (out/'access-build.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt
if __name__=='__main__':print(json.dumps(build(),indent=2))
