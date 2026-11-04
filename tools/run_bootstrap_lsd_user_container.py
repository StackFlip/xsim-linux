#!/usr/bin/env python3
"""Owner-scoped reboot recovery and original lsd measurement.

Historical controllers are data references only. Every executed control path is
here or in an existing tracked tool. No Apple image is changed.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import time

LARGE = Path('/mnt/DATA/xsim-linux-cache')
OUT = LARGE / 'bootstrap-lsd-user-container-20261028-r1'
POWER = OUT / 'power.sock'
RESOURCE_IDENTIFIER = False
LIVE_RUNTIME = False
CANDIDATE_STATE = None
POST_HELPER_SECONDS = 660
PARENT_START_OBSERVATION = False
CLIENT_IDENTITY_OBSERVATION = False
CONTAINER_RESULT = False

OLD = LARGE / 'bootstrap-container-manager-startup-20261027-r1'
STATE = LARGE / 'bootstrap-lsd-post-getattrlist-20261026-r54/evidence'
ROOT = Path(__file__).resolve().parents[1]
RT = Path('/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
DOCKER = ['docker', 'exec', '--user', 'root', 'xsim-bootstrap']
PATHS = {'darlingserver':'/usr/bin/darlingserver', 'dyld':'/usr/libexec/darling/usr/lib/dyld',
         'mldr':'/usr/libexec/darling/usr/libexec/darling/mldr', 'host-launchd':'/usr/libexec/darling/sbin/launchd',
         **{n:'/usr/libexec/darling/usr/lib/system/'+n for n in ('libsystem_kernel.dylib','libsystem_pthread.dylib','libsystem_platform.dylib','libxsim_kernel.dylib')}}


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2)+'\n')


def run(label, command, timeout=120, check=True):
    started = time.time()
    with (OUT/(label+'.stdout')).open('x') as out, (OUT/(label+'.stderr')).open('x') as err:
        try:
            result = subprocess.run(command, stdout=out, stderr=err, timeout=timeout)
            code = result.returncode
        except subprocess.TimeoutExpired:
            code = 124
    receipt = dict(command=command, exit_code=code, started_unix=started,
                   elapsed_seconds=time.time()-started,
                   environment={key:os.environ.get(key) for key in ('PATH','PYTHONPATH','TMPDIR','XSIM_OBSERVER_TEST_CONTAINER','XSIM_OBSERVER_FIXTURE_EVIDENCE','XSIM_CONTAINER_REPLY_FIXTURE_ROOT','XSIM_PARENT_SIGNAL_ROUTE_TEST_ROOT')})
    for name in ('stdout','stderr'):
        path = OUT/(label+'.'+name)
        receipt[name] = str(path)
        receipt[name+'_sha256'] = sha(path)
    save(OUT/(label+'.json'), receipt)
    if check and code:
        raise RuntimeError(f'{label} exit {code}; see {receipt["stderr"]}')
    return receipt


def census():
    rows = []
    for p in Path('/proc').iterdir():
        if not p.name.isdigit():
            continue
        try:
            raw = (p/'stat').read_text(); fields = raw[raw.rindex(')')+2:].split()
            argv = [v.decode(errors='replace') for v in (p/'cmdline').read_bytes().split(b'\0') if v]
            status = (p/'status').read_text()
            rows.append(dict(pid=int(p.name), start=fields[19], state=fields[0], ppid=int(fields[1]),
                             argv=argv, comm=(p/'comm').read_text().strip(), status=status))
        except (FileNotFoundError, ProcessLookupError):
            pass
    return rows


def clear_marker(prefix, destination, processes, expected=None):
    marker = Path(prefix)/'.init.pid'
    if not marker.exists():
        return {'absent':True}
    st = marker.lstat()
    if not stat.S_ISREG(st.st_mode):
        raise ValueError('init marker is not regular')
    raw = marker.read_bytes()
    if not raw.strip().isdigit():
        raise ValueError('malformed init marker')
    pid = int(raw.strip())
    for process in processes:
        if process['pid']!=pid:continue
        if not (expected and expected['pid']==pid and process['start']==expected['start']
                and process['state']=='Z' and process['comm']=='darlingserver'):
            raise ValueError('retained init marker PID exists; preserve it')
    marker.rename(destination)
    return dict(stale_pid=pid, raw=raw.decode(), inode=st.st_ino, archived=str(destination))


def owned_state(role):
    path = CANDIDATE_STATE if role=='candidate' and CANDIDATE_STATE else STATE/('recovered-state.json' if role=='accepted' else 'candidate-owned-state.json')
    return json.loads(Path(path).read_text())


def inspect(role, quiet=False):
    s = owned_state(role)
    from tools.run_simulator_bootstrap import verify_snapshot
    from tools.replay_ui_snapshot import expected_installed_hashes
    manifest = verify_snapshot(Path(s['source_snapshot']))
    assert sha(Path(s['source_snapshot'])/'snapshot.json') == s['source_snapshot_sha256']
    expected = expected_installed_hashes(manifest, Path(s['names']['overlay']), True)
    assert {p:sha(p) for p in expected} == expected
    bridge = Path(s['names']['prefix']+'-bridge')
    assets = {str(p.relative_to(bridge)):sha(p) for p in bridge.rglob('*') if p.is_file()}
    assert assets == s['bridge_hashes']
    rows = census()
    servers = [p for p in rows if p['comm']=='darlingserver' and p['state']!='Z']
    originals = []
    tracers = []
    for p in rows:
        try:
            if '/RuntimeRoot/' in Path('/proc',str(p['pid']),'maps').read_text(): originals.append(p)
            if any(l.startswith('TracerPid:') and int(l.split()[1]) for l in p['status'].splitlines()): tracers.append(p)
        except FileNotFoundError: pass
    if quiet:
        assert not servers
    else:
        assert len(servers)==1 and servers[0]['argv'][1]==s['names']['prefix']
        assert sha(Path('/proc',str(servers[0]['pid']),'exe'))==s['providers']['darlingserver']
    assert not originals and not tracers
    accounts={}
    if servers:
        recipe=json.loads((OLD/'account-recipe.json').read_text())
        live=Path('/proc',str(servers[0]['pid']),'root/v')
        for name,value in recipe['files'].items():
            path=live/'private/etc'/name;data=path.read_bytes()
            assert data==(live/'etc'/name).read_bytes()==(Path(s['names']['prefix'])/'private/etc'/name).read_bytes()
            assert all(line in data.decode().splitlines() for line in value['after_text'].splitlines())
            st=path.stat();assert st.st_uid==st.st_gid==0 and stat.S_IMODE(st.st_mode)==int(value['mode'],8)
            accounts[name]=sha(path)
    membership=[]
    if role=='accepted' and servers:
        policy=json.loads((OLD/'sources/execution-capsule/binding.json').read_text())['baseline_policy']
        allowed=policy['roles'];live_root=Path('/proc',str(servers[0]['pid']),'root/v')
        root_stat=live_root.parent.stat();members=[r for r in rows if r['comm']=='mldr' and r['state']!='Z']
        for process in members:
            permitted=next((r for r in allowed if r['argv']==process['argv']),None)
            assert permitted is not None, ('unexpected accepted member',process)
            proc=Path('/proc',str(process['pid']));member_root=proc/'root';st=member_root.stat()
            assert (st.st_dev,st.st_ino)==(root_stat.st_dev,root_stat.st_ino)
            assert sha(proc/'exe')==s['providers']['mldr']
            assert ((member_root/'v').stat().st_dev,(member_root/'v').stat().st_ino)==(live_root.stat().st_dev,live_root.stat().st_ino)
            image=member_root/'v'/process['argv'][0].lstrip('/')
            assert sha(image)==permitted['sha256']
            maps=(proc/'maps').read_text()
            assert any('r-x' in line and line.endswith(process['argv'][0]) for line in maps.splitlines())
            if permitted['definition']:
                assert sha(member_root/'v'/permitted['definition'].lstrip('/'))==permitted['definition_sha256']
            raw=(proc/'stat').read_text();assert raw[raw.rindex(')')+2:].split()[19]==process['start']
            membership.append(process)
        assert len(membership)==len(allowed) and len({tuple(r['argv']) for r in membership})==len(allowed)
    inventory=None
    if role=='accepted':
        entry=json.loads((STATE/'entry-state.json').read_text());device=Path(entry['names']['device']);rows={}
        for path in [device,*device.rglob('*')]:
            st=path.lstat();row=dict(mode=stat.S_IMODE(st.st_mode),uid=st.st_uid,gid=st.st_gid)
            if path.is_symlink():row.update(kind='symlink',target=os.readlink(path))
            elif path.is_file():row.update(kind='file',size=st.st_size,sha256=sha(path))
            else:row.update(kind='directory')
            rows[str(path.relative_to(device))]=row
        inventory=dict(device=str(device),rows=rows,canonical_sha256=sha(LARGE/'bootstrap-ui-replay-owned-state.json'),
                       accepted_overlay_sha256=sha(Path(entry['names']['overlay'])/'usr/lib/system/libxsim_kernel.dylib'))
        inventory_expected=json.loads((STATE/'retained-before.json').read_text())
        assert len(rows)==22 and inventory==inventory_expected
    mounts = [l for l in Path('/proc/self/mountinfo').read_text().splitlines() if ' /ios-mount-root ' in l]
    assert mounts and all('ro' in l.split()[5].split(',') for l in mounts)
    print(json.dumps(dict(passed=True, role=role, server=servers, providers=expected, assets=len(assets),
                          originals=originals, tracers=tracers, mounts=mounts, accounts=accounts, inventory=inventory, membership=membership),indent=2))


def wait_quiet(timeout=30):
    deadline=time.monotonic()+timeout
    while any(p['comm'] in ('darlingserver','mldr') and p['state']!='Z' for p in census()):
        if time.monotonic()>=deadline:
            raise RuntimeError('owned processes did not quiesce; no provider write')
        time.sleep(.1)


def retained_candidate_receipt(output, large):
    """Prefer the last measured lifetime; clear_marker still requires its zombie."""
    measured = [path for path in output.parent.glob('run*/candidate-owner.stdout')
                if path.parent.name[3:].isdigit()]
    candidates = sorted(measured, key=lambda path:int(path.parent.name[3:]), reverse=True)
    candidates += [output.parent/'candidate-owner.stdout',large/'bootstrap-lsd-mount-path-20261028-r1/run5/candidate-owner.stdout',
                   large/'bootstrap-lsd-resource-identifier-20261028-r1/run3/candidate-owner.stdout',
                   large/'bootstrap-lsd-user-container-20261028-r1/candidate-owner.stdout']
    return next(path for path in candidates if path.exists())


def candidate_marker_lifetime(output, prepared, prefix):
    marker=Path(prefix)/'.init.pid'
    if not marker.exists():return None
    pid=int(marker.read_text().strip())
    receipts=[prepared/'candidate-owner.stdout',*output.parent.glob('run*/candidate-owner.stdout'),
              * (LARGE/'bootstrap-receiving-parent-start-20261028-r1').glob('run*/candidate-owner.stdout'),
              * (LARGE/'bootstrap-platform-return-20261028-r1').glob('run*/candidate-owner.stdout'),
              * (LARGE/'bootstrap-container-result-20261028-r1').glob('run*/candidate-owner.stdout'),
              * (LARGE/'bootstrap-user-resource-result-20261028-r1').glob('run*/candidate-owner.stdout'),
              * (LARGE/'bootstrap-volume-id-producer-20261028-r1').glob('run*/candidate-owner.stdout'),
              * (LARGE/'bootstrap-volume-preparation-20261028-r1').glob('run*/candidate-owner.stdout'),
              * (LARGE/'bootstrap-mount-info-prepare-20261028-r1').glob('run*/candidate-owner.stdout')]
    receipts=list(dict.fromkeys(receipts))
    matches=[]
    for path in receipts:
        if not path.exists():continue
        process=json.loads(path.read_text())['server'][0]
        if process['pid']==pid and process['argv'][1]==prefix:matches.append(process)
    assert len(matches)==1, 'candidate marker lacks unique measured lifetime'
    return matches[0]


def pinned_platform_state(state):
    """Authorize this one frozen composition, retaining all provider checks."""
    guard=state.get('platform_guard',{})
    assert CANDIDATE_STATE and Path(CANDIDATE_STATE)==LARGE/'bootstrap-platform-return-20261028-r1/prepared/candidate-state.json'
    assert guard['prefix']==state['names']['prefix']==str(LARGE/'bprp')
    assert guard['base_sha256']=='28610be8d9decf86aef759c4d65337bedde5613918e654c723abdd05a7419e82'
    assert guard['provider_sha256']==state['source_snapshot_sha256']=='800519f41d4518ce59237187e47c9b6b52e1530a6235a98aef82e7d9630c5e9a'==sha(Path(state['source_snapshot'])/'snapshot.json')
    assert guard['adapters']=={'libxsim_kernel.dylib':'135aed08443e00fea68c45b8fa2be0caf4122fb3e9746f1602602d70b60a295f','libxsim_kernel_sim.dylib':'255174a7fba3b3961e7ca307812afdc9bc9732b44bd588aa69cc12f99d8876fe'}
    assert all(state['providers'][n]==h for n,h in guard['adapters'].items())
    return True


def stage_runtime(reverse=False):
    """Expose the genuine read-only mount at its measured candidate namespace."""
    source = LARGE/'runtime26-mount'
    prefix = Path(owned_state('candidate')['names']['prefix'])
    assert prefix == LARGE/'b54p' or (CANDIDATE_STATE and prefix == LARGE/'brip') or pinned_platform_state(owned_state('candidate'))
    target = prefix/str(source).lstrip('/')
    receipt = OUT/'runtime-stage.json'
    if reverse:
        record = json.loads(receipt.read_text())
        assert record['target'] == str(target)
        subprocess.run(['umount',str(target)],check=True)
        for directory in reversed(record['created']):
            Path(directory).rmdir()
        save(OUT/'runtime-reversed.json',dict(target=str(target),absent=not target.exists(),
             prefix_mnt_absent=not (prefix/'mnt').exists(),unix_time=time.time()))
        return
    mounts = [line for line in Path('/proc/self/mountinfo').read_text().splitlines()
              if line.split()[4] == str(source)]
    assert len(mounts)==1 and 'ro' in mounts[0].split()[5].split(',')
    assert not target.exists() and not target.is_symlink()
    created=[]; parent=target
    while not parent.exists():
        created.append(str(parent)); parent=parent.parent
    created.reverse()
    for directory in created: Path(directory).mkdir()
    save(receipt,dict(source=str(source),target=str(target),created=created,mount_before=mounts,
                      unix_time=time.time()))
    subprocess.run(['mount','--bind',str(source),str(target)],check=True)
    subprocess.run(['mount','-o','remount,bind,ro',str(target)],check=True)
    src=source.stat(); dst=target.stat()
    assert (src.st_dev,src.st_ino)==(dst.st_dev,dst.st_ino)
    after=[line for line in Path('/proc/self/mountinfo').read_text().splitlines() if line.split()[4]==str(target)]
    assert len(after)==1 and 'ro' in after[0].split()[5].split(',')
    record=json.loads(receipt.read_text())
    record.update(mount_after=after,device=src.st_dev,inode=src.st_ino,same_object=True)
    save(receipt,record)


def live_runtime(reverse=False):
    """Bind above the measured covering overlay in this candidate's namespace."""
    expected=json.loads((OUT/'candidate-owner.stdout').read_text())['server'][0]
    current=next(p for p in census() if p['pid']==expected['pid'])
    prefix=owned_state('candidate')['names']['prefix']
    assert current['start']==expected['start'] and current['state']!='Z'
    assert current['argv'][1]==prefix
    assert prefix==str(LARGE/'b54p') or (CANDIDATE_STATE and prefix==str(LARGE/'brip')) or pinned_platform_state(owned_state('candidate'))
    proc=Path('/proc')/str(current['pid'])
    assert sha(proc/'exe')==owned_state('candidate')['providers']['darlingserver']
    source=LARGE/'runtime26-mount';target=Path(prefix)/str(source).lstrip('/')
    command=['nsenter','--target',str(current['pid']),'--mount','--']
    before=(proc/'mountinfo').read_text()
    if reverse:
        record=json.loads((OUT/'live-runtime-stage.json').read_text())
        assert record['server']['pid']==current['pid'] and record['server']['start']==current['start']
        subprocess.run(command+['umount',str(target)],check=True)
        save(OUT/'live-runtime-reversed.json',dict(server=current,mountinfo=(proc/'mountinfo').read_text(),target=str(target)))
        return
    src=(proc/'root'/str(source).lstrip('/')).stat()
    dst=(proc/'root'/str(target).lstrip('/')).stat()
    assert src.st_dev!=dst.st_dev, 'expected measured covering filesystem'
    save(OUT/'live-runtime-stage.json',dict(server=current,source=str(source),target=str(target),before=before,
         source_device=src.st_dev,source_inode=src.st_ino,covered_device=dst.st_dev,covered_inode=dst.st_ino))
    subprocess.run(command+['mount','--bind',str(source),str(target)],check=True)
    subprocess.run(command+['mount','-o','remount,bind,ro',str(target)],check=True)
    dst=(proc/'root'/str(target).lstrip('/')).stat()
    after=(proc/'mountinfo').read_text()
    assert (src.st_dev,src.st_ino)==(dst.st_dev,dst.st_ino)
    row=[l for l in after.splitlines() if l.split()[4]==str(target)][-1]
    assert 'ro' in row.split()[5].split(',')
    record=json.loads((OUT/'live-runtime-stage.json').read_text())
    record.update(after=after,same_object=True,device=dst.st_dev,inode=dst.st_ino)
    save(OUT/'live-runtime-stage.json',record)


