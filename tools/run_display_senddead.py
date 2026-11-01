"""One display-owned SFB observation using existing server and host-service lifecycle.

Original backboardd runs as a launchd_sim UI job with the accepted display
prefix, overlay and original job semantics.
"""
import argparse
import hashlib
import json
import os
import plistlib
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import run_display_owned_server as owner

BASE = Path('/mnt/DATA/xsim-linux-cache')
PREFIX = BASE/'display-ofd-r7-prefix'
OVERLAY = BASE/'display-state-control-r3-overlay'
IMAGE = BASE/'apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A/Resources/Platforms/iphoneos/Library/PrivateFrameworks/SimFramebuffer.framework/SimFramebuffer'
SHA = '3e04c24394bb326e24e1c7fc7d5ce7e2244da0e67c43171e6176fdea9bbe6a09'
INIT = '-[_SFBSwapSurfaceFence initReturningPort:]'
SITES = [dict(name='source_create',symbol=INIT,offset=0xa93b-0xa892),
         dict(name='activation_return',symbol=INIT,offset=0xa9d8-0xa892),
         dict(name='senddead_handler',symbol='___42-[_SFBSwapSurfaceFence initReturningPort:]_block_invoke')]


def config_for(pid):
    return dict(starttime=owner.identity(pid)['birth'],image=str(IMAGE),image_sha256=SHA,sites=SITES)


def reap_debugger_helpers(timeout=5):
    """Consume adopted debugger helpers after the main debugger is waited."""
    waits=[]
    end=time.monotonic()+timeout
    cleanup_signal=signal.SIGTERM
    while True:
        try:pid,status=os.waitpid(-1,os.WNOHANG)
        except ChildProcessError:return waits
        if pid:
            waits.append(dict(pid=pid,raw_wait_status=status))
        elif time.monotonic()>=end:
            for path in Path('/proc').iterdir():
                if not path.name.isdecimal():continue
                try:
                    ident=owner.identity(int(path.name))
                    if ident['ppid']==os.getpid():os.kill(ident['pid'],cleanup_signal)
                except (FileNotFoundError,ProcessLookupError):continue
            cleanup_signal=signal.SIGKILL
            end=time.monotonic()+1
        else:time.sleep(.01)


def watch(out):
    out=Path(out)
    owner.enable_subreaper()
    end=time.monotonic()+180
    scanned=[]
    while time.monotonic()<end and not (out/'watch-stop').exists():
        for p in Path('/proc').iterdir():
            if not p.name.isdecimal(): continue
            try:
                argv=(p/'cmdline').read_bytes().split(b'\0')
                if not argv or argv[0] != ('/Volumes/SystemRoot'+str(OVERLAY/'usr/libexec/backboardd')).encode():continue
                ident=owner.identity(int(p.name))
                maps=(p/'maps').read_text()
                key=(ident['pid'],ident['birth'])
                if not any(v['pid']==ident['pid'] and v['birth']==ident['birth'] for v in scanned):
                    scanned.append(ident)
                    (out/('early-maps-'+p.name+'.txt')).write_text(maps)
                loaded=any(len(r:=l.split(maxsplit=5))==6 and r[5]==str(IMAGE) and 'x' in r[1] for l in maps.splitlines())
                if not loaded:continue
                if not any('/usr/libexec/backboardd' in l and 'x' in l.split()[1] for l in maps.splitlines()):continue
                (out/'target.json').write_text(json.dumps(dict(identity=ident,maps=maps,argv=[os.fsdecode(v) for v in argv]),indent=2))
                config=config_for(int(p.name))
                config['main_image_sha256']=hashlib.sha256((OVERLAY/'usr/libexec/backboardd').read_bytes()).hexdigest()
                (out/'observer-config.json').write_text(json.dumps(config,indent=2))
                command=['gdb','-q','-nx','-batch','-p',p.name,'-x',str(ROOT/'tools/display_senddead_observer.py')]
                env=dict(os.environ,XSIM_SIGNAL_CONFIG=json.dumps(config),PYTHONPATH=str(ROOT))
                tick=time.monotonic()
                with (out/'gdb.stdout').open('w') as stdout,(out/'gdb.stderr').open('w') as stderr:
                    proc=subprocess.Popen(command,env=env,stdout=stdout,stderr=stderr)
                    try:proc.wait(timeout=25)
                    except subprocess.TimeoutExpired:
                        proc.send_signal(signal.SIGINT)
                        proc.wait(timeout=10)
                (out/'debugger-helper-waits.json').write_text(json.dumps(reap_debugger_helpers(),indent=2))
                (out/'observer-command.json').write_text(json.dumps(dict(command=command,environment={'XSIM_SIGNAL_CONFIG':env['XSIM_SIGNAL_CONFIG'],'PYTHONPATH':str(ROOT)},exit_code=proc.returncode,elapsed_seconds=time.monotonic()-tick),indent=2))
                return
            except (FileNotFoundError,ProcessLookupError):continue
        time.sleep(.01)
    (out/'watch-result.json').write_text(json.dumps(dict(outcome='no-executable-SFB-target',scanned=scanned),indent=2))


