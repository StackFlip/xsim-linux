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
           *(DATA/'bootstrap-stat-device-route-20261029-r1/artifacts').glob('run*/candidate-owner.stdout')]
    matches=[]
    for path in dict.fromkeys(paths):
        if not path.exists():continue
        process=json.loads(path.read_text())['server'][0]
        if process['pid']==pid and process['argv'][1]==prefix:matches.append(process)
    assert len(matches)==1,'candidate marker lacks unique measured lifetime'
    return matches[0]


def install_routing():
    for name in DEPENDENCIES:
        assert c.sha(c.ROOT/name)==c.sha(PREPARED/'dependencies'/name),'dependency drift: '+name
    c.pinned_platform_state=guard
    c.candidate_marker_lifetime=candidate_marker_lifetime
    run=c.run
    def routed(label,command,*args,**kwargs):
        command=[(SELF if command[0]=='docker' else str(Path(__file__).resolve())) if str(v) in (str(c.ROOT/'tools/run_bootstrap_lsd_user_container.py'),'/workspace/tools/run_bootstrap_lsd_user_container.py',SELF) else v for v in command]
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
    if '--stat-route' in sys.argv:OUT=DATA/'bootstrap-stat-device-route-20261029-r1/artifacts'
    elif '--filesystem-interpose' in sys.argv:OUT=DATA/'bootstrap-filesystem-interposition-20261029-r1/artifacts'
    elif '--filesystem-route' in sys.argv:OUT=DATA/'bootstrap-filesystem-lifetime-routing-20261029-r1/artifacts'
    elif '--mount-identity' in sys.argv:OUT=DATA/'bootstrap-runtime-mount-identity-20261028-r1/artifacts'
    elif '--zero-fsid' in sys.argv:OUT=DATA/'bootstrap-zero-fsid-consumer-20261028-r1/artifacts'
    if '--recover-owned' in sys.argv:return recover_owned()
    if '--prepare' in sys.argv:return prepare()
    if '--independent' in sys.argv:return independent()
    if '--summarize' in sys.argv:return summarize(sys.argv[-1])
    install_routing()
    if '--execute' in sys.argv:return execute()
    sys.argv=[v for v in sys.argv if v not in ('--zero-fsid','--mount-identity','--filesystem-route','--filesystem-interpose','--stat-route')]
    return c.main()
if __name__=='__main__':main()