def container_action(action, role):
    if action in ('live-runtime','reverse-live-runtime'):
        return live_runtime(action=='reverse-live-runtime')
    if action in ('stage-runtime','reverse-runtime'):
        return stage_runtime(action=='reverse-runtime')
    s = owned_state(role)
    if action=='inspect': return inspect(role)
    if action=='archive-accepted-stopped':
        passed=OUT/'owner-before-activation-passed.json'
        source=Path(json.loads(passed.read_text())['stdout']) if passed.exists() else OUT/'owner-before-activation.stdout'
        expected=json.loads(source.read_text())['server'][0]
        assert expected['argv'][1]==owned_state('accepted')['names']['prefix']
        print(json.dumps(clear_marker(expected['argv'][1],OUT/'accepted-stopped-init.pid',census(),expected)))
        return
    if action=='archive-marker':
        wait_quiet()
        expected=None
        if role=='candidate':
            if CANDIDATE_STATE:
                expected=candidate_marker_lifetime(OUT,Path(CANDIDATE_STATE).parent,s['names']['prefix'])
            else:
                retained = retained_candidate_receipt(OUT, LARGE)
                expected=json.loads(retained.read_text())['server'][0]
                assert expected['argv'][1]==s['names']['prefix']
        print(json.dumps(clear_marker(s['names']['prefix'], OUT/(role+'-init.pid'), census(),expected)))
    elif action=='install':
        wait_quiet()
        other = owned_state('candidate' if role=='accepted' else 'accepted')
        snap = Path(s['source_snapshot'])
        assert sha(snap/'snapshot.json')==s['source_snapshot_sha256']
        for name, path in PATHS.items():
            assert sha(path) in (s['providers'][name],other['providers'][name])
            assert sha(snap/name)==s['providers'][name] and not (snap/name).stat().st_mode & 0o222
        for name,path in PATHS.items():
            if sha(path)!=s['providers'][name]:
                with open(path,'r+b') as target:
                    target.write((snap/name).read_bytes());target.truncate();target.flush();os.fsync(target.fileno())
        print(json.dumps({n:sha(p) for n,p in PATHS.items()}))


