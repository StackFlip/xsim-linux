#!/usr/bin/env python3
"""Authenticate the complete volume handoff and run only bootstrap's composition."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import receive_bootstrap_resource_identifier as base
c=base.c
DATA=c.LARGE
OUT=DATA/'bootstrap-volume-attributes-receiving-20261028-r1/artifacts'
PREPARED=DATA/'bootstrap-volume-attributes-receiving-20261028-r1/prepared'
HANDOFF=DATA/'native-lsd-volume-attributes-20261028-r1/handoff'
OUTER='fc6f5c0cb7379399d61276ec4766343539f987758ca0aba623781f2d4fa5c3d3'
PROVIDER='94d5b800c54b1e0211f74940300cbc2e047310d6501f89185fb64557d055368b'
ROLLBACK='800519f41d4518ce59237187e47c9b6b52e1530a6235a98aef82e7d9630c5e9a'
PREFIX=DATA/'bv1p'
ADAPTERS={'libxsim_kernel.dylib':'f2ef2d5ff487b3af90675251206ac2e6d249faa86d6838cb0350f273af2eaa85','libxsim_kernel_sim.dylib':'94f59b4fdca8e96c1d07f373b7e97aa899cda417d81fa4d02668cfc71ca8b7b5'}
SELF='/workspace/tools/receive_bootstrap_volume_attributes.py'
DEPENDENCIES=['tools/receive_bootstrap_resource_identifier.py','tools/run_bootstrap_lsd_user_container.py','tools/observe_bootstrap_container_result.py','tools/observe_lsd_registration.py','tools/observe_lsd_resource_identifier.py','tools/observe_lsd_volume_selection.py','tools/observer_mapped_image.py']

DESCRIPTOR_ROOT=DATA/'bootstrap-descriptor-filesystem-identity-20261030-r1'
POST_CANONICAL_OUT=DATA/'bootstrap-post-canonical-registration-20261030-r13/continuation-20261101/artifacts'
DESCRIPTOR_HANDOFF=DATA/'kernel-bootstrap-filesystem-identity-20261030/snapshot'

def binding_repair_mode():
    """Separate receiving paths; the coordinator supplies the immutable pin."""
    global DESCRIPTOR_ROOT,DESCRIPTOR_HANDOFF
    if '--mixed-fullpath' in sys.argv:
        assert '--canonical-receiving' in sys.argv
        DESCRIPTOR_ROOT=DATA/'bootstrap-mixed-fullpath-repair-receiving-20261030-r12'
        DESCRIPTOR_HANDOFF=DATA/'kernel-mixed-fullpath-repair-20261030-r54/snapshot'
        return
    if '--canonical-receiving' in sys.argv:
        DESCRIPTOR_ROOT=DATA/'bootstrap-canonical-resource-receiving-20261030-r11'
        DESCRIPTOR_HANDOFF=DATA/'kernel-truthful-device-identity-20261030-r50/snapshot'
        return
    DESCRIPTOR_ROOT=DATA/'bootstrap-filesystem-binding-repair-20261030-r3'
    DESCRIPTOR_HANDOFF=DATA/'kernel-bootstrap-filesystem-enumeration-20261030-r42/snapshot'
    if '--covered-mounts' in sys.argv:
        DESCRIPTOR_ROOT=DATA/'bootstrap-covered-mount-repair-receiving-20261030-r5'
        DESCRIPTOR_HANDOFF=DATA/'kernel-filesystem-visible-mounts-20261030-r44/snapshot'

def descriptor_mode(pin=None):
    """Select only the expressly authorized frozen experimental composition."""
    global OUT,PREPARED,PREFIX,PROVIDER,ADAPTERS
    OUT=DESCRIPTOR_ROOT/'artifacts';PREPARED=DESCRIPTOR_ROOT/'prepared'
    if '--table-producer' in sys.argv and '--binding-repair' not in sys.argv: OUT=DATA/'bootstrap-filesystem-table-producer-20261030-r2/artifacts'
    if '--count-error' in sys.argv: OUT=DATA/'bootstrap-enumeration-count-error-20261030-r4/artifacts'
    if '--file-resource' in sys.argv: OUT=DATA/'bootstrap-file-resource-identifier-20261030-r6/artifacts'
    if '--registration-origin' in sys.argv: OUT=DATA/'bootstrap-registration-error-origin-20261030-r7/artifacts'
    if '--registration-producer' in sys.argv: OUT=DATA/'bootstrap-registration-error-producer-20261030-r8/artifacts'
    if '--registration-data' in sys.argv: OUT=DATA/'bootstrap-registration-data-failure-20261030-r9/artifacts'
    if '--bundle-access-condition' in sys.argv: OUT=DATA/'bootstrap-bundle-access-condition-20261030-r10/artifacts'
    PREFIX=DATA/('bcr5p' if '--covered-mounts' in sys.argv else 'bfr3p' if '--binding-repair' in sys.argv else 'bdfip')
    if '--canonical-receiving' in sys.argv: PREFIX=DATA/'bcr11p';OUT=DESCRIPTOR_ROOT/'artifacts'
    if '--mixed-fullpath' in sys.argv: PREFIX=DATA/'bcr12p'
    # R13 reuses R12's prepared composition and prefix; only outputs move.
    if '--post-canonical' in sys.argv:
        assert '--mixed-fullpath' in sys.argv
        OUT=POST_CANONICAL_OUT
    receiving=None if pin is not None else json.loads((PREPARED/'receiving.json').read_text())
    if pin is None:pin=receiving['handoff']
    assert c.sha(DESCRIPTOR_HANDOFF/'snapshot.json')==pin
    manifest=json.loads((DESCRIPTOR_HANDOFF/'snapshot.json').read_text())
    assert manifest['source_snapshot_sha256']=='8f06def6b2bdbfe612063700327814ac25fd4976fbeefa5f92789c5ac7bd0053'
    assert {str(p.relative_to(DESCRIPTOR_HANDOFF)) for p in DESCRIPTOR_HANDOFF.rglob('*') if p.is_file()}==set(manifest['files'])|{'snapshot.json'}
    assert all(c.sha(DESCRIPTOR_HANDOFF/n)==h for n,h in manifest['files'].items())
    if '--covered-mounts' in sys.argv:
        assert pin==('83d46f4827e1e3f4dee86036922e6bda08a98e88db3f3775db98e4f291022cab' if '--mixed-fullpath' in sys.argv else 'b35ad03b595e83ecfcaa029716b32141f319338690e25edbb9e3109ed8dad28b' if '--canonical-receiving' in sys.argv else '373d7d575bff5acccca276d306d253bf047fe5e64d5f5630ba418e4948567990')
        import stat
        assert all(stat.S_IMODE((DESCRIPTOR_HANDOFF/n).stat().st_mode)==int(mode,8) for n,mode in manifest['modes'].items())
        if '--mixed-fullpath' in sys.argv:
            modes= c.ROOT/'.cache/evidence/kernel-mixed-fullpath-repair-20261030-r54/recipient-modes.json'
            assert c.sha(modes)=='612bb78c23627413700d9ca13efe0cc937fd29ba395968816c237d5c407682bb'
            rows=json.loads(modes.read_text())['payloads']
            assert set(rows)==set(manifest['files']) and len(rows)==1251
            assert all(row['sha256']==manifest['files'][n] and stat.S_IMODE((DESCRIPTOR_HANDOFF/n).stat().st_mode)==int(row['mode'],8) for n,row in rows.items())
    PROVIDER=pin if receiving is None else receiving['provider']
    for path in [DESCRIPTOR_HANDOFF,*DESCRIPTOR_HANDOFF.rglob('*')]:
        assert not path.is_symlink() and not path.stat().st_mode & 0o222,str(path)
    assert manifest['files']['darlingserver']=='71be144d94ad318d0a9167bdf69cdc5b3eb127f19dbf24df2478601fe74459da'
    ADAPTERS={n:manifest['files'][n] for n in ('libxsim_kernel.dylib','libxsim_kernel_sim.dylib','darlingserver',*(['libsystem_sim_kernel.dylib'] if '--mixed-fullpath' in sys.argv else []))}
    return manifest

def cold_prefix_clone_command(source,destination):
    """Copy runtime state and metadata, leaving cold historical log contents."""
    script="""import pathlib,subprocess,sys
