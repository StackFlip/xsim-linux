"""R50: reuse the proven R49 recipe; only the DEVID filesystem object changes."""
import json
from pathlib import Path
import shutil
import subprocess
from tools.build_filesystem_identity import ROOT,sha,verify_snapshot
from tools.patch_darling_kernel import set_platform

INPUT=Path('/mnt/DATA/xsim-linux-cache/kernel-fullpath-packed-invalid-repair-20261030-r49/snapshot')
PIN='1ea05f8813e2711dd8c58a7d934afe4359fd1b6425f8fb3385c626c0dcc1f7e3'
REFERENCE=INPUT
REFERENCE_PIN=PIN
SOURCE_PIN='b46cec0a62bf627e86ea2151cd0fda1156191ca14c16d2c5b5cc84c3d7ae7517'
OUT=Path('/mnt/DATA/xsim-linux-cache/kernel-truthful-device-identity-20261030-r50')

def source_contract(source):
    if sha(source)!=SOURCE_PIN:raise ValueError('qualified FULLPATH source changed')

def unchanged_objects(work,expected):
    actual={str(p.relative_to(work)):sha(p) for p in work.rglob('*.o') if p.name!='filesystem.o'}
    if actual!=expected:raise ValueError('unchanged descriptor/RPC/interpose object changed')

def main():
    source_contract(ROOT/'native/filesystem.c')
    if sha(INPUT/'snapshot.json')!=PIN or sha(REFERENCE/'snapshot.json')!=REFERENCE_PIN:
        raise ValueError('immutable input changed')
    verify_snapshot(INPUT)
    if sha(INPUT/'fullpath-repair-build/source/filesystem.c')!='8dde88bbba54eb489b437cb6be5dd2e028b65ca0961e40b9a97e08a03f7f70cd':raise ValueError('R49 baseline source changed')
    OUT.mkdir()
    work=OUT/'build';shutil.copytree(INPUT/'fullpath-repair-build',work)
    for p in [work,*work.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    provenance=json.loads((work/'adapter-build.json').read_text())
    for name in ['clang-19','ld64.lld']:
        if sha(Path(shutil.which(name)).resolve())!=provenance['toolchain'][name]['sha256']:
            raise ValueError('qualified compiler/linker changed')
    prior=json.loads((work/'fullpath-build.json').read_text())
    compile_old=prior['commands'][-3]
    if compile_old[0]!='clang-19' or not compile_old[-3].endswith('/filesystem.c'):raise ValueError('prior compile recipe changed')
    old=str(Path(compile_old[-1]).parent)
    compile_command=[x.replace(old,str(work)) for x in compile_old]
    links=[[x.replace(old,str(work)) for x in c] for c in prior['commands'][-2:] if c[0]=='ld64.lld']
    if len(links)!=2:raise ValueError('exact host/simulator recipe absent')
    expected={str(p.relative_to(work)):sha(p) for p in work.rglob('*.o') if p.name!='filesystem.o'}
    original_object=sha(work/'filesystem.o');commands=[]
    def run(c):
        commands.append(c);subprocess.run(c,check=True)
    def link():
        set_platform(work/'libxsim_kernel_base_sim.dylib',1)
        for command in links:run(command)
        set_platform(work/'libxsim_kernel_sim.dylib',7)
        set_platform(work/'libxsim_kernel_base_sim.dylib',7)
    # R49's sealed receipt already proves the original baseline reproduction.
    if sha(work/'filesystem.o')!=prior['candidate_object_sha256']:raise ValueError('baseline object receipt differs')
    for name in ['libxsim_kernel.dylib','libxsim_kernel_sim.dylib']:
        if sha(work/name)!=sha(INPUT/name):raise ValueError('baseline pair differs: '+name)
    baseline=OUT/'baseline';baseline.mkdir()
    for name in ['source/filesystem.c','filesystem.o','libxsim_kernel.dylib','libxsim_kernel_sim.dylib']:
        target=baseline/name;target.parent.mkdir(exist_ok=True);shutil.copyfile(work/name,target)
    shutil.copyfile(ROOT/'native/filesystem.c',work/'source/filesystem.c')
    run(compile_command);link();unchanged_objects(work,expected)
    for name in ['libxsim_kernel_base.dylib','libxsim_kernel_base_sim.dylib']:
        if sha(work/name)!=sha(INPUT/'fullpath-repair-build'/name):raise ValueError('base helper changed')
    contract=dict(input_snapshot_sha256=PIN,reference_snapshot_sha256=REFERENCE_PIN,
        baseline_source_sha256=sha(baseline/'source/filesystem.c'),candidate_source_sha256=sha(work/'source/filesystem.c'),
        baseline_object_sha256=original_object,candidate_object_sha256=sha(work/'filesystem.o'),
        unchanged_objects=expected,commands=commands,baseline_receipt_verified=True,
        provider_changes={name:dict(old=sha(INPUT/name),new=sha(work/name)) for name in ['libxsim_kernel.dylib','libxsim_kernel_sim.dylib']},
        contract='same checked descriptor registry low word for DEVID/stat/FSID; all identity/getfsstat/RPC/interpose objects unchanged')
    (work/'device-build.json').write_text(json.dumps(contract,indent=2)+'\n')
    dest=OUT/'snapshot';shutil.copytree(INPUT,dest)
    modes={str(p.relative_to(INPUT)):p.stat().st_mode&0o111 for p in INPUT.rglob('*') if p.is_file()}
    for p in [dest,*dest.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    for name in contract['provider_changes']:shutil.copyfile(work/name,dest/name)
    shutil.copytree(work,dest/'device-identity-build');shutil.copytree(baseline,dest/'device-identity-baseline')
    shutil.copyfile(Path(__file__),dest/'device-identity-builder.py')
    handoff=json.loads((dest/'handoff.json').read_text())
    handoff.update(kind='R50 descriptor-backed guest DEVID repair',predecessor_snapshot_sha256=PIN,
                   rollback_snapshot=str(INPUT),rollback_snapshot_sha256=PIN,qualified_for_receiving=False)
    for name in contract['provider_changes']:handoff['provider_sha256'][name]=sha(dest/name)
    (dest/'handoff.json').write_text(json.dumps(handoff,indent=2)+'\n')
    changed=[name for name,digest in json.loads((INPUT/'snapshot.json').read_text())['files'].items() if sha(dest/name)!=digest]
    if set(changed)!=set(contract['provider_changes'])|{'handoff.json'}:raise ValueError('unexpected baseline payload replacement')
    manifest=json.loads((INPUT/'snapshot.json').read_text())
    manifest.update(kind='R50 descriptor-backed guest DEVID repair',predecessor_snapshot_sha256=PIN,qualified_for_receiving=False)
    manifest['files']={str(p.relative_to(dest)):sha(p) for p in sorted(dest.rglob('*')) if p.is_file() and p!=dest/'snapshot.json'}
    (dest/'snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for p in dest.rglob('*'):
        p.chmod(0o555 if p.is_dir() or modes.get(str(p.relative_to(dest)),p.stat().st_mode&0o111) else 0o444)
    dest.chmod(0o555);verify_snapshot(dest);verify_snapshot(INPUT)
    print(json.dumps(dict(snapshot=str(dest),snapshot_sha256=sha(dest/'snapshot.json'),contract=contract)))

if __name__=='__main__':main()