def control_options():
    return (['--container-result'] if CONTAINER_RESULT else []) + (['--client-identity-observation'] if CLIENT_IDENTITY_OBSERVATION else []) + (['--parent-start-observation'] if PARENT_START_OBSERVATION else []) + ['--output',str(OUT),'--power-socket',str(POWER)] + (['--resource-identifier'] if RESOURCE_IDENTIFIER else []) + (['--candidate-state',str(CANDIDATE_STATE),'--post-helper-seconds',str(POST_HELPER_SECONDS)] if CANDIDATE_STATE else [])


def inner(action, role='accepted'):
    return DOCKER+['python3','-B','/workspace/tools/run_bootstrap_lsd_user_container.py','--container-action',action,'--role',role]+control_options()


def recover():
    run('container-inspect',['docker','inspect','xsim-bootstrap'])
    run('container-start',['docker','start','xsim-bootstrap'])
    run('mount-runtime', ['docker','exec','--user','root','-d','xsim-bootstrap',str(LARGE/'apfs-fuse/build/apfs-fuse'),'-o','ro,allow_other','/runtime-image.dmg','/ios-mount-root'])
    run('runtime-ready',DOCKER+['timeout','30','sh','-c','while ! test -r '+"'"+str(RT/'sbin/launchd_sim')+"'"+'; do sleep .1; done'],35)
    # The host-view mount is needed by existing symlinks in retained overlays.
    run('mount-host-view',['docker','exec','--user','root','-d','xsim-bootstrap',str(LARGE/'apfs-fuse/build/apfs-fuse'),'-o','ro,allow_other','/runtime-image.dmg',str(LARGE/'runtime26-mount')])
    run('runtime-pins',DOCKER+['sha256sum','/runtime-image.dmg',str(RT/'sbin/launchd_sim'),str(RT/'usr/libexec/lsd'),str(RT/'usr/libexec/containermanagerd')],180)
    run('archive-accepted-marker',inner('archive-marker'))
    binary=LARGE/'native-iokit-power-v68-provider-r1/production/iokit_power_bridge'
    run('bridge-launch',['systemd-run','--user','--unit=xsim-bootstrap-user-container-r1','--property=KillMode=process',str(binary),'--socket',str(POWER),'--log',str(OUT/'power.jsonl'),'--owner','bootstrap'])
    time.sleep(1)
    assert stat.S_ISSOCK((OUT/'power.sock').stat().st_mode)
    start('accepted','recovered')
    run('owner-recovered',inner('inspect'))