source,destination=sys.argv[1:]
pathlib.Path(destination).mkdir()
producer=subprocess.Popen(['tar','-C',source,'--exclude=./private/var/log/*','-cf','-','.'],stdout=subprocess.PIPE)
consumer=subprocess.run(['tar','-C',destination,'-xpf','-'],stdin=producer.stdout)
producer.stdout.close()
assert producer.wait()==0 and consumer.returncode==0
"""
    return c.DOCKER+['python3','-c',script,str(source),str(destination)]


def prepare_descriptor(pin):
    manifest=descriptor_mode(pin)
    resuming=PREPARED.exists()
    if resuming:assert not (PREPARED/'receiving.json').exists() and (OUT/('clone-'+PREFIX.name+'.json')).exists()
    else:assert not PREFIX.exists()
    old=DATA/('bootstrap-filesystem-binding-repair-20261030-r3/prepared' if '--covered-mounts' in sys.argv else 'bootstrap-volume-attributes-receiving-20261028-r1/prepared')
    source_prefix=DATA/('bfr3p' if '--covered-mounts' in sys.argv else 'bv1p')
    if '--canonical-receiving' in sys.argv:
        old=DATA/'bootstrap-covered-mount-repair-receiving-20261030-r5/prepared'
        source_prefix=DATA/'bcr5p'
    state=json.loads((old/'candidate-state.json').read_text())
    # Only frozen receiving bytes are eligible; all installed roles are explicit.
    for name in state['providers']:assert name in manifest['files']
    PREPARED.mkdir(parents=True,exist_ok=resuming);OUT.mkdir(parents=True,exist_ok=True)
    c.OUT=OUT
    def relocate(v):
        if isinstance(v,str):return v.replace(str(old),str(PREPARED)).replace(str(source_prefix),str(PREFIX))
        if isinstance(v,list):return [relocate(x) for x in v]
        if isinstance(v,dict):return {k:relocate(x) for k,x in v.items()}
        return v
    for src,dst in [(source_prefix,PREFIX),(Path(str(source_prefix)+'-bridge'),Path(str(PREFIX)+'-bridge'))]:
        label='clone-'+dst.name
        if resuming and dst.exists():
            receipt=OUT/(label+'.json')
            assert receipt.exists() and json.loads(receipt.read_text())['exit_code']==0,'incomplete clone must be preserved before retry'
            continue
        while (OUT/(label+'.json')).exists():label+='-retry'
        command=cold_prefix_clone_command(src,dst) if '--covered-mounts' in sys.argv else c.DOCKER+['cp','-a','--reflink=always',str(src),str(dst)]
        c.run(label,command)
    marker=PREFIX/'.init.pid'
    if marker.exists():
        if '--canonical-receiving' in sys.argv:
            previous=candidate_marker_lifetime(OUT,old,str(source_prefix))
            assert previous and int(marker.read_text())==previous['pid']
            assert marker.read_bytes()==(source_prefix/'.init.pid').read_bytes()
            current=next((p for p in c.census() if p['pid']==previous['pid'] and p['start']==previous['start']),None)
            assert current is None or current['state']=='Z','source prefix still live'
            c.save(OUT/'clone-source-marker.json',dict(source_prefix=str(source_prefix),process=previous,raw=marker.read_text(),new_prefix=str(PREFIX)))
            marker.rename(OUT/'clone-source-init.pid')
        else:marker.rename(PREFIX/'.init.pid.retained-copy')
    for name in ('overlay','configuration','device'):
        if resuming and name!='device' and (PREPARED/name).exists():continue
        if name=='device':
            if (PREPARED/name).exists():(PREPARED/name).rename(PREPARED/'device-retained-partial')
            c.run('clone-device-root',c.DOCKER+['cp','-a','--reflink=always',str(old/name),str(PREPARED/name)])
        else:c.run('clone-'+name,['cp','-a','--reflink=always',str(old/name),str(PREPARED/name)])
    for original in (old/'overlay').rglob('*'):
        if original.is_symlink():
            target=Path(os.path.normpath(str(original.parent/os.readlink(original))))
            link=PREPARED/'overlay'/original.relative_to(old/'overlay')
            link.unlink();link.symlink_to(os.path.relpath(target,link.parent))
    # The public-route adapter depends on its frozen base companions.
    for name in ('libxsim_kernel.dylib','libxsim_kernel_base.dylib'):
        target=PREPARED/'overlay/usr/lib/system'/name
        if target.exists() or target.is_symlink():target.unlink()
        source='libxsim_kernel_sim.dylib' if name=='libxsim_kernel.dylib' else 'libxsim_kernel_base_sim.dylib'
        shutil.copyfile(DESCRIPTOR_HANDOFF/source,target);target.chmod(0o444)
    extra=[]
    if '--binding-repair' in sys.argv:
        mapping=json.loads((DESCRIPTOR_HANDOFF/'handoff.json').read_text())
        assert mapping['host_install_mapping']=={**c.PATHS,'libxsim_kernel_base.dylib':'/usr/libexec/darling/usr/lib/system/libxsim_kernel_base.dylib'}
        assert mapping['overlay_install_mapping']=={'libsystem_sim_kernel.dylib':'usr/lib/system/libsystem_sim_kernel.dylib','libxsim_kernel_base_sim.dylib':'usr/lib/system/libxsim_kernel_base.dylib','libxsim_kernel_sim.dylib':'usr/lib/system/libxsim_kernel.dylib'}
        for name,destination in mapping['overlay_install_mapping'].items():
            assert mapping['provider_sha256'][name]==manifest['files'][name]
            target=PREPARED/'overlay'/destination
            if target.exists() or target.is_symlink():target.unlink()
            shutil.copy2(DESCRIPTOR_HANDOFF/name,target)
        extra=['handoff.json']
    provider=PREPARED/'provider';provider.mkdir()
    for name in (*state['providers'],'libxsim_kernel_base.dylib','libxsim_kernel_base_sim.dylib',*extra):
        shutil.copy2(DESCRIPTOR_HANDOFF/name,provider/name)
    shutil.copy2(DESCRIPTOR_HANDOFF/'snapshot.json',provider/'handoff-snapshot.json')
    base.freeze(provider,dict(kind='Experimental bootstrap frozen handoff receiving',handoff_sha256=pin,qualified_for_receiving=False))
    for path in (PREPARED/'configuration').rglob('*'):
        if path.suffix=='.plist':path.write_bytes(plistlib.dumps(relocate(plistlib.loads(path.read_bytes())),sort_keys=False))
        elif path.suffix=='.json':c.save(path,relocate(json.loads(path.read_text())))
    if '--canonical-receiving' in sys.argv:
        for path in (PREPARED/'configuration').rglob('*'):
            if path.suffix=='.plist':path.write_bytes(plistlib.dumps(canonical_roots(plistlib.loads(path.read_bytes()),old,PREPARED),sort_keys=False))
            elif path.suffix=='.json':c.save(path,canonical_roots(json.loads(path.read_text()),old,PREPARED))
    spec=relocate(json.loads((old/'run-spec.json').read_text()))
    spec.update(manifest_sha256=c.sha(PREPARED/'configuration/manifest.json'),job_sha256=c.sha(PREPARED/'configuration/jobs/com.apple.lsd.plist'))
    c.save(PREPARED/'run-spec.json',spec)
    state=relocate(state);state.update(source_snapshot=str(provider),source_snapshot_sha256=c.sha(provider/'snapshot.json'))
    state['providers']={n:manifest['files'][n] for n in state['providers']}
    c.save(PREPARED/'candidate-state.json',state)
    source=PREPARED/'dependencies';source.mkdir()
    for name in DEPENDENCIES:
        path=source/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(c.ROOT/name,path)
    base.freeze(source,dict(kind='Descriptor receiving dependencies'))
    c.save(PREPARED/'receiving.json',dict(provider=c.sha(provider/'snapshot.json'),handoff=pin,prefix=str(PREFIX),experimental=True,coverage_qualified=False))


def canonical_roots(value,previous,prepared):
    """Keep LS's runtime identity while the loader uses the new provider root."""
    if isinstance(value,list):return [canonical_roots(v,previous,prepared) for v in value]
    if not isinstance(value,dict):return value
    result={k:canonical_roots(v,previous,prepared) for k,v in value.items()}
    for key in ('SIMULATOR_ROOT','IPHONE_SIMULATOR_ROOT','SimulatorRuntimeRoot'):
        if key in result and isinstance(result[key],str):result[key]=result[key].replace(str(prepared/'overlay'),str(previous/'overlay'))
    return result


