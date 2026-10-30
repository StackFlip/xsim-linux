"""R44: relink only descriptor producers using exact frozen R42 link inputs."""
import json,shutil,subprocess
from pathlib import Path
from tools.build_filesystem_identity import sha,verify_snapshot,ROOT
INPUT=Path('/mnt/DATA/xsim-linux-cache/kernel-bootstrap-filesystem-enumeration-20261030-r42/snapshot')
PIN='259dbaa06c80beb2cefa2fe47e68e17efa919e612710bfb406fa91a28cdc22c4'
OUT=Path('/mnt/DATA/xsim-linux-cache/kernel-filesystem-visible-mounts-20261030-r44')
def main():
    if sha(INPUT/'snapshot.json')!=PIN:raise ValueError('predecessor changed')
    verify_snapshot(INPUT)
    OUT.mkdir()
    work=OUT/'build';shutil.copytree(INPUT/'identity-build',work);work.chmod(0o755)
    for p in work.rglob('*'):
        p.chmod(0o755 if p.is_dir() else 0o644)
    source=work/'source/filesystem_private_dispatch.c'
    shutil.copyfile(ROOT/'native/filesystem_private_dispatch.c',source)
    provenance=json.loads((work/'adapter-build.json').read_text())
    old=next(c[c.index('-o')+1] for c in provenance['commands'] if 'filesystem_private_dispatch.o' in c[c.index('-o')+1])
    old=str(Path(old).parent)
    from tools.patch_darling_kernel import set_platform
    set_platform(work/'libxsim_kernel_base_sim.dylib',1)
    commands=[]
    for command in provenance['commands']:
        if command[0]=='clang-19' and any(x.endswith('/filesystem_private_dispatch.c') for x in command) or command[0]=='ld64.lld':
            command=[x.replace(old,str(work)) for x in command]
            subprocess.run(command,check=True);commands.append(command)
    from tools.patch_darling_kernel import set_platform
    set_platform(work/'libxsim_kernel_sim.dylib',7)
    shutil.copyfile(INPUT/'identity-build/libxsim_kernel_base_sim.dylib',work/'libxsim_kernel_base_sim.dylib')
    dest=OUT/'snapshot';shutil.copytree(INPUT,dest)
    modes={str(p.relative_to(INPUT)):p.stat().st_mode&0o111 for p in INPUT.rglob('*') if p.is_file()}
    for p in [dest,*dest.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    for name in ['libxsim_kernel.dylib','libxsim_kernel_sim.dylib']:shutil.copyfile(work/name,dest/name)
    shutil.copytree(work,dest/'visible-mount-build')
    shutil.copyfile(Path(__file__),dest/'visible-mount-builder.py')
    handoff=json.loads((dest/'handoff.json').read_text())
    handoff.update(kind='R44 pathname-visible descriptor enumeration',predecessor_snapshot_sha256=PIN,qualified_for_receiving=False,rollback_snapshot=str(INPUT),rollback_snapshot_sha256=PIN)
    for name in ['libxsim_kernel.dylib','libxsim_kernel_sim.dylib']:handoff['provider_sha256'][name]=sha(dest/name)
    (dest/'handoff.json').write_text(json.dumps(handoff,indent=2)+'\n')
    (dest/'visible-mount-build.json').write_text(json.dumps(dict(commands=commands,input_snapshot_sha256=PIN,source_sha256=sha(source),unchanged_inputs=provenance,domain='pathname-visible attachments; positive same-table covering descriptor proof only; all visible lower errors retained'),indent=2)+'\n')
    manifest=json.loads((INPUT/'snapshot.json').read_text())
    manifest.update(kind='R44 pathname-visible descriptor enumeration',predecessor_snapshot_sha256=PIN,qualified_for_receiving=False)
    manifest['files']={str(p.relative_to(dest)):sha(p) for p in sorted(dest.rglob('*')) if p.is_file() and p!=dest/'snapshot.json'}
    (dest/'snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for p in dest.rglob('*'):p.chmod(0o555 if p.is_dir() or modes.get(str(p.relative_to(dest)),0) else 0o444)
    dest.chmod(0o555);verify_snapshot(dest)
    print(json.dumps(dict(path=str(dest),sha256=sha(dest/'snapshot.json'))))
if __name__=='__main__':main()