def start(role,label):
    source = STATE/('recovered-state.json' if role=='accepted' else 'candidate-owned-state.json')
    run(label+'-startup',['python3',str(ROOT/'tools/start_bootstrap_native.py'),'--state',str(source),'--evidence',str(OUT/(label+'-startup')),'--log',str(OUT/(label+'-server.log')),'--iokit-power-bridge',str(POWER)],150)


def authenticate_original(process, maps, suffix, pin):
    from tools.observer_mapped_image import checked_image_site
    path=Path('/proc',str(process['pid']))
    row=next(l.split(maxsplit=5) for l in maps.splitlines() if 'r-x' in l and l.endswith(suffix))
    fd=os.open(path/'mem',os.O_RDONLY)
    try:
        proof=checked_image_site(process['pid'],maps,suffix,int(row[0].split('-')[0],16),pin,
                                 lambda a,n:os.pread(fd,n,a))
    finally:os.close(fd)
    fresh=next(p for p in census() if p['pid']==process['pid'])
    assert fresh['start']==process['start'] and fresh['argv']==process['argv']
    return proof


def observe_originals(stop, log, offset):
    import re
    pins={'sbin/launchd_sim':'8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3',
          'usr/libexec/lsd':'c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1',
          'usr/libexec/xpcproxy_sim':'196575f63b6e79d56228f93f795c1b2e351d59de29625faefa044ec351fb8d36',
          'usr/libexec/containermanagerd_system':'70b2d4aca8aa41e43ccbfe04ae149ed4323a82af7331f649288d335965a9eed4',
          'usr/libexec/containermanagerd':'c45c56688f8a39cd15e652cade157c0e90cc04284e65d80c6e6155d60a114584'}
    auth={};calls={};generations={};tail=b'';last_sample=0;errors=set()
    with (OUT/'ipc-samples.jsonl').open('x') as ipc, (OUT/'wait-samples.jsonl').open('x') as waits:
        while not stop.is_set():
            for p in census():
                if p['comm']!='mldr' or p['state']=='Z':continue
                root=Path('/proc',str(p['pid']))
                try:
                    maps=(root/'maps').read_text()
                    for image,pin in pins.items():
                        suffix='/RuntimeRoot/'+image
                        if not any('r-x' in l and l.endswith(suffix) for l in maps.splitlines()):continue
                        key=(p['pid'],p['start'],image)
                        if key not in auth:
                            proof=authenticate_original(p,maps,suffix,pin)
                            # Bind each original to the current candidate server ancestry.
                            chain=[p];lookup={r['pid']:r for r in census()}
                            while chain[-1]['ppid'] in lookup and len(chain)<12:
                                chain.append(lookup[chain[-1]['ppid']])
                            server=next(r for r in chain if r['comm']=='darlingserver')
                            assert server['argv'][1]==owned_state('candidate')['names']['prefix']
                            assert sha(Path('/proc',str(server['pid']),'exe'))==owned_state('candidate')['providers']['darlingserver']
                            receipt=dict(process=p,maps=maps,image_sha256=pin,authentication=proof,ancestry=chain,unix_time=time.time())
                            if CANDIDATE_STATE and owned_state('candidate').get('platform_guard'):
                                from tools.observe_bootstrap_platform_return import mapped_proofs
                                receipt['platform_maps']=mapped_proofs(p,maps,owned_state('candidate'),authenticate_original)
                            save(OUT/('identity-%d-%s-%s.json'%(p['pid'],p['start'],Path(image).name)),receipt)
                            auth[key]=receipt
                    if time.monotonic()-last_sample>1 and any(k[0]==p['pid'] for k in auth):
                        for task in (root/'task').iterdir():
                            try:
                                syscall=(task/'syscall').read_text();fields=syscall.split()
                                record=dict(pid=p['pid'],start=p['start'],tid=int(task.name),unix_time=time.time(),syscall=syscall,maps=maps)
                                if fields and fields[0]!='running' and len(fields)>=9:
                                    sp=int(fields[-2],16);fd=os.open(root/'mem',os.O_RDONLY)
                                    try:record.update(stack_address=sp,stack_hex=os.pread(fd,8192,sp).hex())
                                    finally:os.close(fd)
                                waits.write(json.dumps(record)+'\n');waits.flush()
                            except (OSError,ValueError):pass
                except (OSError,ValueError,AssertionError,StopIteration) as error:
                    errors.add(repr(error))
            last_sample=time.monotonic() if time.monotonic()-last_sample>1 else last_sample
            with log.open('rb') as stream:
                stream.seek(offset);chunk=stream.read(8*1024*1024);offset+=len(chunk)
            lines=(tail+chunk).splitlines(keepends=True);tail=b''
            if lines and not lines[-1].endswith(b'\n'):tail=lines.pop()
            for raw in lines:
                line=raw.decode(errors='replace')
                match=re.search(r'Received call #(\d+) \(([^)]*)\) from PID (\d+) \((\d+)\), TID (\d+) \((\d+)\)',line)
                if match:
                    num,name,pid,dpid,tid,dtid=match.groups();key=(int(pid),int(tid))
                    generations[key]=generations.get(key,0)+1
                    calls[key]=dict(number=int(num),name=name,entry=line,generation=generations[key])
                match=re.search(r'\[P:(\d+)\((\d+)\)\]\[T:(\d+)\((\d+)\)\].*(Successfully read|Successfully wrote) (\d+) byte\(s\) at (0x[0-9a-fA-F]+)',line)
                if not match:continue
                pid,dpid,tid,dtid=map(int,match.groups()[:4]);size=int(match[6]);address=int(match[7],16)
                identities=[v for k,v in auth.items() if k[0]==pid]
                call=calls.get((pid,tid))
                if not identities or not call or call['number']!=38 or not size:continue
                try:
                    p=identities[-1]['process'];current=Path('/proc',str(pid));s=(current/'stat').read_text()
                    assert s[s.rindex(')')+2:].split()[19]==p['start']
                    fd=os.open(current/'mem',os.O_RDONLY)
                    try:data=os.pread(fd,min(16384,size),address)
                    finally:os.close(fd)
                    ipc.write(json.dumps(dict(pid=pid,start=p['start'],dpid=dpid,tid=tid,dtid=dtid,unix_time=time.time(),
                                              line=line,call=call,address=address,logged_size=size,hex=data.hex(),
                                              scope='post-entry sample, not an atomic message snapshot'))+'\n');ipc.flush()
                except (OSError,AssertionError):pass
            stop.wait(.05)
    save(OUT/'passive-complete.json',dict(authenticated=len(auth),errors=sorted(errors),unix_time=time.time()))