def correct_canonical_roots():
    """Correct only authored configuration after R11's measured URL mismatch."""
    assert '--canonical-receiving' in sys.argv and PREFIX==DATA/'bcr11p'
    assert c.sha(PREPARED/'provider/snapshot.json')==json.loads((PREPARED/'receiving.json').read_text())['provider']
    old=DATA/'bootstrap-covered-mount-repair-receiving-20261030-r5/prepared'
    backup=PREPARED.parent/'configuration-before-root-correction'
    shutil.copytree(PREPARED/'configuration',backup)
    shutil.copy2(PREPARED/'run-spec.json',backup/'run-spec.json')
    before={str(p.relative_to(PREPARED/'configuration')):c.sha(p) for p in (PREPARED/'configuration').rglob('*') if p.is_file()}
    for path in (PREPARED/'configuration').rglob('*'):
        if path.suffix=='.plist':path.write_bytes(plistlib.dumps(canonical_roots(plistlib.loads(path.read_bytes()),old,PREPARED),sort_keys=False))
        elif path.suffix=='.json':c.save(path,canonical_roots(json.loads(path.read_text()),old,PREPARED))
    manifest_path=PREPARED/'configuration/manifest.json';manifest=json.loads(manifest_path.read_text())
    for name in manifest.get('generated_files',{}):
        path=PREPARED/'configuration'/name
        if path.is_file():manifest['generated_files'][name]=c.sha(path)
    c.save(manifest_path,manifest)
    spec=json.loads((PREPARED/'run-spec.json').read_text());spec.update(manifest_sha256=c.sha(manifest_path),job_sha256=c.sha(PREPARED/'configuration/jobs/com.apple.lsd.plist'))
    c.save(PREPARED/'run-spec.json',spec)
    after={str(p.relative_to(PREPARED/'configuration')):c.sha(p) for p in (PREPARED/'configuration').rglob('*') if p.is_file()}
    c.save(PREPARED.parent/'artifacts/root-correction.json',dict(reason='R11 run1 observed a new-overlay URL; Bootstrap Self/Child/SimulatorRuntimeRoot had remained relocated',before=before,after=after,backup=str(backup),prefix=str(PREFIX),provider_unchanged=c.sha(PREPARED/'provider/snapshot.json')))