def stage_ui(out):
    """Generate authored UI staging; reuse display-owned data and frozen adapters."""
    from tools.prepare_simulator_bootstrap import prepare, regenerate_exception_logging
    source=BASE/'display-liblaunch-spawn-contract-20261027-r1/configuration'
    manifest=json.loads((source/'manifest.json').read_text())
    env=json.loads((source/'environment.json').read_text())
    device=out/'device';device.mkdir()
    (device/'data').symlink_to(manifest['data_root'],target_is_directory=True)
    runtime=BASE/'host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
    trace='/Volumes/SystemRoot'+str(BASE/'display-lsd-r10/spawn-adapter-snapshot/XsimBootstrapSpawn.dylib')
    result=prepare(runtime,device,'/Volumes/SystemRoot'+str(OVERLAY),str(PREFIX),
        'xsim-display',manifest['device_udid'],'ui',env['SIMULATOR_HOST_HOME'],
        trace_library=trace,framebuffer_framework=env['SIMULATOR_FRAMEBUFFER_FRAMEWORK'],
        hid_system_manager=env['SIMULATOR_HID_SYSTEM_MANAGER'],
        device_type_profile=Path(env['SIMULATOR_CAPABILITIES'].removeprefix('/Volumes/SystemRoot')).with_name('profile.plist'),
        device_name=env['SIMULATOR_DEVICE_NAME'],container_user='root',
        child_environment={k:env[k] for k in ('DYLD_INSERT_LIBRARIES','XSIM_RUNTIME_HOST_INIT','XSIM_IOSURFACE_HOST_BRIDGE','XSIM_CA_SOFTWARE_RENDERER')})
    config=Path(result['configuration'])
    parent=config/'parent-job.plist'
    job=plistlib.loads(parent.read_bytes())
    job['ProgramArguments'].insert(0,'/Volumes/SystemRoot'+str(BASE/'bootstrap-host-rendezvous-numeric-v53-v2/bootstrap-numeric-exec'))
    parent.write_bytes(plistlib.dumps(job,sort_keys=False))
    m=json.loads((config/'manifest.json').read_text())
    m['generated_files']['parent-job.plist']=hashlib.sha256(parent.read_bytes()).hexdigest()
    (config/'manifest.json').write_text(json.dumps(m,indent=2))
    logs=out/'ui-logs';logs.mkdir()
    result=regenerate_exception_logging(config,out/'ui-configuration',str(PREFIX),
        '/Volumes/SystemRoot'+str(logs),log_all_jobs=True,mirror_os_log=True)
    (out/'ui-staging.json').write_text(json.dumps(result,indent=2))
    return out/'ui-configuration'