def preserve_log_windows(source, destination, start, limit=1024*1024):
    """Bounded head/tail bytes with explicit source identity and missing interval."""
    source=Path(source);destination=Path(destination)
    if start<0 or limit<=0:raise ValueError('invalid log window')
    with source.open('rb') as stream:
        st=os.fstat(stream.fileno());end=st.st_size
        if end<start:raise ValueError('source log truncated')
        ranges=[(start,min(end,start+limit))]
        if ranges[0][1]<end:ranges.append((max(ranges[0][1],end-limit),end))
        rows=[]
        for index,(first,last) in enumerate(ranges):
            stream.seek(first);data=stream.read(last-first)
            if len(data)!=last-first:raise ValueError('source changed during preservation')
            path=destination.with_name(destination.name+'.window%d'%index)
            with path.open('xb') as out:out.write(data)
            rows.append(dict(start=first,end=last,path=str(path),sha256=sha(path)))
    return dict(source=str(source),device=st.st_dev,inode=st.st_ino,start=start,end=end,
                windows=rows,complete=sum(r['end']-r['start'] for r in rows)==end-start,
                missing=[[rows[0]['end'],rows[1]['start']]] if len(rows)>1 and rows[0]['end']<rows[1]['start'] else [],
                scope='bounded source windows; original source retained, selected debugger events are continuous')