def companion_files(reverse=False):
    """Restore independently captured host companion bytes and metadata."""
    import stat
    receipt=c.OUT/'companions-before.json'
    if reverse:
        rows=json.loads(receipt.read_text())
        for row in rows:
            path=Path(row['path'])
            assert c.sha(path)==row['installed_sha256']
            if row['existed']:
                shutil.copyfile(row['backup'],path);os.chown(path,row['uid'],row['gid']);path.chmod(row['mode'])
                st=path.stat();assert c.sha(path)==row['sha256'] and (stat.S_IMODE(st.st_mode),st.st_uid,st.st_gid)==(row['mode'],row['uid'],row['gid'])
            else:path.unlink();assert not path.exists()
        c.save(c.OUT/'companions-restored.json',dict(passed=True,rows=rows))
        return
    rows=[]
    for name in ('libxsim_kernel_base.dylib',):
        path=Path('/usr/libexec/darling/usr/lib/system')/name
        assert not path.is_symlink()
        row=dict(path=str(path),existed=path.exists(),installed_sha256=c.sha(DESCRIPTOR_HANDOFF/name))
        if path.exists():
            st=path.stat();backup=c.OUT/('retained-'+name);shutil.copyfile(path,backup)
            row.update(sha256=c.sha(path),mode=stat.S_IMODE(st.st_mode),uid=st.st_uid,gid=st.st_gid,backup=str(backup))
        rows.append(row)
    c.save(receipt,rows)
    for row in rows:
        path=Path(row['path']);shutil.copyfile(DESCRIPTOR_HANDOFF/path.name,path);path.chmod(0o444)
        assert c.sha(path)==row['installed_sha256']


def authenticate(path=HANDOFF):
    assert c.sha(path/'snapshot.json')==OUTER
    manifest=json.loads((path/'snapshot.json').read_text())
    actual={str(p.relative_to(path)) for p in path.rglob('*') if p.is_file()}
    assert actual==set(manifest['files'])|{'snapshot.json'}
    assert all(c.sha(path/name)==pin for name,pin in manifest['files'].items())
    for p in [path,*path.rglob('*')]:
        assert not p.is_symlink() and not p.stat().st_mode & 0o222,str(p)
    receiving=json.loads((path/'receiving.json').read_text())
    assert receiving['provider_snapshot_sha256']==PROVIDER
    assert receiving['rollback_snapshot_sha256']==receiving['base_composition']==ROLLBACK
    assert receiving['pair_identical']==ADAPTERS
    provider=base.complete(path/'provider',PROVIDER)
    rollback=base.complete(path/'rollback',ROLLBACK)
    assert all(provider['files'][n]==h for n,h in ADAPTERS.items())
    return manifest,provider,rollback

