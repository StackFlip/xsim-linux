#!/usr/bin/env python3
"""One aux-only original startup measurement, with reversible provider install."""
import argparse
import threading
import hashlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.build_proc_info_platform_trace import sha,verify,PIN
DATA=Path('/mnt/DATA/xsim-linux-cache')
OUT=DATA/'native-proc-platform-trace-20261028-r1'
PREPARED=None
FROZEN=OUT/'frozen-receiving'
OLD=DATA/'native-getattrlist-common-20261026-r1/revision-2'
PREFIX=DATA/'pt1p'
PYTHON=str(DATA/'python/cpython-3.12.13-linux-x86_64-gnu/bin/python3')
RT=DATA/'native-credentials-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
PATHS={'darlingserver':'/usr/bin/darlingserver','dyld':'/usr/libexec/darling/usr/lib/dyld','mldr':'/usr/libexec/darling/usr/libexec/darling/mldr','host-launchd':'/usr/libexec/darling/sbin/launchd',**{n:'/usr/libexec/darling/usr/lib/system/'+n for n in ['libsystem_kernel.dylib','libsystem_pthread.dylib','libsystem_platform.dylib','libxsim_kernel.dylib']}}
def save(name,v):(OUT/(name+'.json')).write_text(json.dumps(v,indent=2)+'\n')
def run(name,cmd,timeout=120,check=True):
    started=time.monotonic()
    with (OUT/(name+'.stdout')).open('x') as out,(OUT/(name+'.stderr')).open('x') as err:
        try:code=subprocess.run(cmd,stdout=out,stderr=err,timeout=timeout).returncode
        except subprocess.TimeoutExpired:code=124
    receipt=dict(command=cmd,exit_code=code,elapsed_seconds=time.monotonic()-started,stdout_sha256=sha(OUT/(name+'.stdout')),stderr_sha256=sha(OUT/(name+'.stderr')))
    save(name,receipt)
    if check and code:raise RuntimeError(f'{name}: exit {code}')
    return code

