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
ROOT_INPUT=OUT/'snapshot'
ROOT_PIN='b35ad03b595e83ecfcaa029716b32141f319338690e25edbb9e3109ed8dad28b'
ROOT_SOURCE_PIN='3181dc8b2f1c136cb062200606a8e4ac1988b4b6e86c705d9e37d4ff31a4a6c8'
ROOT_OUT=Path('/mnt/DATA/xsim-linux-cache/kernel-directory-root-attributes-20261030-r51')
PUBLIC_INPUT=ROOT_OUT/'snapshot'
PUBLIC_PIN='86cbca6bae27eabef7c5c769aafe0bfa81b013e2a44437472588f90b33971874'
PUBLIC_OUT=Path('/mnt/DATA/xsim-linux-cache/kernel-public-fstat-identity-20261030-r52')
PUBLIC_SOURCE_PIN='91e3cb345d791f9451ce0f5dd7a5a412497ed88ce0af463c0cc3b5fbb44159d5'
BULK_INPUT=PUBLIC_OUT/'snapshot'
BULK_PIN='334211c80f0608ecd08bbba014d4a0eeba0d85146ab219ebc3e5604c330da9dd'
BULK_OUT=Path('/mnt/DATA/xsim-linux-cache/kernel-bulk-directory-enumeration-20261030-r53')
BULK_SOURCE_PIN='62f26537f5833d80aaa088ac91c47a0fd97ee1bdd308efc5b59e881242bb784f'
BULK_BRIDGE_PIN='bfd43e9e77e40e28c93486f213740d8e9742959e2024ef182500c4db9388418f'
MIXED_INPUT=BULK_OUT/'snapshot'
MIXED_PIN='9a14d955e339d9dfa60a7b61bf2db072845c50ea27528c997c48f638383e9a33'
MIXED_OUT=Path('/mnt/DATA/xsim-linux-cache/kernel-mixed-fullpath-repair-20261030-r54')
MIXED_SOURCE_PIN='b8c18f93b901ebf50b9bea45f8f3858c90004d8d49ee707e1b80aaf7c34c86ce'

def source_contract(source,pin=SOURCE_PIN):
    if sha(source)!=pin:raise ValueError('qualified FULLPATH source changed')

def unchanged_objects(work,expected):
    actual={str(p.relative_to(work)):sha(p) for p in work.rglob('*.o') if p.name!='filesystem.o'}
    if actual!=expected:raise ValueError('unchanged descriptor/RPC/interpose object changed')