def prepare():
    _,provider,rollback=authenticate()
    assert not PREPARED.exists() and not PREFIX.exists()
    old=DATA/'bootstrap-platform-return-20261028-r1/prepared'
    state=json.loads((old/'candidate-state.json').read_text())
    assert state['source_snapshot_sha256']==ROLLBACK
    for name in state['providers']:
        assert rollback['files'][name]==state['providers'][name]
        if name not in ADAPTERS:assert provider['files'][name]==rollback['files'][name]
    PREPARED.mkdir(parents=True)
    c.OUT=OUT;OUT.mkdir(parents=True,exist_ok=True)
    shutil.copytree(HANDOFF,PREPARED/'received-handoff')
    shutil.copytree(HANDOFF/'provider',PREPARED/'provider')
    shutil.copytree(HANDOFF/'rollback',PREPARED/'rollback')
    def relocate(v):
        if isinstance(v,str):return v.replace(str(old),str(PREPARED)).replace(str(DATA/'bprp'),str(PREFIX))
        if isinstance(v,list):return [relocate(x) for x in v]
        if isinstance(v,dict):return {k:relocate(x) for k,x in v.items()}
        return v
    for src,dst in [(DATA/'bprp',PREFIX),(DATA/'bprp-bridge',Path(str(PREFIX)+'-bridge'))]:
        c.run('clone-'+dst.name,['cp','-a','--reflink=always',str(src),str(dst)])
    marker=PREFIX/'.init.pid'
    if marker.exists():marker.rename(PREFIX/'.init.pid.retained-copy')
    for name in ('overlay','configuration','device'):
        c.run('clone-'+name,['cp','-a','--reflink=always',str(old/name),str(PREPARED/name)])
    for original in (old/'overlay').rglob('*'):
        if original.is_symlink():
            target=Path(os.path.normpath(str(original.parent/os.readlink(original))))
            link=PREPARED/'overlay'/original.relative_to(old/'overlay')
            link.unlink();link.symlink_to(os.path.relpath(target,link.parent))
    adapter=PREPARED/'overlay/usr/lib/system/libxsim_kernel.dylib'
    adapter.unlink();shutil.copyfile(PREPARED/'provider/libxsim_kernel_sim.dylib',adapter)
    for p in (PREPARED/'configuration').rglob('*'):
        if p.suffix=='.plist':p.write_bytes(plistlib.dumps(relocate(plistlib.loads(p.read_bytes())),sort_keys=False))
        elif p.suffix=='.json':c.save(p,relocate(json.loads(p.read_text())))
    spec=relocate(json.loads((old/'run-spec.json').read_text()))
    spec.update(manifest_sha256=c.sha(PREPARED/'configuration/manifest.json'),job_sha256=c.sha(PREPARED/'configuration/jobs/com.apple.lsd.plist'))
    c.save(PREPARED/'run-spec.json',spec)
    state=relocate(state);state.pop('platform_guard',None)
    state.update(source_snapshot=str(PREPARED/'provider'),source_snapshot_sha256=PROVIDER)
    state['providers'].update(ADAPTERS)
    c.save(PREPARED/'candidate-state.json',state)
    source=PREPARED/'dependencies';source.mkdir()
    for name in DEPENDENCIES:
        p=source/name;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(c.ROOT/name,p)
    base.freeze(source,dict(kind='Unchanged receiving dependencies'))
    c.save(PREPARED/'receiving.json',dict(outer=OUTER,provider=PROVIDER,rollback=ROLLBACK,prefix=str(PREFIX),dependencies=c.sha(source/'snapshot.json')))

def guard(state):
    if Path(c.CANDIDATE_STATE)==DATA/'bootstrap-filesystem-interposition-20261029-r1/staging5/candidate-state.json':
        staged=DATA/'bootstrap-filesystem-interposition-20261029-r1'
        selection=json.loads((staged/'loader-selection.json').read_text())
        assert c.sha(PREPARED/'candidate-state.json')==selection['base_state_sha256']
        assert Path(c.CANDIDATE_STATE)==staged/'staging5/candidate-state.json'
        assert c.sha(c.CANDIDATE_STATE)==selection['staged_state_sha256']
        assert state==json.loads(Path(c.CANDIDATE_STATE).read_text())
    else:assert Path(c.CANDIDATE_STATE)==PREPARED/'candidate-state.json'
    assert state['names']['prefix']==str(PREFIX)
    assert state['source_snapshot_sha256']==PROVIDER
    base.complete(Path(state['source_snapshot']),PROVIDER)
    assert all(state['providers'][n]==h for n,h in ADAPTERS.items())
    return True