def processes():
    rows=[]
    for p in Path('/proc').iterdir():
        if not p.name.isdigit():continue
        try:
            s=(p/'stat').read_text();f=s[s.rindex(')')+2:].split()
            if f[0]=='Z':continue
            rows.append(dict(pid=int(p.name),start=f[19],comm=(p/'comm').read_text().strip(),argv=(p/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace'),status=(p/'status').read_text()))
        except FileNotFoundError:pass
    return rows

def retained():
    state=json.loads((OLD/'candidate-owned-state.json').read_text())
    hashes={n:sha(p) for n,p in PATHS.items()}
    hashes['libxsim_kernel_sim.dylib']=sha(OLD/'overlay/usr/lib/system/libxsim_kernel.dylib')
    hashes['libsystem_sim_kernel.dylib']=sha(OLD/'overlay/usr/lib/system/libsystem_sim_kernel.dylib')
    assert hashes==state['providers'],hashes
    rows=processes()
    assert not [r for r in rows if r['comm'] in ['darlingserver','mldr','gdb']]
    assert not [r for r in rows if any(x.startswith('TracerPid:') and int(x.split()[1]) for x in r['status'].splitlines())]
    return dict(providers=hashes,retained_state=state,processes=rows,mountinfo=Path('/proc/self/mountinfo').read_text())

def replace(value):
    if isinstance(value,str):return value.replace(str(OLD),str(OUT)).replace(str(DATA/'gc2p'),str(PREFIX))
    if isinstance(value,list):return [replace(v) for v in value]
    if isinstance(value,dict):return {k:replace(v) for k,v in value.items()}
    return value

def begin_device(device):
    baseline=device.with_name(device.name+'.inode-baseline')
    if baseline.exists():raise ValueError('pending device transaction')
    device.rename(baseline)
    try:shutil.copytree(baseline,device,symlinks=True,copy_function=shutil.copy2)
    except BaseException:
        if device.exists():shutil.rmtree(device)
        baseline.rename(device)
        raise

def end_device(device):
    baseline=device.with_name(device.name+'.inode-baseline')
    measured=device.with_name(device.name+'.measured')
    if measured.exists():raise ValueError('existing measured device')
    device.rename(measured)
    baseline.rename(device)

def inner():
    save('actual-owner-before',retained())
    stage=PREPARED or OUT
    provider=FROZEN/'provider' if FROZEN else OUT/'provider';m=verify(provider,sha(provider/'snapshot.json'));verify(FROZEN/'rollback' if FROZEN else OUT/'rollback',PIN)
    if PREPARED:
        assert sha(provider/'snapshot.json')==sha(DATA/'native-proc-platform-trace-20261028-r1/frozen-receiving/provider/snapshot.json')
        assert PREFIX.is_dir() and (stage/'overlay').is_dir()
    target=Path(PATHS['libxsim_kernel.dylib']);metadata=target.stat();backup=target.read_bytes()
    save('rollback-installed-metadata',dict(sha256=sha(target),mode=metadata.st_mode,uid=metadata.st_uid,gid=metadata.st_gid,atime_ns=metadata.st_atime_ns,mtime_ns=metadata.st_mtime_ns))
    # Read-only original mount; mount process stays in this owner's container.
    mount=DATA/'native-credentials-runtime-mount';mount.mkdir(exist_ok=True)
    if not RT.exists():
        run('mount-runtime',['sh','-c','exec '+str(DATA/'apfs-fuse/build/apfs-fuse')+' -o ro,allow_other /mnt/DATA/xsim-linux-cache/runtime26-original-readonly.dmg '+str(mount)+' > '+str(OUT/'fuse.log')+' 2>&1 &'])
        for _ in range(100):
            if RT.exists():break
            time.sleep(.1)
    assert RT.exists()
    assert any(' '+str(mount)+' ' in l and 'ro' in l.split()[5].split(',') for l in Path('/proc/self/mountinfo').read_text().splitlines())
    pins={n:sha(RT/n) for n in ['sbin/launchd_sim','usr/libexec/lsd','usr/lib/system/host/liblaunch_sim.dylib']}
    assert pins['usr/libexec/lsd']=='c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1'
    save('original-pins',dict(images=pins,dmg_sha256=sha('/mnt/DATA/xsim-linux-cache/runtime26-original-readonly.dmg'),provider_snapshot_sha256=sha(provider/'snapshot.json')))
    if not PREPARED:
        assert not PREFIX.exists()
        run('clone-prefix',['cp','-a','--reflink=always',str(DATA/'gc2p'),str(PREFIX)])
        marker=PREFIX/'.init.pid'
        if marker.exists():marker.rename(PREFIX/'.init.pid.retained-copy')
        run('clone-bridge',['cp','-a','--reflink=always',str(provider/'retained-bridge'),str(PREFIX)+'-bridge'])
        from tools.prepare_native_overlay import prepare
        prepare(RT,OUT/'overlay',RT,provider/'libxsim_kernel_sim.dylib',provider/'libsystem_sim_kernel.dylib')
        shutil.copytree(OLD/'configuration',OUT/'configuration')
        run('clone-device',['cp','-a','--reflink=always',str(OLD/'device'),str(OUT/'device')])
        for p in (OUT/'configuration').rglob('*.plist'):
            p.write_bytes(plistlib.dumps(replace(plistlib.loads(p.read_bytes())),sort_keys=False))
        manifest=replace(json.loads((OLD/'configuration/manifest.json').read_text()));save('generated-staging',manifest)
        recipe=json.loads((DATA/'bootstrap-container-manager-startup-20261027-r1/account-recipe.json').read_text())
        for name,value in recipe['files'].items():
            p=PREFIX/'private/etc'/name;p.write_text(value['after_text']);p.chmod(int(value['mode'],8));os.chown(p,0,0)
    else:
        manifest=json.loads((stage/'generated-staging.json').read_text())
    spec=json.loads((DATA/'bootstrap-container-manager-startup-20261027-r1/future-run-spec.json').read_text())
    assert sha(spec['helper'])==spec['helper_sha256'] and sha(spec['numeric_wrapper'])==spec['numeric_wrapper_sha256']
    save('helper-contract',spec)
    caller=['env','DPREFIX='+str(PREFIX),'timeout','--kill-after=3','60','darling','shell','/bin/launchctl']
    log=PREFIX/'private/var/log/dserver.log'
    log_offset=log.stat().st_size if log.exists() else 0
    device=stage/'device'
    begin_device(device)
    installed=False
    try:
        target.write_bytes((provider/'libxsim_kernel.dylib').read_bytes());installed=True
        validation=OUT/'validation';validation.mkdir()
        env=['env','DPREFIX='+str(PREFIX),'DSERVER_LOG_LEVEL=debug','XSIM_LSD_RUNTIME_ROOT='+str(RT),'XSIM_LSD_VALIDATION_DIRECTORY='+str(validation)]
        run('candidate-start',env+['timeout','--kill-after=3','80','darling','shell','/usr/bin/id'],100)
        save('server-before-original',processes())
        run('load-original',caller+['load','/Volumes/SystemRoot'+str(stage/'configuration/parent-job.plist')])
        time.sleep(2)
        rows=processes();identities=[]
        for r in rows:
            if r['comm']!='mldr':continue
            maps=Path('/proc',str(r['pid']),'maps').read_text()
            if '/RuntimeRoot/sbin/launchd_sim' in maps:
                identities.append(dict(process=r,maps=maps,image_sha256=sha(RT/'sbin/launchd_sim')))
        save('original-launchd-identities',identities)
        assert identities,'original launchd_sim not observed after load'
        child=plistlib.loads((stage/'configuration/launchd_bootstrap.plist').read_bytes())['Bootstrap']['Child']
        darwin='/Volumes/SystemRoot'+str(stage)
        fresh='/Volumes/SystemRoot'+str(OUT)
        command=['env','DPREFIX='+str(PREFIX),'timeout','--kill-after=3','130','darling','shell','env','-i','XSIM_BOOTSTRAP_SPAWN_DEFAULT_STDIO=1','/Volumes/SystemRoot'+spec['numeric_wrapper'],'/Volumes/SystemRoot'+spec['helper'],darwin+'/overlay/usr/lib/system/host/liblaunch_sim.dylib',manifest['parent_service'],darwin+'/device/data',fresh+'/job-start.stdout.log',fresh+'/job-start.stderr.log',darwin+'/overlay/bin/launchctl','start','com.apple.lsd','--',*[k+'='+v for k,v in sorted(child.items())]]
        from tools.observe_native_launchctl_request import observe
        stop=threading.Event()
        observer=threading.Thread(target=observe,args=(OUT/'passive',PREFIX/'private/var/log/dserver.log',stop))
        observer.start()
        try:
            run('genuine-start',command,150,False)
            save('natural-command-return',dict(unix=time.time(),processes=processes()))
            time.sleep(60)
        finally:
            stop.set();observer.join()
        save('after-genuine-start',processes())
    finally:
        if installed:
            run('unload-original',caller+['unload','/Volumes/SystemRoot'+str(stage/'configuration/parent-job.plist')],80,False)
            run('shutdown-candidate',['env','DPREFIX='+str(PREFIX),'timeout','--kill-after=3','40','darling','shutdown'],55,False)
            for _ in range(100):
                if not [r for r in processes() if r['comm'] in ['darlingserver','mldr']]:break
                time.sleep(.1)
            assert not [r for r in processes() if r['comm'] in ['darlingserver','mldr']],'owner not quiet; refuse live overwrite'
            target.write_bytes(backup);os.chmod(target,metadata.st_mode);os.chown(target,metadata.st_uid,metadata.st_gid);os.utime(target,ns=(metadata.st_atime_ns,metadata.st_mtime_ns))
            if log.exists():
                with log.open('rb') as f:
                    f.seek(log_offset);(OUT/'whole-current-dserver.log').write_bytes(f.read())
            end_device(device)
            save('restored-owner',retained())

def main():
    global OUT,PREPARED,FROZEN
    parser=argparse.ArgumentParser()
    parser.add_argument('--prepared-input',type=Path)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--frozen-input',type=Path)
    args,_=parser.parse_known_args()
    if any((args.prepared_input,args.output,args.frozen_input)):
        if not all((args.prepared_input,args.output,args.frozen_input)):raise ValueError('all prepared parameters required')
        PREPARED=args.prepared_input.resolve();FROZEN=args.frozen_input.resolve();OUT=args.output.resolve()
        if OUT==PREPARED or '--inner' not in sys.argv and OUT.exists() and any(OUT.iterdir()):raise ValueError('fresh output required')
        OUT.mkdir(parents=True,exist_ok=True)

    if '--verify-retained' in sys.argv:
        save('final-retained-owner',retained());return 0
    if '--inner' in sys.argv:return inner()
    forwarded=[]
    if PREPARED:forwarded=['--prepared-input',str(PREPARED),'--output',str(OUT),'--frozen-input',str(FROZEN)]
    run('container-start',['docker','start','xsim-native-aux'])
    try:return run('measurement',['docker','exec','--user','root','xsim-native-aux',PYTHON,'-B','/workspace/tools/run_native_platform_trace.py','--inner',*forwarded],650,False)
    finally:
        run('container-stop',['docker','stop','xsim-native-aux'],120,False)
        run('container-final-state',['docker','inspect','-f','{{.State.Status}}','xsim-native-aux'])
if __name__=='__main__':sys.exit(main())