def original_run():
    import threading
    import shutil
    s=owned_state('candidate');prefix=s['names']['prefix'];config=Path(s['configuration'])
    log=Path(prefix)/'private/var/log/dserver.log';offset=log.stat().st_size
    save(OUT/'original-pins.json',dict(provider=s['source_snapshot_sha256'],runtime_dmg=sha('/runtime-image.dmg'),
                                     lsd=sha(RT/'usr/libexec/lsd'),agent=sha(RT/'usr/libexec/containermanagerd')))
    spec=json.loads(Path(s.get('run_spec',OLD/'future-run-spec.json')).read_text())
    assert sha(spec['helper'])==spec['helper_sha256'] and sha(spec['numeric_wrapper'])==spec['numeric_wrapper_sha256']
    assert sha(config/'manifest.json')==spec['manifest_sha256'] and sha(config/'jobs/com.apple.lsd.plist')==spec['job_sha256']
    caller=['env','DPREFIX='+prefix,'timeout','--kill-after=3','60','darling','shell','/bin/launchctl']
    if PARENT_START_OBSERVATION:
        from tools.observe_bootstrap_parent_start import cursor, delta, inputs
        parent_inputs=inputs(config,prefix)
        save(OUT/'parent-inputs.json',parent_inputs)
        label=parent_inputs['job']['Label']
        logs=([log] if not CONTAINER_RESULT else [])+[*sorted((config.parent/'device/data/Library/Logs').rglob('*'))]
        cursors=[cursor(p) for p in logs if not p.is_dir()]
        save(OUT/'parent-log-cursors.json',cursors)
        run('parent-list-before',caller+['list',label],90,False)
    stop=threading.Event();watch=threading.Thread(target=observe_originals,args=(stop,log,offset),daemon=True)
    watch.start();loaded=time.time()
    validator_watch=None
    if CLIENT_IDENTITY_OBSERVATION:
        from tools.observe_bootstrap_client_identity import watch as watch_validator
        server=json.loads((OUT/'candidate-owner.stdout').read_text())['server'][0]
        validator_watch=threading.Thread(target=watch_validator,args=(stop,OUT/'validator-samples.jsonl',server['pid']),daemon=True)
        validator_watch.start()
    try:
        run('load-original',caller+['load','/Volumes/SystemRoot'+str(config/'parent-job.plist')])
        if PARENT_START_OBSERVATION:
            run('parent-list-after-load',caller+['list',label],90,False)
            time.sleep(3)
            first=[delta(r) for r in cursors]
            save(OUT/'parent-first-disposition.json',first)
            text='\n'.join(r.get('text','') for r in first)
            # Require this attempt's concrete wrapper failure and wrong expansion.
            if ('numeric_darwin_exec exec_failed errno=2' in text and
                    prefix+'/ios-mount-root/' in text and
                    not list(OUT.glob('identity-*-launchd_sim.json'))):
                from tools.receive_bootstrap_resource_identifier import repair_overlay_links
                overlay=Path(s['names']['overlay'])
                assert overlay==LARGE/'bootstrap-lsd-resource-consumer-20261028-r1/overlay'
                run('unload-failed-parent',caller+['unload','/Volumes/SystemRoot'+str(config/'parent-job.plist')],90,False)
                repair_overlay_links(overlay,OUT/'overlay-link-repair.json')
                run('load-original-repaired',caller+['load','/Volumes/SystemRoot'+str(config/'parent-job.plist')])
                run('parent-list-after-repair',caller+['list',label],90,False)
        deadline=time.monotonic()+90
        while time.monotonic()<deadline:
            if list(OUT.glob('identity-*-launchd_sim.json')):break
            time.sleep(.1)
        else:raise RuntimeError('original launchd_sim authentication absent')
        command=spec['exact_command']
        command=[v.replace(str(OLD/'capture/caller'),str(OUT/'caller')) for v in command]
        assert command[1]=='DPREFIX='+prefix and command[8]=='-i'
        (OUT/'caller').mkdir()
        save(OUT/'request-issued.json',dict(command=command,unix_time=time.time(),requests=1,darwin_uid=1000,darwin_gid=1000))
        run('genuine-request',command,150,False)
        # Allow the loose-image loader and later agent exchange to progress.
        # The helper's alarm is not the observation deadline.
        save(OUT/'post-helper.json',dict(unix_time=time.time(),seconds=POST_HELPER_SECONDS))
        deadline=time.monotonic()+POST_HELPER_SECONDS
        while time.monotonic()<deadline:
            observation=OUT/'registration-observer.stdout'
            if RESOURCE_IDENTIFIER and observation.exists():
                text=observation.read_text()
                if 'XSIM_REGISTRATION_RESULT ' in text:
                    save(OUT/'observation-completed.json',dict(unix_time=time.time()))
                    break
            time.sleep(1)
    finally:
        if (OUT/'observer-required.json').exists():
            save(OUT/'observer-stop-request.json',dict(unix_time=time.time()))
            end=time.monotonic()+30
            while not (OUT/'observer-finished.json').exists() and time.monotonic()<end:time.sleep(.1)
            save(OUT/'observer-pre-cleanup.json',dict(unix_time=time.time(),finished=(OUT/'observer-finished.json').exists()))
            if (OUT/'user-resource-config.json').exists():
                validation=json.loads((OUT/'observer-detach-validation.json').read_text())
                assert validation['validated'] and validation['tracer_pid']==0
        if PARENT_START_OBSERVATION:
            run('parent-list-before-cleanup',caller+['list',label],90,False)
            try:
                save(OUT/'parent-current-logs.json',[delta(r) for r in cursors])
            except (OSError,ValueError) as error:
                save(OUT/'parent-current-logs-refusal.json',dict(error=repr(error)))
        if CONTAINER_RESULT:
            from tools.observe_bootstrap_container_result import join_samples
            save(OUT/'container-result-before-cleanup.json',join_samples(OUT))
        stop.set();watch.join(20)
        if validator_watch:validator_watch.join(20)
        assert not watch.is_alive(), 'passive sampler did not join before cleanup'
        assert not validator_watch or not validator_watch.is_alive()
        save(OUT/'unload-boundary.json',dict(unix_time=time.time(),load_unix=loaded))
        run('unload-original',caller+['unload','/Volumes/SystemRoot'+str(config/'parent-job.plist')],100,False)
        if (OUT/'overlay-link-repair.json').exists():
            from tools.receive_bootstrap_resource_identifier import repair_overlay_links
            repair_overlay_links(Path(s['names']['overlay']),OUT/'overlay-link-repair.json',reverse=True)
            save(OUT/'overlay-link-reversed.json',dict(passed=True,unix_time=time.time()))
        save(OUT/'dserver-windows.json',preserve_log_windows(log,OUT/'dserver.log',offset))
        if not CONTAINER_RESULT:
            shutil.copytree(config.parent/'device/data/Library/Logs',OUT/'original-logs')
        save(OUT/'original-complete.json',dict(unix_time=time.time(),log_windows_sha256=sha(OUT/'dserver-windows.json')))