def candidate_marker_lifetime(output, prepared, prefix):
    """Include this prefix's preceding receiving run without relaxing identity."""
    marker=Path(prefix)/'.init.pid'
    if not marker.exists():return None
    pid=int(marker.read_text().strip())
    paths=[prepared/'candidate-owner.stdout', *output.parent.glob('run*/candidate-owner.stdout'),
           *(DATA/'bootstrap-volume-attributes-receiving-20261028-r1/artifacts').glob('run*/candidate-owner.stdout'),
           *(DATA/'bootstrap-zero-fsid-consumer-20261028-r1/artifacts').glob('run*/candidate-owner.stdout'),
           *(DATA/'bootstrap-runtime-mount-identity-20261028-r1/artifacts').glob('run*/candidate-owner.stdout'),
           *(DATA/'bootstrap-filesystem-lifetime-routing-20261029-r1/artifacts').glob('run*/candidate-owner.stdout'),
           *(DATA/'bootstrap-filesystem-interposition-20261029-r1/artifacts').glob('run*/candidate-owner.stdout'),
           *(DATA/'bootstrap-stat-device-route-20261029-r1/artifacts').glob('run*/candidate-owner.stdout'),
           *(DATA/'bootstrap-file-resource-identifier-20261030-r6/artifacts').glob('run*/candidate-owner.stdout'),
           *(DATA/'bootstrap-registration-error-origin-20261030-r7/artifacts').glob('run*/candidate-owner.stdout'),
           *(DATA/'bootstrap-registration-error-producer-20261030-r8/artifacts').glob('run*/candidate-owner.stdout'),
           *(DATA/'bootstrap-bundle-access-condition-20261030-r10/artifacts').glob('run*/candidate-owner.stdout'),
           *(DATA/'bootstrap-registration-data-failure-20261030-r9/artifacts').glob('run*/candidate-owner.stdout'),
           *(DESCRIPTOR_ROOT/'artifacts').glob('run*/candidate-owner.stdout')]
    matches=[]
    for path in dict.fromkeys(paths):
        if not path.exists():continue
        process=json.loads(path.read_text())['server'][0]
        if process['pid']==pid and process['argv'][1]==prefix:matches.append(process)
    assert len(matches)==1,'candidate marker lacks unique measured lifetime'
    return matches[0]


def install_routing():
    descriptor_active=PREPARED==DESCRIPTOR_ROOT/'prepared' or '--descriptor-identity' in sys.argv
    for name in DEPENDENCIES:
        assert c.sha(c.ROOT/name)==c.sha(PREPARED/'dependencies'/name),'dependency drift: '+name
    if descriptor_active:
        original_action=c.container_action
        def action(operation,role):
            if operation=='install' and role=='candidate':companion_files()
            result=original_action(operation,role)
            if operation=='install' and role=='accepted':companion_files(reverse=True)
            return result
        c.container_action=action
    c.pinned_platform_state=guard
    c.candidate_marker_lifetime=candidate_marker_lifetime
    run=c.run
    def routed(label,command,*args,**kwargs):
        command=[(SELF if command[0]=='docker' else str(Path(__file__).resolve())) if str(v) in (str(c.ROOT/'tools/run_bootstrap_lsd_user_container.py'),'/workspace/tools/run_bootstrap_lsd_user_container.py',SELF) else v for v in command]
        if descriptor_active and SELF in command and '--descriptor-identity' not in command:command.append('--descriptor-identity')
        if '--table-producer' in sys.argv and (SELF in command or '/workspace/tools/observe_bootstrap_stat_route.py' in command):command.append('--table-producer')
        if '--file-resource' in sys.argv and (SELF in command or '/workspace/tools/observe_bootstrap_stat_route.py' in command):command.append('--file-resource')
        if '--registration-origin' in sys.argv and (SELF in command or '/workspace/tools/observe_bootstrap_stat_route.py' in command):command.append('--registration-origin')
        if '--registration-producer' in sys.argv and (SELF in command or '/workspace/tools/observe_bootstrap_stat_route.py' in command):command.append('--registration-producer')
        if '--canonical-receiving' in sys.argv and (SELF in command or '/workspace/tools/observe_bootstrap_stat_route.py' in command):command.append('--canonical-receiving')
        if '--mixed-fullpath' in sys.argv and (SELF in command or '/workspace/tools/observe_bootstrap_stat_route.py' in command):command.append('--mixed-fullpath')
        if '--post-canonical' in sys.argv and (SELF in command or '/workspace/tools/observe_bootstrap_stat_route.py' in command):command.append('--post-canonical')
        if '--bundle-access-condition' in sys.argv and (SELF in command or '/workspace/tools/observe_bootstrap_stat_route.py' in command):command.append('--bundle-access-condition')
        if '--registration-data' in sys.argv and (SELF in command or '/workspace/tools/observe_bootstrap_stat_route.py' in command):command.append('--registration-data')
        if '--covered-mounts' in sys.argv and (SELF in command or '/workspace/tools/observe_bootstrap_stat_route.py' in command):command.append('--covered-mounts')
        if '--count-error' in sys.argv and (SELF in command or '/workspace/tools/observe_bootstrap_stat_route.py' in command):command.append('--count-error')
        if '--binding-repair' in sys.argv and (SELF in command or '/workspace/tools/observe_bootstrap_stat_route.py' in command):command.append('--binding-repair')
        return run(label,command,*args,**kwargs)
    c.run=routed

def publish_completion(directory):
    directory=Path(directory)
    validation=json.loads((directory/'observer-detach-validation.json').read_text())
    if not validation.get('completed'):return False
    assert validation['validated'] and validation['tracer_pid']==0
    shutil.copyfile(directory/'user-resource.stdout',directory/'registration-observer.stdout')
    return True


