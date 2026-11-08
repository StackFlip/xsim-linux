"""Kernel-owned systemstatus launch, request capture and bounded cleanup."""
import hashlib
import json
import os
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.observe_native_getcwd import record

CACHE=Path('/mnt/DATA/xsim-linux-cache')
OUT=CACHE/'kernel-systemstatusd-spawn45-20261108-r2'
PREFIX=CACHE/'nps89p'
OVERLAY=CACHE/'ios26-access-extended-v88-overlay'
RUNTIME=Path('/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
SNAPSHOT=CACHE/'native-sandbox-posix-shm-v89/snapshot'


def check_owner():
    from tools.run_filesystem_identity_kernel import OWNER_HOSTNAME
    if Path('/etc/hostname').read_text().strip()!=OWNER_HOSTNAME:
        raise RuntimeError('kernel container required')


def run(name,command,timeout=120):
    return record(OUT,name,command,timeout)


def select_adapter(maps):
    paths={fields[5] for line in maps.splitlines()
           if len(fields:=line.split(maxsplit=5))==6 and 'x' in fields[1]
           and fields[5].endswith('/libxsim_kernel_base.dylib')}
    if len(paths)!=1:raise ValueError('one mapped spawn adapter required')
    return paths.pop()


def require_capture(stdout):
    records=[json.loads(line.split(' ',1)[1]) for line in stdout.splitlines()
             if line.startswith('XSIM_REGISTRATION_RESULT ')]
    if len(records)!=1 or records[0].get('error'):
        raise RuntimeError('observer did not capture: '+repr(records))
    events=records[0]['events']
    requests=[e for e in events if e['kind']=='request' and e.get('label')=='com.apple.systemstatusd']
    if not requests:raise RuntimeError('systemstatusd spawn request absent')
    for request in requests:
        if not any(e['kind']=='result' and e['request']['thread']==request['thread']
                   and e['request']['registers']['rsp']==request['registers']['rsp']
                   and e['thread']==request['thread'] for e in events):
            raise RuntimeError('systemstatusd request has no paired return')
    return records[0]


def main():
    global OUT
    check_owner()
    if len(sys.argv)>1:
        if sys.argv[1] not in ('2','3'):raise ValueError('capture limited to three attempts')
        OUT=CACHE/('kernel-systemstatusd-spawn45-20261108-r2-attempt'+sys.argv[1])
    OUT.mkdir(exist_ok=False)
    from tools.run_bootstrap_lsd_user_container import census
    rows=census()
    if any(p['comm'] in ('darlingserver','mldr') and p['state']!='Z' for p in rows):
        raise RuntimeError('owner already live')
    (OUT/'entry-census.json').write_text(json.dumps(rows))
    marker=PREFIX/'.init.pid'
    if marker.exists():
        pid=int(marker.read_text());matches=[p for p in rows if p['pid']==pid]
        if matches and not (matches[0]['comm']=='darlingserver' and matches[0]['state']=='Z'):
            raise RuntimeError('untrusted prefix marker')
        (OUT/'prior-init-pid').write_bytes(marker.read_bytes());marker.unlink()
    mounts=Path('/proc/self/mountinfo').read_text()
    if not any(l.split()[4]=='/ios-mount-root' for l in mounts.splitlines()):
        run('mount', [str(CACHE/'apfs-fuse/build/apfs-fuse'),'-o','ro,allow_other','/runtime-image.dmg','/ios-mount-root']).check_returncode()
    end=time.monotonic()+30
    while not (RUNTIME/'sbin/launchd_sim').is_file() and time.monotonic()<end:time.sleep(.1)
    pins={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [RUNTIME/'sbin/launchd_sim',RUNTIME/'usr/libexec/xpcproxy_sim',RUNTIME/'System/Library/PrivateFrameworks/SystemStatusServer.framework/Support/systemstatusd',SNAPSHOT/'snapshot.json']}
    (OUT/'pins.json').write_text(json.dumps(pins,indent=2))
    from tools.prepare_simulator_bootstrap import prepare,regenerate_runtime_service
    prepared=OUT/'device'
    manifest=prepare(RUNTIME,prepared,'/Volumes/SystemRoot'+str(OVERLAY),str(PREFIX),'xsim-native',None,'ui','/home/sal',job_labels=['com.apple.notifyd'],container_user='root')
    config=Path(manifest['configuration'])
    staged=OUT/'systemstatus-configuration'
    regenerate_runtime_service(config,staged,'com.apple.systemstatusd',original_symlink=True)
    import shutil
    shutil.copy2(staged/'manifest.json',config/'manifest.json')
    source=RUNTIME/'System/Library/LaunchDaemons/com.apple.systemstatusd.plist'
    (config/'jobs/com.apple.systemstatusd.plist').symlink_to(os.path.relpath(source,config/'jobs'))
    command=['env','DPREFIX='+str(PREFIX),'darling','shell']
    try:
        run('startup',command+['/usr/bin/true']).check_returncode()
        servers=[p for p in census() if p['comm']=='darlingserver' and p['state']!='Z']
        assert len(servers)==1 and servers[0]['argv'][1]==str(PREFIX)
        server=servers[0]
        run('runtime-alias',['nsenter','-t',str(server['pid']),'-m','--','mount','--bind','/ios-mount-root','/ios-mount']).check_returncode()
        for i,c in enumerate(json.loads((config/'commands.json').read_text())['prepare_prefix']):
            run('setup'+str(i),command+c[c.index('shell')+1:]).check_returncode()
        run('load',command+['/bin/launchctl','load','/Volumes/SystemRoot'+str(config/'parent-job.plist')]).check_returncode()
        end=time.monotonic()+90;target=None
        while time.monotonic()<end and target is None:
            for p in census():
                if p['comm']!='mldr' or p['state']=='Z':continue
                try:
                    maps=Path('/proc',str(p['pid']),'maps').read_text()
                    if '/RuntimeRoot/sbin/launchd_sim\n' in maps and '/libxsim_kernel_base.dylib\n' in maps:target=p;break
                except FileNotFoundError:pass
            time.sleep(.2)
        if target is None:raise RuntimeError('original launchd did not map')
        (OUT/'launchd-identity.json').write_text(json.dumps(dict(process=target,maps=maps),indent=2))
        from tools.observe_systemstatus_spawn import stages,render
        from xsim.macho import MachO
        def image(path):
            raw=path.read_bytes();m=MachO(raw);text=next(s for s in m.segments if s.name=='__TEXT')
            return dict(image=str(path),sha256=hashlib.sha256(raw).hexdigest(),text_vm=text.address,fat_offset=raw.find(m.data[:32])),m
        adapter=select_adapter(maps)
        cfg,m=image(Path('/proc',str(target['pid']),'root')/adapter.lstrip('/'))
        cfg['image']=adapter
        mainpath=Path(next(l.split(maxsplit=5)[5] for l in maps.splitlines() if 'r-x' in l and l.endswith('/RuntimeRoot/sbin/launchd_sim')))
        maininfo=image(RUNTIME/'sbin/launchd_sim')[0];maininfo['image']=str(mainpath)
        images={'launchd':maininfo}
        for line in maps.splitlines():
            fields=line.split(maxsplit=5)
            if len(fields)!=6 or 'x' not in fields[1] or not fields[5].endswith('.dylib'):continue
            path=fields[5]
            info,_=image(Path('/proc',str(target['pid']),'root')/path.lstrip('/'));info['image']=path
            images[path]=info
        cfg.update(images=images,pid=target['pid'],start_ticks=target['start'],initial=['request'],stages=stages(m.symbols['_xsim_sys_posix_spawn']),max_events=80,release_path=str(OUT/'armed'))
        script=OUT/'observer.gdb';script.write_text(render(cfg,Path('/workspace')))
        import threading
        def trigger():
            end=time.monotonic()+20
            while not (OUT/'armed').exists() and time.monotonic()<end:time.sleep(.1)
            if not (OUT/'armed').exists():return
            build=CACHE/'kernel-systemstatusd-spawn45-20261108-r2-build'
            darwin=lambda p:'/Volumes/SystemRoot'+str(p)
            environment=json.loads((config/'environment.json').read_text())
            request=command+['env','-i','XSIM_BOOTSTRAP_SPAWN_DEFAULT_STDIO=1',darwin(build/'bootstrap_numeric_exec'),darwin(build/'bootstrap_runtime_launch'),darwin(OVERLAY/'usr/lib/system/host/liblaunch_sim.dylib'),manifest['parent_service'],manifest['darwin_data_root'],darwin(OUT/'child.stdout'),darwin(OUT/'child.stderr'),darwin(OVERLAY/'bin/launchctl'),'start','com.apple.systemstatusd','--',*[k+'='+v for k,v in environment.items()]]
            run('trigger',request,90)
        worker=threading.Thread(target=trigger);worker.start()
        observer_result=run('observer',['nsenter','-t',str(server['pid']),'-m','--','timeout','--signal=INT','--kill-after=5','60','gdb','-q','-nx','-batch','-p',str(target['pid']),'-x',str(script)],75)
        worker.join()
        require_capture(observer_result.stdout.decode(errors='replace'))
    finally:
        run('shutdown',['env','DPREFIX='+str(PREFIX),'darling','shutdown'],30)
        (OUT/'final-census.json').write_text(json.dumps(census(),indent=2))
        logs=list((prepared/'data/Library/Logs').glob('*'))+list((PREFIX/'private/var/tmp').glob('*/launchd.log'))
        for i,path in enumerate(logs):
            if path.is_file():
                with path.open('rb') as f:f.seek(max(0,path.stat().st_size-2000000));data=f.read()
                (OUT/('log-'+str(i)+'.txt')).write_bytes(data)
                (OUT/('log-'+str(i)+'.path')).write_text(str(path))

if __name__=='__main__':main()