def verify_settled(label='owner-restored-settled', initial=None):
    """Retry the complete read-only strict checker; time alone never grants ownership."""
    deadline=time.monotonic()+180
    if initial is not None:
        result=run(initial,inner('inspect'),30,False)
        if result['exit_code']==0:return result
    for attempt in range(1,121):
        if time.monotonic()>=deadline:break
        result=run(label+str(attempt),inner('inspect'),30,False)
        if result['exit_code']==0:return result
        time.sleep(1)
    raise RuntimeError('accepted owner did not settle')


def measure():
    passed=verify_settled('owner-before-activation-settled', 'owner-before-activation')
    save(OUT/'owner-before-activation-passed.json',passed)
    s=owned_state('candidate');accepted=owned_state('accepted')
    try:
        run('stop-accepted',DOCKER+['env','DPREFIX='+accepted['names']['prefix'],'timeout','--kill-after=3','40','darling','shutdown'],55)
        run('install-candidate',inner('install','candidate'))
        run('archive-candidate-marker',inner('archive-marker','candidate'))
        # The retained candidate is b54p; the generic startup tool only accepts
        # bootstrap-* names. Preserve its exact established startup recipe.
        import shlex
        validation=OUT/'validation';validation.mkdir()
        cmd=['docker','exec','--user','root','--env','DPREFIX='+s['names']['prefix'],'--env','DSERVER_LOG_LEVEL=debug',
             '--env','XSIM_IOKIT_POWER_BRIDGE='+str(POWER),'--env','XSIM_LSD_RUNTIME_ROOT='+str(RT),
             '--env','XSIM_LSD_VALIDATION_DIRECTORY='+str(validation),'xsim-bootstrap','sh','-c',
             'exec timeout --kill-after=3 80 darling shell /usr/bin/id >> '+shlex.quote(str(OUT/'candidate-server.log'))+' 2>&1']
        run('candidate-start',cmd,100)
        run('candidate-owner',inner('inspect','candidate'))
        if LIVE_RUNTIME: run('stage-live-runtime-command',inner('live-runtime','candidate'))
        run('original-run',DOCKER+['python3','-B','/workspace/tools/run_bootstrap_lsd_user_container.py','--original']+control_options(),1000,False)
    finally:
        if LIVE_RUNTIME and (OUT/'live-runtime-stage.json').exists():
            run('reverse-live-runtime-command',inner('reverse-live-runtime','candidate'),check=False)
        run('stop-candidate',DOCKER+['env','DPREFIX='+s['names']['prefix'],'timeout','--kill-after=3','40','darling','shutdown'],55,False)
        run('restore-accepted-files',inner('install'))
        # Both markers were authenticated/archived before their respective runs;
        # shutdown normally removes the current marker.
        run('archive-accepted-stopped-marker',inner('archive-accepted-stopped'))
        start('accepted','restored')
        run('owner-restored',inner('inspect'))


def decode_wait_stack(stack, base, kernel_base):
    import struct
    def read(address,fmt):
        size=struct.calcsize(fmt);off=address-base
        if off<0 or off+size>len(stack):raise ValueError('frame outside sampled stack')
        return struct.unpack_from(fmt,stack,off)[0]
    candidates=[]
    for off in range(8,len(stack)-8,8):
        if struct.unpack_from('<Q',stack,off)[0]!=kernel_base+0x68c02:continue
        fp=struct.unpack_from('<Q',stack,off-8)[0]
        try:
            candidates.append(dict(frame=fp,message=read(fp-0x10,'<Q'),options=read(fp-0x14,'<I'),
                                   send_size=read(fp-0x18,'<I'),receive_size=read(fp-0x1c,'<I'),
                                   receive_name=read(fp-0x20,'<I'),timeout=read(fp-0x24,'<I')))
        except ValueError:pass
    return candidates


def sample_wait():
    records=[]
    for receipt in OUT.glob('identity-*-lsd.json'):
        identity=json.loads(receipt.read_text());p=identity['process'];root=Path('/proc',str(p['pid']))
        raw=(root/'stat').read_text();assert raw[raw.rindex(')')+2:].split()[19]==p['start']
        maps=(root/'maps').read_text();authenticate_original(p,maps,'/RuntimeRoot/usr/libexec/lsd',identity['image_sha256'])
        kernel=next(l.split(maxsplit=5) for l in maps.splitlines() if 'r-x' in l and l.endswith('/usr/lib/system/libsystem_kernel.dylib'))
        assert sha(root/'root'/kernel[5].lstrip('/'))=='c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61'
        kernel_base=int(kernel[0].split('-')[0],16)-int(kernel[2],16)
        for task in (root/'task').iterdir():
            try:
                before=(task/'syscall').read_text();fields=before.split()
                if not fields or fields[0]!='47':continue
                sp=int(fields[-2],16)
                row=next(l.split() for l in maps.splitlines() if int(l.split()[0].split('-')[0],16)<=sp<int(l.split()[0].split('-')[1],16))
                fd=os.open(root/'mem',os.O_RDONLY)
                try:
                    stack=os.pread(fd,min(65536,int(row[0].split('-')[1],16)-sp),sp)
                    candidates=decode_wait_stack(stack,sp,kernel_base)
                    for v in candidates:v['header_hex']=os.pread(fd,256,v['message']).hex()
                finally:os.close(fd)
                assert before==(task/'syscall').read_text()
                records.append(dict(pid=p['pid'],start=p['start'],tid=int(task.name),unix_time=time.time(),
                                    syscall=before,maps=maps,stack_address=sp,stack_hex=stack.hex(),candidates=candidates,
                                    scope='stable native syscall and lifetime; non-atomic memory reads; saved RPC frame candidates'))
            except (OSError,ValueError,AssertionError) as error:
                records.append(dict(pid=p['pid'],tid=int(task.name),error=repr(error)))
    save(OUT/('passive-wait-%d.json'%time.time_ns()),records)
    print(json.dumps([dict(pid=r['pid'],tid=r['tid'],candidates=r.get('candidates'),error=r.get('error')) for r in records]))