def execute():
    import threading
    if '--filesystem-route' in sys.argv:
        lifetime=json.loads((DATA/'bootstrap-filesystem-lifetime-routing-20261029-r1/lifetime2/lifetime.json').read_text())
        assert lifetime[-1]['mountinfo_equal'] and lifetime[-2]['keeper_wait'][1]==0,'disposable cleanup incomplete'
    attempt=next((flag[2:].replace('attempt','run') for flag in sys.argv if flag in ('--attempt2','--attempt3','--attempt4','--attempt5')), 'run1')
    c.OUT=OUT/attempt;c.OUT.mkdir(exist_ok=False)
    c.CANDIDATE_STATE=(DATA/'bootstrap-filesystem-interposition-20261029-r1/staging5/candidate-state.json' if '--filesystem-interpose' in sys.argv else PREPARED/'candidate-state.json')
    c.POWER=DATA/'bootstrap-lsd-user-container-20261028-r1/power.sock'
    c.PARENT_START_OBSERVATION=True;c.CONTAINER_RESULT=True;c.LIVE_RUNTIME=True
    c.POST_HELPER_SECONDS=660;c.RESOURCE_IDENTIFIER=True
    source=c.OUT/'executed-source';source.mkdir()
    for name in (['tools/observe_bootstrap_stat_route.py','tests/test_bootstrap_stat_route_observer.py'] if '--stat-route' in sys.argv else [])+(['tools/qualify_bootstrap_filesystem_interpose.py','tools/filesystem_interpose_counter.c','tools/filesystem_interpose_fixture.c','tests/test_bootstrap_filesystem_interpose.py','tests/test_filesystem_interpose_routing.py'] if '--filesystem-interpose' in sys.argv else [])+(['tools/observe_bootstrap_filesystem_route.py','tests/test_bootstrap_filesystem_route_observer.py'] if '--filesystem-route' in sys.argv or '--filesystem-interpose' in sys.argv else [])+(['tools/inspect_runtime_mount_identity.py','tests/test_runtime_mount_identity_receipts.py'] if '--mount-identity' in sys.argv else [])+(['tools/observe_bootstrap_zero_fsid.py','tests/test_bootstrap_zero_fsid_observer.py'] if '--zero-fsid' in sys.argv else [])+['tools/receive_bootstrap_volume_attributes.py','tools/observe_bootstrap_volume_attributes.py','tests/test_bootstrap_volume_attributes_receiving.py','tests/test_bootstrap_volume_attributes_observer.py']:
        destination=source/name;destination.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(c.ROOT/name,destination)
    base.freeze(source,dict(kind='Exact owned volume execution sources'))
    c.run('entry-owner',c.inner('inspect'))
    c.run('stage-runtime',c.inner('stage-runtime','candidate'))
    errors=[]
    def observe():
        try:
            c.run('volume-observation',c.DOCKER+['python3','-B',('/workspace/tools/observe_bootstrap_stat_route.py' if '--stat-route' in sys.argv else '/workspace/tools/observe_bootstrap_filesystem_route.py' if '--filesystem-route' in sys.argv or '--filesystem-interpose' in sys.argv else '/workspace/tools/observe_bootstrap_zero_fsid.py' if '--zero-fsid' in sys.argv else '/workspace/tools/observe_bootstrap_volume_attributes.py'),str(c.OUT)]+(['--interpose'] if '--filesystem-interpose' in sys.argv else []),900)
            publish_completion(c.OUT)
        except BaseException as error:errors.append(repr(error))
    worker=threading.Thread(target=observe)
    worker.start()
    try:c.measure()
    finally:
        c.run('reverse-runtime',c.inner('reverse-runtime','candidate'),check=False)
        c.run('final-settled',['python3','-B',SELF,'--verify-restored']+c.control_options(),240,False)
        worker.join(30)
        c.save(c.OUT/'observer-thread.json',dict(alive=worker.is_alive(),errors=errors))
    if errors or worker.is_alive():raise RuntimeError(errors)