def run(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    owner.OUTPUT=out
    container_root=Path('/workspace')
    owner.SOURCE_ROOT=container_root
    D=['docker','exec','--user','root','--env','PYTHONPATH='+str(container_root),'xsim-display']
    def record(name,cmd,timeout=90):return owner.record(name,cmd,timeout)
    services=None; watcher=None; supervisor=False
    try:
        entry=json.loads(record('entry',D+['python3',str(container_root/'tools/run_display_owned_server.py'),'audit',BASE/'display-ofd-r7-provider/snapshot.json']))
        assert not entry['server'] and not entry['originals'] and not entry['zombies'], 'requires stopped owned baseline'
        record('disk-floor',[sys.executable,str(ROOT/'tools/disk_floor.py')])
        record('start-server',D[:2]+['--privileged','-d']+D[2:]+['python3',str(container_root/'tools/run_display_owned_server.py'),'serve',out,'senddead-server',PREFIX])
        supervisor=True
        deadline=time.monotonic()+50
        while not (out/'senddead-server/startup-completed').exists():
            if time.monotonic()>deadline:raise TimeoutError('server startup')
            time.sleep(.1)
        record('live',D+['python3',str(container_root/'tools/run_display_owned_server.py'),'audit',BASE/'display-ofd-r7-provider/snapshot.json'])
        from tools.run_display_host_services import Services
        services=Services(out);services.prefix=PREFIX
        services.d=['docker','exec','--user','root','--env','DPREFIX='+str(PREFIX),'xsim-display','darling','shell']
        services.start()
        if services.readiness_errors:raise RuntimeError(services.readiness_errors)
        watcher=subprocess.Popen(D+['python3',str(container_root/'tools/run_display_senddead.py'),'watch',str(out)],stdout=(out/'watch.stdout').open('w'),stderr=(out/'watch.stderr').open('w'))
        config=stage_ui(out)
        manifest=json.loads((config/'manifest.json').read_text())
        record('apple-inputs',D+['sha256sum',OVERLAY/'usr/libexec/backboardd',OVERLAY/'sbin/launchd_sim',IMAGE,BASE/'display-ofd-r7-provider/snapshot.json',BASE/'display-ofd-r7-capsule/snapshot.json'])
        caller=D+['env','DPREFIX='+str(PREFIX),'python3',str(container_root/'tools/run_display_owned_server.py'),'command',out/'original-owned','160','darling','shell']
        parent='/Volumes/SystemRoot'+str(config/'parent-job.plist')
        rendezvous='/Volumes/SystemRoot'+str(BASE/'bootstrap-host-rendezvous-numeric-v53-v2/bootstrap-host-rendezvous')
        tail=[manifest['darwin_runtime_root']+'/usr/lib/system/host/liblaunch_sim.dylib',manifest['parent_service']]
        record('original-disk-floor',[sys.executable,str(ROOT/'tools/disk_floor.py')])
        record('load-original',caller+['/bin/launchctl','load',parent],180)
        record('register-parent',[str(x).replace('original-owned','register-owned') for x in caller]+['/usr/bin/env','XSIM_BOOTSTRAP_REGISTRAR_EUID=1000',rendezvous,'register-parent',*tail],180)
        watcher.wait(timeout=220)
        record('unregister-parent',[str(x).replace('original-owned','unregister-owned') for x in caller]+['/usr/bin/env','XSIM_BOOTSTRAP_REGISTRAR_EUID=1000',rendezvous,'unregister-parent',*tail],180)
        record('unload-original',[str(x).replace('original-owned','unload-owned') for x in caller]+['/bin/launchctl','unload',parent],180)
    finally:
        (out/'watch-stop').touch()
        if watcher is not None:watcher.wait(timeout=40)
        if services is not None:services.close()
        if supervisor:
            record('stop-server',D+['touch',out/'senddead-server/stop'])
            until=time.monotonic()+30
            while not (out/'senddead-server/final.json').exists() and time.monotonic()<until:time.sleep(.1)
        record('final',D+['python3',str(container_root/'tools/run_display_owned_server.py'),'audit',BASE/'display-ofd-r7-provider/snapshot.json'])


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('mode',choices=('run','watch'));parser.add_argument('output',type=Path);args=parser.parse_args()
    (run if args.mode=='run' else watch)(args.output)