def main(directory_root=False,bulk=False,mixed=False):
    INPUT,PIN,OUT,SOURCE_PIN=(ROOT_INPUT,ROOT_PIN,ROOT_OUT,ROOT_SOURCE_PIN) if directory_root else (REFERENCE,REFERENCE_PIN,globals()['OUT'],globals()['SOURCE_PIN'])
    if bulk:INPUT,PIN,OUT,SOURCE_PIN=BULK_INPUT,BULK_PIN,BULK_OUT,BULK_SOURCE_PIN
    if mixed:INPUT,PIN,OUT,SOURCE_PIN=MIXED_INPUT,MIXED_PIN,MIXED_OUT,MIXED_SOURCE_PIN
    build_dir='bulk-directory-build' if mixed else 'directory-root-build' if bulk else 'device-identity-build' if directory_root else 'fullpath-repair-build'
    prior_receipt='bulk-build.json' if mixed else 'root-build.json' if bulk else 'device-build.json' if directory_root else 'fullpath-build.json'
    baseline_pin=globals()['SOURCE_PIN'] if directory_root else '8dde88bbba54eb489b437cb6be5dd2e028b65ca0961e40b9a97e08a03f7f70cd'
    if bulk:baseline_pin=ROOT_SOURCE_PIN
    if mixed:baseline_pin=BULK_SOURCE_PIN
    label='mixed-fullpath' if mixed else 'bulk-directory' if bulk else 'directory-root' if directory_root else 'device-identity'
    kind='R51 descriptor-backed directory root attributes' if directory_root else 'R50 descriptor-backed guest DEVID repair'
    if bulk:kind='R53 checked descriptor bulk directory enumeration'
    if mixed:kind='R54 combined descriptor-backed FULLPATH attributes'
    source_contract(ROOT/'native/filesystem.c',SOURCE_PIN)
    if sha(INPUT/'snapshot.json')!=PIN:
        raise ValueError('immutable input changed')
    verify_snapshot(INPUT)
    if sha(INPUT/build_dir/'source/filesystem.c')!=baseline_pin:raise ValueError('baseline source changed')
    OUT.mkdir()
    work=OUT/'build';shutil.copytree(INPUT/build_dir,work)
    for p in [work,*work.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    provenance=json.loads((work/'adapter-build.json').read_text())
    for name in ['clang-19','ld64.lld']:
        if sha(Path(shutil.which(name)).resolve())!=provenance['toolchain'][name]['sha256']:
            raise ValueError('qualified compiler/linker changed')
    prior=json.loads((work/prior_receipt).read_text())
    compile_old=prior['commands'][0] if mixed else prior['commands'][-3]
    if compile_old[0]!='clang-19' or not compile_old[-3].endswith('/filesystem.c'):raise ValueError('prior compile recipe changed')
    old=str(Path(compile_old[-1]).parent)
    compile_command=[x.replace(old,str(work)) for x in compile_old]
    links=[[x.replace(old,str(work)) for x in c] for c in (prior['commands'][1:3] if mixed else prior['commands'][-2:]) if c[0]=='ld64.lld']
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
        if sha(work/name)!=sha(INPUT/build_dir/name):raise ValueError('base helper changed')
    contract=dict(input_snapshot_sha256=PIN,reference_snapshot_sha256=PIN,
        baseline_source_sha256=sha(baseline/'source/filesystem.c'),candidate_source_sha256=sha(work/'source/filesystem.c'),
        baseline_object_sha256=original_object,candidate_object_sha256=sha(work/'filesystem.o'),
        unchanged_objects=expected,commands=commands,baseline_receipt_verified=True,
        provider_changes={name:dict(old=sha(INPUT/name),new=sha(work/name)) for name in ['libxsim_kernel.dylib','libxsim_kernel_sim.dylib']},
        contract='same checked descriptor registry low word for DEVID/stat/FSID; all identity/getfsstat/RPC/interpose objects unchanged')
    if bulk:
        source_contract(ROOT/'native/filesystem_enumeration_bridge.c',BULK_BRIDGE_PIN)
        bridge=work/'bulk-bridge';shutil.copytree(INPUT/'public-fstat-build',bridge)
        for p in [bridge,*bridge.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
        receipt=json.loads((bridge/'public-fstat-build.json').read_text())
        old_bridge=str(Path(receipt['commands'][0][-1]).parent)
        if sha(bridge/'libsystem_sim_kernel.dylib')!=sha(INPUT/'libsystem_sim_kernel.dylib'):raise ValueError('bulk bridge baseline changed')
        unchanged_bridge={str(p.relative_to(bridge)):sha(p) for p in (bridge/'bridge').rglob('*') if p.is_file()}
        shutil.copyfile(INPUT/'libsystem_sim_kernel.dylib',baseline/'libsystem_sim_kernel.dylib')
        for command in receipt['commands']:
            command=[x.replace(old_bridge,str(bridge)) for x in command]
            command=[('-L'+str(work)) if x.startswith('-L/mnt/DATA/') else x for x in command]
            run(command)
        set_platform(bridge/'libsystem_sim_kernel.dylib',7)
        if unchanged_bridge!={str(p.relative_to(bridge)):sha(p) for p in (bridge/'bridge').rglob('*') if p.is_file()}:raise ValueError('bulk bridge initializer changed')
        shutil.copyfile(ROOT/'native/filesystem_enumeration_bridge.c',bridge/'filesystem_enumeration_bridge.c')
        shutil.copyfile(bridge/'libsystem_sim_kernel.dylib',work/'libsystem_sim_kernel.dylib')
        contract['provider_changes']['libsystem_sim_kernel.dylib']=dict(old=sha(INPUT/'libsystem_sim_kernel.dylib'),new=sha(work/'libsystem_sim_kernel.dylib'))
        contract.update(bridge_source_sha256=BULK_BRIDGE_PIN,unchanged_bridge_inputs=unchanged_bridge,
            contract='actual checked descriptor entries, kernel64-bit cookies, exact bulk tuple, whole records/count/errors/EOF, canonical public export')
    if mixed:contract['contract']='FULLPATH composes common/type/extended attributes on the same held descriptor, retaining valid masks and unsupported omissions; bulk and identity backends unchanged'
    (work/('mixed-build.json' if mixed else 'bulk-build.json' if bulk else 'root-build.json' if directory_root else 'device-build.json')).write_text(json.dumps(contract,indent=2)+'\n')
    dest=OUT/'snapshot';shutil.copytree(INPUT,dest)
    modes={str(p.relative_to(INPUT)):p.stat().st_mode&0o111 for p in INPUT.rglob('*') if p.is_file()}
    for p in [dest,*dest.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    for name in contract['provider_changes']:shutil.copyfile(work/name,dest/name)
    shutil.copytree(work,dest/(label+'-build'));shutil.copytree(baseline,dest/(label+'-baseline'))
    shutil.copyfile(Path(__file__),dest/(label+'-builder.py'))
    handoff=json.loads((dest/'handoff.json').read_text())
    handoff.update(kind=kind,predecessor_snapshot_sha256=PIN,
                   rollback_snapshot=str(INPUT),rollback_snapshot_sha256=PIN,qualified_for_receiving=False)
    for name in contract['provider_changes']:handoff['provider_sha256'][name]=sha(dest/name)
    (dest/'handoff.json').write_text(json.dumps(handoff,indent=2)+'\n')
    changed=[name for name,digest in json.loads((INPUT/'snapshot.json').read_text())['files'].items() if sha(dest/name)!=digest]
    if set(changed)!=set(contract['provider_changes'])|{'handoff.json'}:raise ValueError('unexpected baseline payload replacement')
    manifest=json.loads((INPUT/'snapshot.json').read_text())
    manifest.update(kind=kind,predecessor_snapshot_sha256=PIN,qualified_for_receiving=False)
    manifest['files']={str(p.relative_to(dest)):sha(p) for p in sorted(dest.rglob('*')) if p.is_file() and p!=dest/'snapshot.json'}
    (dest/'snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for p in dest.rglob('*'):
        p.chmod(0o555 if p.is_dir() or modes.get(str(p.relative_to(dest)),p.stat().st_mode&0o111) else 0o444)
    dest.chmod(0o555);verify_snapshot(dest);verify_snapshot(INPUT)
    print(json.dumps(dict(snapshot=str(dest),snapshot_sha256=sha(dest/'snapshot.json'),contract=contract)))

def build_public_fstat():
    """Reuse the sealed canonical bridge recipe; no adapter/server rebuild."""
    if sha(PUBLIC_INPUT/'snapshot.json')!=PUBLIC_PIN:raise ValueError('public baseline changed')
    verify_snapshot(PUBLIC_INPUT)
    source_contract(ROOT/'native/filesystem_enumeration_bridge.c',PUBLIC_SOURCE_PIN)
    source_contract(ROOT/'native/filesystem.c',ROOT_SOURCE_PIN)
    PUBLIC_OUT.mkdir()
    work=PUBLIC_OUT/'build';shutil.copytree(PUBLIC_INPUT/'enumeration-build',work)
    for p in [work,*work.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    prior=json.loads((work/'build.json').read_text());old=str(Path(prior['commands'][0][-1]).parent)
    if sha(work/'libsystem_sim_kernel.dylib')!=sha(PUBLIC_INPUT/'libsystem_sim_kernel.dylib'):raise ValueError('bridge baseline differs')
    baseline=PUBLIC_OUT/'baseline';baseline.mkdir()
    shutil.copyfile(work/'libsystem_sim_kernel.dylib',baseline/'libsystem_sim_kernel.dylib')
    shutil.copyfile(PUBLIC_INPUT/'enumeration-source/filesystem_enumeration_bridge.c',baseline/'filesystem_enumeration_bridge.c')
    unchanged={str(p.relative_to(work)):sha(p) for p in (work/'bridge').rglob('*') if p.is_file()}
    provenance=json.loads((PUBLIC_INPUT/'directory-root-build/adapter-build.json').read_text())
    for name in ['clang-19','ld64.lld']:
        if sha(Path(shutil.which(name)).resolve())!=provenance['toolchain'][name]['sha256']:raise ValueError('qualified toolchain changed')
    commands=[]
    for command in prior['commands']:
        command=[arg.replace(old,str(work)) for arg in command]
        command=[('-L'+str(PUBLIC_INPUT)) if arg.startswith('-L/mnt/DATA/') else arg for arg in command]
        commands.append(command);subprocess.run(command,check=True)
    if len(commands)!=2:raise ValueError('exact canonical bridge recipe absent')
    set_platform(work/'libsystem_sim_kernel.dylib',7)
    if unchanged!={str(p.relative_to(work)):sha(p) for p in (work/'bridge').rglob('*') if p.is_file()}:raise ValueError('initializer/reexport inputs changed')
    shutil.copyfile(ROOT/'native/filesystem_enumeration_bridge.c',work/'filesystem_enumeration_bridge.c')
    contract=dict(input_snapshot_sha256=PUBLIC_PIN,commands=commands,source_sha256=sha(ROOT/'native/filesystem_enumeration_bridge.c'),
        unchanged_bridge_inputs=unchanged,baseline_sha256=sha(baseline/'libsystem_sim_kernel.dylib'),candidate_sha256=sha(work/'libsystem_sim_kernel.dylib'),
        abi='canonical Simulator fstat(int,void*) -> xsim_identity_fstat(fd,buffer,1);144 bytes; raw negative Darwin errno -> actual errno/public-1',
        adapters_unchanged={n:sha(PUBLIC_INPUT/n) for n in ['libxsim_kernel.dylib','libxsim_kernel_sim.dylib']})
    (work/'public-fstat-build.json').write_text(json.dumps(contract,indent=2)+'\n')
    dest=PUBLIC_OUT/'snapshot';shutil.copytree(PUBLIC_INPUT,dest)
    modes={str(p.relative_to(PUBLIC_INPUT)):p.stat().st_mode&0o111 for p in PUBLIC_INPUT.rglob('*') if p.is_file()}
    for p in [dest,*dest.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    shutil.copyfile(work/'libsystem_sim_kernel.dylib',dest/'libsystem_sim_kernel.dylib')
    shutil.copytree(work,dest/'public-fstat-build');shutil.copytree(baseline,dest/'public-fstat-baseline')
    shutil.copyfile(Path(__file__),dest/'public-fstat-builder.py')
    handoff=json.loads((dest/'handoff.json').read_text())
    handoff.update(kind='R52 canonical Simulator descriptor-backed fstat',predecessor_snapshot_sha256=PUBLIC_PIN,
        rollback_snapshot=str(PUBLIC_INPUT),rollback_snapshot_sha256=PUBLIC_PIN,qualified_for_receiving=False)
    handoff['provider_sha256']['libsystem_sim_kernel.dylib']=sha(dest/'libsystem_sim_kernel.dylib')
    (dest/'handoff.json').write_text(json.dumps(handoff,indent=2)+'\n')
    prior_manifest=json.loads((PUBLIC_INPUT/'snapshot.json').read_text())
    changed=[n for n,h in prior_manifest['files'].items() if sha(dest/n)!=h]
    if set(changed)!={'libsystem_sim_kernel.dylib','handoff.json'}:raise ValueError('unexpected provider change')
    manifest=dict(prior_manifest,kind='R52 canonical Simulator descriptor-backed fstat',predecessor_snapshot_sha256=PUBLIC_PIN,qualified_for_receiving=False)
    manifest['files']={str(p.relative_to(dest)):sha(p) for p in sorted(dest.rglob('*')) if p.is_file() and p!=dest/'snapshot.json'}
    (dest/'snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for p in dest.rglob('*'):p.chmod(0o555 if p.is_dir() or modes.get(str(p.relative_to(dest)),p.stat().st_mode&0o111) else 0o444)
    dest.chmod(0o555);verify_snapshot(dest);verify_snapshot(PUBLIC_INPUT)
    print(json.dumps(dict(snapshot=str(dest),snapshot_sha256=sha(dest/'snapshot.json'),contract=contract)))


def build_stat_family():
    """Replay the accepted R54 bridge recipe, retaining every other payload."""
    from tools.observe_native_getcwd import record
    source=MIXED_OUT/'snapshot'
    pin='83d46f4827e1e3f4dee86036922e6bda08a98e88db3f3775db98e4f291022cab'
    assert sha(source/'snapshot.json')==pin
    verify_snapshot(source)
    out=ROOT/'.cache/large/native-stat-family-device-v1'
    out.mkdir()
    work=out/'stat-family-build'
    shutil.copytree(source/'bulk-directory-build/bulk-bridge',work)
    for p in [work,*work.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    prior=json.loads((work/'public-fstat-build.json').read_text())
    old=str(Path(prior['commands'][0][-1]).parent)
    commands=[]
    for n,command in enumerate(prior['commands']):
        command=[x.replace(old,str(work)) for x in command]
        command=[('-L'+str(source)) if x.startswith('-L/mnt/DATA/') else x for x in command]
        commands.append(command);record(work,'command-'+str(n),command).check_returncode()
    set_platform(work/'libsystem_sim_kernel.dylib',7)
    shutil.copyfile(ROOT/'native/filesystem_enumeration_bridge.c',work/'filesystem_enumeration_bridge.c')
    # Build outside the destination, then publish only a fully hashed composition.
    dest=out/'snapshot';shutil.copytree(source,dest)
    modes={str(p.relative_to(source)):p.stat().st_mode&0o111 for p in source.rglob('*') if p.is_file()}
    for p in [dest,*dest.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    shutil.copyfile(work/'libsystem_sim_kernel.dylib',dest/'libsystem_sim_kernel.dylib')
    shutil.copytree(work,dest/'stat-family-build')
    handoff=json.loads((dest/'handoff.json').read_text())
    handoff.update(kind='coherent canonical Simulator stat family',predecessor_snapshot_sha256=pin,
        qualified_for_receiving=False,component_probe_required=True,
        limits=['Authored cwd qualification only; bootstrap must measure its original cfprefsd handler.',
                'Only fstatat flag 0x20 is supported; other flags truthfully return unsupported45.'])
    handoff['provider_sha256']['libsystem_sim_kernel.dylib']=sha(dest/'libsystem_sim_kernel.dylib')
    handoff['changed_role']=dict(role='libsystem_sim_kernel.dylib',old=sha(source/'libsystem_sim_kernel.dylib'),new=sha(dest/'libsystem_sim_kernel.dylib'))
    (dest/'handoff.json').write_text(json.dumps(handoff,indent=2)+'\n')
    receipt=dict(predecessor_snapshot=str(source),predecessor_snapshot_sha256=pin,
        host_install_mapping=handoff['host_install_mapping'],overlay_install_mapping=handoff['overlay_install_mapping'],
        provider_sha256={name:sha(dest/name) for name in handoff['provider_sha256']},
        commands=commands,changed_roles=['libsystem_sim_kernel.dylib'],
        original_apple_image_sha256='e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29',
        receiving_requires='Verify all manifest payload hashes/modes; install only top-level mapped roles in own new prefix; independently measure original handler.')
    (dest/'installation-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    manifest=json.loads((source/'snapshot.json').read_text())
    manifest.update(kind=handoff['kind'],predecessor_snapshot_sha256=pin,qualified_for_receiving=False)
    manifest['files']={str(p.relative_to(dest)):sha(p) for p in sorted(dest.rglob('*')) if p.is_file() and p!=dest/'snapshot.json'}
    (dest/'snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for p in dest.rglob('*'):p.chmod(0o555 if p.is_dir() or modes.get(str(p.relative_to(dest)),p.stat().st_mode&0o111) else 0o444)
    dest.chmod(0o555);verify_snapshot(dest)
    print(json.dumps(dict(snapshot=str(dest),sha256=sha(dest/'snapshot.json'))))


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group();g.add_argument('--directory-root',action='store_true');g.add_argument('--public-fstat',action='store_true');g.add_argument('--bulk-directory',action='store_true');g.add_argument('--mixed-fullpath',action='store_true');g.add_argument('--stat-family',action='store_true')
    args=p.parse_args()
    if args.stat_family:build_stat_family()
    elif args.public_fstat:build_public_fstat()
    else:main(args.directory_root,args.bulk_directory,args.mixed_fullpath)