def summarize(directory):
    import struct
    directory=Path(directory)
    text=(directory/'user-resource.stdout').read_text()
    records=[json.loads(line.split('XSIM_REGISTRATION_RESULT ',1)[1]) for line in text.splitlines() if line.startswith('XSIM_REGISTRATION_RESULT ')]
    assert len(records)==1
    events=records[0]['events']
    selections=[]
    table=None
    for index,event in enumerate(events):
        if event['kind']=='preparation_table_return':table=bytes.fromhex(event['table']['bytes'])
        if event['kind']=='preparation_prepare_return':
            raw=bytes.fromhex(event.get('mount',{}).get('bytes','') or '')[:2168]
            matches=[] if table is None or len(raw)!=2168 else [i for i in range(len(table)//2168) if table[i*2168:(i+1)*2168]==raw]
            selections.append(dict(event=index,result=event['result_bool'],matches=matches,row_bytes=raw.hex(),
                mount=raw[88:1112].split(b'\0')[0].decode(errors='replace'),fsid=list(struct.unpack_from('<ii',raw,48)) if len(raw)>=56 else None))
    kinds=['preparation_mount_attributes','preparation_mount_attributes_return','lower_adapter','lower_raw','lower_linux','lower_linux_return','preparation_failure','preparation_prepare_return','volume_getter','preparation_mount_return','preparation_mount_written','volume_producer','volume_producer_return','returned']
    summary=dict(outcome=records[0]['outcome'],error=records[0]['error'],selections=selections,
        events=[dict(index=i,**e) for i,e in enumerate(events) if e['kind'] in kinds])
    c.save(directory/'measured-summary.json',summary)
    print(json.dumps(dict(outcome=summary['outcome'],error=summary['error'],selections=selections,counts={k:sum(e['kind']==k for e in events) for k in kinds})))


def independent():
    import stat
    c.OUT=OUT/('independent-closing' if '--closing' in sys.argv else 'independent');c.OUT.mkdir(exist_ok=False)
    c.run('owner',c.inner('inspect'))
    accepted=c.owned_state('accepted')
    assert accepted['names']['prefix']==str(DATA/'bootstrap-r45-prefix')
    c.run('mach',c.DOCKER+['env','DPREFIX='+accepted['names']['prefix'],'timeout','--kill-after=3','60','darling','shell','/bin/launchctl','list'])
    socket=DATA/'bootstrap-lsd-user-container-20261028-r1/power.sock'
    rows=[r for r in c.census() if r['argv'] and r['argv'][0]==str(DATA/'native-iokit-power-v68-provider-r1/production/iokit_power_bridge') and str(socket) in r['argv']]
    assert len(rows)==1
    bridge=rows[0];assert bridge['start'] and bridge['pid'] > 0
    digest=c.sha(Path('/proc')/str(bridge['pid'])/'exe')
    assert digest=='ad2695dfb6b9640fbb45cbadf453a3b1f1d4a01d85c48986ec25281f886466e0'
    st=socket.stat();assert stat.S_ISSOCK(st.st_mode)
    c.save(c.OUT/'bridge.json',dict(process=bridge,exe_sha256=digest,socket=str(socket),device=st.st_dev,inode=st.st_ino))
    c.run('owner-closing',c.inner('inspect'))


def recover_owned():
    """Restore existing bootstrap mounts/server after host shutdown, once."""
    import stat
    c.OUT=OUT/'recovery';c.OUT.mkdir(exist_ok=False)
    c.POWER=DATA/'bootstrap-lsd-user-container-20261028-r1/power.sock'
    c.run('container-inspect',['docker','inspect','xsim-bootstrap'])
    c.run('container-start',['docker','start','xsim-bootstrap'])
    # Refuse an already mounted namespace rather than stacking FUSE mounts.
    c.run('mount-precondition',c.DOCKER+['python3','-c',
        "from pathlib import Path; m=Path('/proc/self/mountinfo').read_text(); assert ' /ios-mount-root ' not in m and ' /mnt/DATA/xsim-linux-cache/runtime26-mount ' not in m"])
    for label,target in [('runtime','/ios-mount-root'),('host-view',str(DATA/'runtime26-mount'))]:
        c.run('mount-'+label,['docker','exec','--user','root','-d','xsim-bootstrap',str(DATA/'apfs-fuse/build/apfs-fuse'),'-o','ro,allow_other','/runtime-image.dmg',target])
        c.run('ready-'+label,c.DOCKER+['timeout','30','sh','-c',"while ! test -r '"+target+"/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/sbin/launchd_sim'; do sleep .1; done"],35)
    c.run('runtime-pins',c.DOCKER+['sha256sum','/runtime-image.dmg',str(c.RT/'sbin/launchd_sim'),str(c.RT/'usr/libexec/lsd')],180)
    c.run('archive-marker',c.inner('archive-marker'))
    binary=DATA/'native-iokit-power-v68-provider-r1/production/iokit_power_bridge'
    c.run('bridge-launch',['systemd-run','--user','--unit=xsim-bootstrap-stat-route-r1','--property=KillMode=process',str(binary),'--socket',str(c.POWER),'--log',str(c.OUT/'power.jsonl'),'--owner','bootstrap'])
    import time
    time.sleep(1)
    assert stat.S_ISSOCK(c.POWER.stat().st_mode)
    c.start('accepted','recovered')
    c.run('owner-recovered',c.inner('inspect'))


def main():
    global OUT
    if '--binding-repair' in sys.argv:binding_repair_mode()
    if '--descriptor-identity' in sys.argv:
        if '--prepare' in sys.argv:return prepare_descriptor(next(v.split('=',1)[1] for v in sys.argv if v.startswith('--handoff-sha=')))
        descriptor_mode()
    elif '--stat-route' in sys.argv:OUT=DATA/'bootstrap-stat-device-route-20261029-r1/artifacts'
    elif '--filesystem-interpose' in sys.argv:OUT=DATA/'bootstrap-filesystem-interposition-20261029-r1/artifacts'
    elif '--filesystem-route' in sys.argv:OUT=DATA/'bootstrap-filesystem-lifetime-routing-20261029-r1/artifacts'
    elif '--mount-identity' in sys.argv:OUT=DATA/'bootstrap-runtime-mount-identity-20261028-r1/artifacts'
    elif '--zero-fsid' in sys.argv:OUT=DATA/'bootstrap-zero-fsid-consumer-20261028-r1/artifacts'
    if '--correct-canonical-roots' in sys.argv:return correct_canonical_roots()
    if '--recover-owned' in sys.argv:return recover_owned()
    if '--prepare' in sys.argv:return prepare()
    if '--independent' in sys.argv:return independent()
    if '--summarize' in sys.argv:return summarize(sys.argv[-1])
    install_routing()
    if '--execute' in sys.argv:return execute()
    sys.argv=[v for v in sys.argv if v not in ('--zero-fsid','--mount-identity','--filesystem-route','--filesystem-interpose','--stat-route','--descriptor-identity','--table-producer','--binding-repair','--count-error','--covered-mounts','--file-resource','--registration-origin','--registration-producer','--registration-data','--bundle-access-condition','--canonical-receiving','--mixed-fullpath','--post-canonical')]
    return c.main()
if __name__=='__main__':main()