def symbolize_waits():
    import struct
    from xsim.macho import MachO
    cache={};output=[]
    def symbol(address,maps):
        row=next((l.split(maxsplit=5) for l in maps.splitlines() if len(l.split(maxsplit=5))==6
                  and 'x' in l.split()[1] and int(l.split()[0].split('-')[0],16)<=address<int(l.split()[0].split('-')[1],16)),None)
        if not row:return None
        name=row[5];path=Path(name)
        if not path.is_file():return dict(address=address,mapping=row,limit='backing unavailable')
        if name not in cache:
            raw=path.read_bytes()
            if raw[:4]==b'\x7fELF':return dict(address=address,mapping=row,limit='ELF')
            macho=MachO(raw);fat=0
            if raw[:4]==bytes.fromhex('cafebabe'):
                for n in range(struct.unpack_from('>I',raw,4)[0]):
                    cpu,_,off,_,_=struct.unpack_from('>5I',raw,8+20*n)
                    if cpu==0x1000007:fat=off;break
            cache[name]=(macho,fat,hashlib.sha256(raw).hexdigest())
        macho,fat,digest=cache[name]
        offset=int(row[2],16)+address-int(row[0].split('-')[0],16)-fat
        seg=next(x for x in macho.segments if x.file_offset<=offset<x.file_offset+x.file_size)
        vm=seg.address+offset-seg.file_offset
        nearest=max(((value,name) for name,value in macho.symbols.items() if value<=vm),default=(0,None))
        return dict(address=address,path=name,sha256=digest,vm=hex(vm),symbol=nearest[1],offset=vm-nearest[0])
    for path in sorted(OUT.glob('passive-wait-*.json')):
        for record in json.loads(path.read_text()):
            if not record.get('candidates'):continue
            raw=bytes.fromhex(record['stack_hex']);base=record['stack_address']
            for candidate in record['candidates']:
                fp=candidate['frame'];chain=[]
                for n in range(40):
                    offset=fp-base
                    if offset<0 or offset+16>len(raw):break
                    next_fp,pc=struct.unpack_from('<QQ',raw,offset)
                    chain.append(dict(frame=fp,pc=pc,symbol=symbol(pc,record['maps'])))
                    if next_fp<=fp:break
                    fp=next_fp
                output.append(dict(source=str(path),pid=record['pid'],tid=record['tid'],unix_time=record['unix_time'],
                                   candidate=candidate,callers=chain))
    save(OUT/'wait-symbolication.json',output)
    print(json.dumps(output))


def registration():
    from tools.observe_lsd_registration import render
    receipt=next(OUT.glob('identity-*-lsd.json'))
    identity=json.loads(receipt.read_text());p=identity['process']
    maps=Path('/proc',str(p['pid']),'maps').read_text()
    authenticate_original(p,maps,'/RuntimeRoot/usr/libexec/lsd',identity['image_sha256'])
    config=json.loads((OLD/'capture/registration-config.json').read_text())
    config.pop('helper_directory',None)
    if RESOURCE_IDENTIFIER:
        from tools.observe_lsd_resource_identifier import configure, boundary_config, render
        config=boundary_config(configure(config))
    config.update(pid=p['pid'],start_ticks=p['start'])
    save(OUT/'registration-config.json',config)
    script=OUT/'registration.gdb';script.write_text(render(config,ROOT))
    debugger=LARGE/'bootstrap-sqlite-lock-20261024-r36/observer-development/host-gdb/gdb'
    assert sha(debugger)=='fe31575e5f07065869db9d9b1e1b49892370a18dd8771d019443aa2fd59d2074'
    run('registration-observer',['timeout','--signal=INT','--kill-after=10','420',str(debugger),
                                 '-q','-nx','-batch','-p',str(p['pid']),'-x',str(script)],440,False)


def main():
    global OUT, POWER, RESOURCE_IDENTIFIER, LIVE_RUNTIME, CANDIDATE_STATE, POST_HELPER_SECONDS, PARENT_START_OBSERVATION, CLIENT_IDENTITY_OBSERVATION, CONTAINER_RESULT
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--container-action',choices=['inspect','archive-marker','install','archive-accepted-stopped','stage-runtime','reverse-runtime','live-runtime','reverse-live-runtime'])
    parser.add_argument('--role',default='accepted',choices=['accepted','candidate'])
    parser.add_argument('--parent-start-observation',action='store_true')
    parser.add_argument('--client-identity-observation',action='store_true')
    parser.add_argument('--container-result',action='store_true')
    parser.add_argument('--recover',action='store_true')
    parser.add_argument('--restore',action='store_true')
    parser.add_argument('--verify-restored',action='store_true')
    parser.add_argument('--measure',action='store_true')
    parser.add_argument('--original',action='store_true')
    parser.add_argument('--sample-wait',action='store_true')
    parser.add_argument('--registration',action='store_true')
    parser.add_argument('--symbolize-waits',action='store_true')
    parser.add_argument('--output',type=Path,default=OUT)
    parser.add_argument('--power-socket',type=Path)
    parser.add_argument('--resource-identifier',action='store_true')
    parser.add_argument('--live-runtime',action='store_true')
    parser.add_argument('--candidate-state',type=Path)
    parser.add_argument('--post-helper-seconds',type=int,default=660)
    args=parser.parse_args()
    CONTAINER_RESULT=args.container_result
    PARENT_START_OBSERVATION=args.parent_start_observation
    CLIENT_IDENTITY_OBSERVATION=args.client_identity_observation
    CANDIDATE_STATE=args.candidate_state
    POST_HELPER_SECONDS=args.post_helper_seconds
    OUT=args.output
    POWER=args.power_socket or OUT/'power.sock'
    RESOURCE_IDENTIFIER=args.resource_identifier
    LIVE_RUNTIME=args.live_runtime
    if args.container_action: return container_action(args.container_action,args.role)
    if args.verify_restored:
        verify_settled()
    if args.restore:
        run('restore-accepted-files-retry',inner('install'))
        start('accepted','restored')
        run('owner-restored',inner('inspect'))
    if args.recover: recover()
    if args.measure: measure()
    if args.original: original_run()
    if args.sample_wait: sample_wait()
    if args.registration: registration()
    if args.symbolize_waits: symbolize_waits()


if __name__=='__main__':
    sys.path.insert(0,str(ROOT))
    main()
