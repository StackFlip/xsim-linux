"""R42: freeze the complete pinned composition with one authored export override."""
import json
from pathlib import Path
import shutil
import subprocess
from tools.build_filesystem_identity import sha,verify_snapshot,ROOT
from tools.build_sim_kernel_bridge import build
from tools.patch_darling_kernel import set_platform

INPUT=Path('/mnt/DATA/xsim-linux-cache/kernel-bootstrap-filesystem-identity-20261030/snapshot')
PIN='4d3a67f153ebae351beb713b877c2e24703a85c3e6767f09ebf5758aeee06f02'
OUT=Path('/mnt/DATA/xsim-linux-cache/kernel-bootstrap-filesystem-enumeration-20261030-r42')

def main():
    assert sha(INPUT/'snapshot.json')==PIN
    verify_snapshot(INPUT)
    work=OUT/'build';work.mkdir()
    runtime=Path('/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
    mounted=Path('/Volumes/SystemRoot/ios-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
    system=ROOT/'.cache/darling-root/usr/libexec/darling'
    build(runtime,work/'bridge',mounted,system)
    obj=work/'enumeration.o'
    commands=[['clang-19','--target=x86_64-apple-macos11.0','-std=c11','-O2','-ffreestanding','-fPIC','-Wall','-Wextra','-Werror','-fno-stack-protector','-c',str(ROOT/'native/filesystem_enumeration_bridge.c'),'-o',str(obj)],
      ['ld64.lld','-dylib','-arch','x86_64','-platform_version','macos','11.0','11.0','-syslibroot',str(system),'-L'+str(INPUT),'-L'+str(system/'usr/lib/system'),'-L'+str(system/'usr/lib'),'-lxsim_kernel','-lsystem_kernel','-ldyld','-reexport_library',str(work/'bridge/original-sim-kernel.tbd'),'-install_name','/usr/lib/system/libsystem_sim_kernel.dylib','-compatibility_version','1.0','-current_version','1.0','-o',str(work/'libsystem_sim_kernel.dylib'),str(work/'bridge/sim_kernel_init.o'),str(obj)]]
    for command in commands:subprocess.run(command,check=True)
    set_platform(work/'libsystem_sim_kernel.dylib',7)
    provenance=dict(commands=commands,input_snapshot_sha256=PIN,source={str(p):sha(p) for p in [ROOT/'native/filesystem_enumeration_bridge.c',ROOT/'native/sim_kernel_init.c',Path(__file__)]},abi='Simulator canonical getfsstat -> descriptor producer ABI1; 2168-byte records; negative errno -> public -1; no registry/server change')
    (work/'build.json').write_text(json.dumps(provenance,indent=2)+'\n')
    dest=OUT/'snapshot';shutil.copytree(INPUT,dest)
    for p in dest.rglob('*'):
        if p.is_dir():p.chmod(0o755)
        elif p.is_file():p.chmod(0o644)
    dest.chmod(0o755)
    shutil.copyfile(work/'libsystem_sim_kernel.dylib',dest/'libsystem_sim_kernel.dylib')
    shutil.copytree(work,dest/'enumeration-build')
    sources=dest/'enumeration-source';sources.mkdir()
    for p in [ROOT/'native/filesystem_enumeration_bridge.c',ROOT/'native/sim_kernel_init.c',Path(__file__)]:shutil.copyfile(p,sources/p.name)
    handoff=json.loads((dest/'handoff.json').read_text())
    handoff.update(kind='R42 complete experimental enumeration composition',qualified_for_receiving=False,predecessor_snapshot_sha256=PIN,changed_role=dict(role='libsystem_sim_kernel.dylib',old=sha(INPUT/'libsystem_sim_kernel.dylib'),new=sha(dest/'libsystem_sim_kernel.dylib')),rollback='Restore every host/overlay role from predecessor snapshot; stop owned candidate first; preserve accepted prefix/accounts/namespace state.',limits=['Component candidate only; original receiving and VolumeID proof must be read from R42 report.','Existing unsupported/inaccessible/stale epoch refusals and stat-family coverage limits remain.'])
    handoff['provider_sha256']['libsystem_sim_kernel.dylib']=sha(dest/'libsystem_sim_kernel.dylib')
    (dest/'handoff.json').write_text(json.dumps(handoff,indent=2)+'\n')
    manifest=json.loads((INPUT/'snapshot.json').read_text())
    manifest.update(kind='R42 complete experimental enumeration composition',runtime_apple_files_modified=False,qualified_for_receiving=False,predecessor_snapshot_sha256=PIN)
    manifest['files']={str(p.relative_to(dest)):sha(p) for p in sorted(dest.rglob('*')) if p.is_file() and p.name!='snapshot.json'}
    # Nested manifests are payloads too.
    manifest['files'].update({str(p.relative_to(dest)):sha(p) for p in dest.rglob('snapshot.json') if p!=dest/'snapshot.json'})
    (dest/'snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for p in dest.rglob('*'):
        if p.is_file():p.chmod(0o555 if INPUT.joinpath(p.relative_to(dest)).exists() and INPUT.joinpath(p.relative_to(dest)).stat().st_mode&0o111 else 0o444)
        elif p.is_dir():p.chmod(0o555)
    dest.chmod(0o555);verify_snapshot(dest)
    print(json.dumps(dict(path=str(dest),sha256=sha(dest/'snapshot.json'))))

if __name__=='__main__':main()
