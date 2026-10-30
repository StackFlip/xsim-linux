"""R49: rebuild only filesystem.o over the exact R44 descriptor composition."""
import json
from pathlib import Path
import shutil
import subprocess
from tools.build_filesystem_identity import ROOT,sha,verify_snapshot
from tools.patch_darling_kernel import set_platform

INPUT=Path('/mnt/DATA/xsim-linux-cache/kernel-filesystem-visible-mounts-20261030-r44/snapshot')
PIN='373d7d575bff5acccca276d306d253bf047fe5e64d5f5630ba418e4948567990'
REFERENCE=Path('/mnt/DATA/xsim-linux-cache/native-fullpath-complete-comparison-20261030-r27/provider')
REFERENCE_PIN='764cbe7135508d92b0fd6eb54af0c0685d944724b77f68204e29dbcffb42e06d'
SOURCE_PIN='8dde88bbba54eb489b437cb6be5dd2e028b65ca0961e40b9a97e08a03f7f70cd'
OUT=Path('/mnt/DATA/xsim-linux-cache/kernel-fullpath-packed-invalid-repair-20261030-r49')

def source_contract(source):
    if sha(source)!=SOURCE_PIN:raise ValueError('qualified FULLPATH source changed')

def unchanged_objects(work,expected):
    actual={str(p.relative_to(work)):sha(p) for p in work.rglob('*.o') if p.name!='filesystem.o'}
    if actual!=expected:raise ValueError('unchanged descriptor/RPC/interpose object changed')

def main():
    source_contract(ROOT/'native/filesystem.c')
    if sha(INPUT/'snapshot.json')!=PIN or sha(REFERENCE/'snapshot.json')!=REFERENCE_PIN:
        raise ValueError('immutable input changed')
    verify_snapshot(INPUT);verify_snapshot(REFERENCE)
    source_contract(REFERENCE/'received-handoff/provider/source/native/filesystem.c')
    OUT.mkdir()
    work=OUT/'build';shutil.copytree(INPUT/'visible-mount-build',work)
    for p in [work,*work.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    provenance=json.loads((work/'adapter-build.json').read_text())
    for name in ['clang-19','ld64.lld']:
        if sha(Path(shutil.which(name)).resolve())!=provenance['toolchain'][name]['sha256']:
            raise ValueError('qualified compiler/linker changed')
    compile_old=next(c for c in provenance['commands'] if c[0]=='clang-19' and c[-3].endswith('/filesystem.c'))
    old=str(Path(compile_old[-1]).parent)
    compile_command=[x.replace(old,str(work)) for x in compile_old]
    links=[[x.replace(str(INPUT.parent/'build'),str(work)) for x in c]
           for c in json.loads((INPUT/'visible-mount-build.json').read_text())['commands'] if c[0]=='ld64.lld']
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
    # Reproduce the real compiled baseline before substituting the one source.
    run(compile_command)
    if sha(work/'filesystem.o')!=original_object:raise ValueError('baseline filesystem object differs')
    link()
    for name in ['libxsim_kernel.dylib','libxsim_kernel_sim.dylib']:
        if sha(work/name)!=sha(INPUT/name):raise ValueError('baseline relink differs: '+name)
    baseline=OUT/'baseline';baseline.mkdir()
    for name in ['source/filesystem.c','filesystem.o','libxsim_kernel.dylib','libxsim_kernel_sim.dylib']:
        target=baseline/name;target.parent.mkdir(exist_ok=True);shutil.copyfile(work/name,target)
    shutil.copyfile(ROOT/'native/filesystem.c',work/'source/filesystem.c')
    run(compile_command);link();unchanged_objects(work,expected)
    for name in ['libxsim_kernel_base.dylib','libxsim_kernel_base_sim.dylib']:
        if sha(work/name)!=sha(INPUT/'visible-mount-build'/name):raise ValueError('base helper changed')
    contract=dict(input_snapshot_sha256=PIN,reference_snapshot_sha256=REFERENCE_PIN,
        baseline_source_sha256=sha(baseline/'source/filesystem.c'),candidate_source_sha256=sha(work/'source/filesystem.c'),
        baseline_object_sha256=original_object,candidate_object_sha256=sha(work/'filesystem.o'),
        unchanged_objects=expected,commands=commands,baseline_reproduced=True,
        provider_changes={name:dict(old=sha(INPUT/name),new=sha(work/name)) for name in ['libxsim_kernel.dylib','libxsim_kernel_sim.dylib']},
        contract='same descriptor identity/getfsstat/RPC/interpose inputs; proven FULLPATH packing source only')
    (work/'fullpath-build.json').write_text(json.dumps(contract,indent=2)+'\n')
    dest=OUT/'snapshot';shutil.copytree(INPUT,dest)
    modes={str(p.relative_to(INPUT)):p.stat().st_mode&0o111 for p in INPUT.rglob('*') if p.is_file()}
    for p in [dest,*dest.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    for name in contract['provider_changes']:shutil.copyfile(work/name,dest/name)
    shutil.copytree(work,dest/'fullpath-repair-build');shutil.copytree(baseline,dest/'fullpath-repair-baseline')
    shutil.copyfile(Path(__file__),dest/'fullpath-repair-builder.py')
    handoff=json.loads((dest/'handoff.json').read_text())
    handoff.update(kind='R49 native FULLPATH PACK_INVAL repair',predecessor_snapshot_sha256=PIN,
                   rollback_snapshot=str(INPUT),rollback_snapshot_sha256=PIN,qualified_for_receiving=False)
    for name in contract['provider_changes']:handoff['provider_sha256'][name]=sha(dest/name)
    (dest/'handoff.json').write_text(json.dumps(handoff,indent=2)+'\n')
    changed=[name for name,digest in json.loads((INPUT/'snapshot.json').read_text())['files'].items() if sha(dest/name)!=digest]
    if set(changed)!=set(contract['provider_changes'])|{'handoff.json'}:raise ValueError('unexpected baseline payload replacement')
    manifest=json.loads((INPUT/'snapshot.json').read_text())
    manifest.update(kind='R49 native FULLPATH PACK_INVAL repair',predecessor_snapshot_sha256=PIN,qualified_for_receiving=False)
    manifest['files']={str(p.relative_to(dest)):sha(p) for p in sorted(dest.rglob('*')) if p.is_file() and p!=dest/'snapshot.json'}
    (dest/'snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for p in dest.rglob('*'):
        p.chmod(0o555 if p.is_dir() or modes.get(str(p.relative_to(dest)),p.stat().st_mode&0o111) else 0o444)
    dest.chmod(0o555);verify_snapshot(dest);verify_snapshot(INPUT)
    print(json.dumps(dict(snapshot=str(dest),snapshot_sha256=sha(dest/'snapshot.json'),contract=contract)))

if __name__=='__main__':main()
