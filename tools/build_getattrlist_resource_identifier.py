#!/usr/bin/env python3
"""Rebuild only filesystem.o from an authenticated complete paired snapshot."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.patch_darling_kernel import set_platform
from xsim.macho import MachO
DATA=Path('/mnt/DATA/xsim-linux-cache')
BASE=DATA/'native-getattrlist-common-20261026-r1/revision-2/provider'
PIN='252b3db0759f1df9747014d0e942d255d38ef1700a98c84dc0c3d3d1e7e487c8'
def sha(p):
    with Path(p).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def verify(base,pin):
    assert sha(base/'snapshot.json')==pin
    m=json.loads((base/'snapshot.json').read_text())
    assert {str(p.relative_to(base)) for p in base.rglob('*') if p.is_file()}==set(m['files'])|{'snapshot.json'}
    for n,h in m['files'].items():
        assert sha(base/n)==h,n
        assert not (base/n).stat().st_mode&0o222,n
    return m

def build(out):
    out=out.resolve()
    assert out.is_relative_to(DATA) and not out.exists()
    m=verify(BASE,PIN)
    toolchain=json.loads((BASE/'host-launchd-provenance.json').read_text())
    for value in toolchain['toolchain'].values():assert sha(value['path'])==value['sha256']
    sysroot=ROOT/'.cache/darling-root/usr/libexec/darling'
    link_inputs={}
    for name in ['system_kernel','dyld','system_c','system_malloc','system_pthread','system_platform']:
        path=next(p for d in ['usr/lib/system','usr/lib'] for p in [sysroot/d/('lib'+name+'.dylib')] if p.exists())
        digest=sha(path);assert digest==toolchain['build_inputs'][str(path)]
        link_inputs[str(path)]=digest
    out.mkdir(parents=True)
    receipts=[]
    def run(argv):
        started=time.monotonic();p=subprocess.run(argv,capture_output=True)
        receipts.append(dict(command=argv,exit_code=p.returncode,elapsed_seconds=time.monotonic()-started,stdout=p.stdout.decode(errors='replace'),stderr=p.stderr.decode(errors='replace')))
        (out/'commands.json').write_text(json.dumps(receipts,indent=2)+'\n')
        p.check_returncode()
    shutil.copytree(BASE,out/'rollback')
    provider=out/'provider';shutil.copytree(BASE,provider)
    for p in [provider,*provider.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    source=provider/'source/native/filesystem.c';shutil.copyfile(ROOT/'native/filesystem.c',source)
    for name in ['tests/test_getattrlist_common.py','tests/getattrlist_common_fixture.c','tools/build_getattrlist_resource_identifier.py','tests/test_getattrlist_resource_identifier_build.py','tools/run_native_lsd_resource_identifier.py','tests/test_native_lsd_resource_identifier.py']:
        destination=provider/'source'/name;destination.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/name,destination)
    base=json.loads((BASE/'build/adapter-build.json').read_text())
    image=MachO.open(BASE/'libsystem_kernel.dylib');anchor=image.symbols['___linux_syscall']
    pairs=[('XSIM_VCHROOT_POINTER_DELTA','_vchroot_expand'),('XSIM_ATFD_POINTER_DELTA','_atfd'),('XSIM_UNEXPAND_POINTER_DELTA','_vchroot_unexpand'),('XSIM_GETATTRLISTAT_POINTER_DELTA','_sys_getattrlistat'),('XSIM_ERRNO_POINTER_DELTA','_errno_linux_to_bsd')]
    obj=provider/'build/objects/filesystem.o'
    run(['clang-19','--target=x86_64-apple-macos11.0','-std=c11','-ffreestanding','-fPIC','-O2','-Wall','-Wextra','-Werror','-fno-stack-protector','-DXSIM_FILEPORT_BACKEND',*[f'-D{k}={image.symbols[v]-anchor}LL' for k,v in pairs],'-c',str(source),'-o',str(obj)])
    cmd=base['command'][:];cmd[cmd.index('-o')+1]=str(provider/'libxsim_kernel.dylib')
    for i,arg in enumerate(cmd):
        if arg.endswith('.o'):
            name=next(n for n in base['object_sha256'] if arg.endswith('/'+n))
            cmd[i]=str(provider/'build/objects'/name)
    run(cmd)
    shutil.copyfile(provider/'libxsim_kernel.dylib',provider/'libxsim_kernel_sim.dylib');set_platform(provider/'libxsim_kernel_sim.dylib',7)
    hashes={n:sha(provider/'build/objects'/n) for n in base['object_sha256']}
    assert [n for n in hashes if hashes[n]!=base['object_sha256'][n]]==['filesystem.o']
    provenance=dict(command=cmd,object_sha256=hashes,changed_objects=['filesystem.o'],source_sha256=sha(source),host_sha256=sha(provider/'libxsim_kernel.dylib'),sim_sha256=sha(provider/'libxsim_kernel_sim.dylib'),base_sender_sha256=PIN,base_build_sha256=sha(BASE/'build/adapter-build.json'),toolchain=toolchain['toolchain'],link_inputs=link_inputs,builder_sha256=sha(__file__),rollback=str(out/'rollback'))
    (provider/'build/adapter-build.json').write_text(json.dumps(provenance,indent=2)+'\n')
    m['kind']='Auxiliary recognized resource identifiers with truthful partial results'
    m['previous_sender']=dict(directory=str(BASE),snapshot_sha256=PIN)
    m['receiving_prefix']=str(DATA/'ri1p')
    m['receiving_overlay']=str(out.parent/'overlay')
    m.pop('original_budget',None)
    m['provenance']['resource_identifier_build']=dict(path=str(provider/'build/adapter-build.json'),sha256=sha(provider/'build/adapter-build.json'))
    for name in ['libxsim_kernel.dylib','libxsim_kernel_sim.dylib','source/native/filesystem.c','build/adapter-build.json','build/objects/filesystem.o']:
        m['provenance'][name]=dict(path=str(provider/name),sha256=sha(provider/name))
    m['files']={str(p.relative_to(provider)):sha(p) for p in sorted(provider.rglob('*')) if p.is_file() and p!=provider/'snapshot.json'}
    (provider/'snapshot.json').write_text(json.dumps(m,indent=2)+'\n')
    for p in [provider,*provider.rglob('*')]:p.chmod(0o555 if p.is_dir() else 0o444)
    verify(provider,sha(provider/'snapshot.json'));verify(out/'rollback',PIN)
    print(json.dumps(provenance,indent=2))
if __name__=='__main__':build(Path(sys.argv[1]))
