"""Own the real frozen display receivers in the authenticated host user context."""
from tools.display_container import container_name
from tools.metal_host_config import (
    DEFAULT_M2V_CACHE_DIR,
    DEFAULT_METAL_SERVICE,
    DEFAULT_METAL_SNAPSHOT,
    build_vulkan_host_env,
    select_vk_icd,
    validate_guest_socket_path,
    verify_metal_snapshot,
)
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
import time
from tools import run_display_owned_server as owner
from tools.sfb_mode_configuration import load_mode_configuration, mode_arguments

KIT = owner.BASE/'display-host-bridge-installable-v3'
# The kit's own sfb-listener predates the SFB mode correction (9e4bdbd): it has no
# --scale/--refresh-centihz, so the advertised mode's refresh word is zero and
# QuartzCore's SimDisplay::map_surfaces publishes an empty mode set and zero size
# for display 1; SpringBoard's CADisplay update then returns no geometry
# (docs/native-display-progress.md, 2026-11-01 "Empty geometry traced to the old
# listener"). Launch the corrected frozen listener with the measured mode instead.
LISTENER_SNAPSHOT = owner.BASE/'display-hid-touch-property-host-handoff-20261024-sol-r1'
PADDING_ADDON = owner.BASE/'display-sfb-iosurface-padding-addon-v2'
# A replay may select another authenticated frozen display payload.
if os.environ.get('XSIM_DISPLAY_HOST_PROVIDER'):
    LISTENER_SNAPSHOT = PADDING_ADDON = Path(os.environ['XSIM_DISPLAY_HOST_PROVIDER'])
elif os.environ.get('XSIM_METAL_HOST_SNAPSHOT') and os.environ.get('XSIM_METAL_ENABLE') != '0':
    LISTENER_SNAPSHOT = PADDING_ADDON = Path(os.environ['XSIM_METAL_HOST_SNAPSHOT']) / 'display-provider'
if os.environ.get('XSIM_DISPLAY_HOST_KIT'):
    KIT = Path(os.environ['XSIM_DISPLAY_HOST_KIT'])
elif os.environ.get('XSIM_BUILD_OUTPUT'):
    KIT = Path(os.environ['XSIM_BUILD_OUTPUT'])/'host-kit'
MODE_CONFIGURATION = PADDING_ADDON/'host-mode-configuration.json'
METAL_SERVICE_LABEL = 'org.xsim.display.managed29.metal-sim-server'


def _metal_settings():
    raw_enable = os.environ.get('XSIM_METAL_ENABLE')
    raw_snapshot = os.environ.get('XSIM_METAL_HOST_SNAPSHOT')
    enabled = (raw_enable == '1') or (bool(raw_snapshot) and raw_enable != '0')
    snapshot = Path(raw_snapshot) if raw_snapshot else (DEFAULT_METAL_SNAPSHOT if enabled else None)
    lp_raw = os.environ.get('XSIM_LP_THREADS')
    lp_threads = int(lp_raw) if lp_raw else None
    vk_icd = select_vk_icd(os.environ.get('XSIM_VK_ICD')) if enabled else None
    return dict(
        enabled=enabled,
        snapshot=snapshot,
        service=os.environ.get('XSIM_METAL_SERVICE') or DEFAULT_METAL_SERVICE,
        vk_icd=vk_icd,
        lp_threads=lp_threads,
        m2v_cache_dir=Path(os.environ.get('XSIM_M2V_CACHE_DIR') or DEFAULT_M2V_CACHE_DIR),
        dumps=os.environ.get('XSIM_METAL_DUMPS', '0') == '1',
    )


def guest(path):
    return '/Volumes/SystemRoot'+str(Path(path).resolve())

def authenticate():
    manifest=KIT/'snapshot.json'
    data=json.loads(manifest.read_text())
    for name, sha in data['files'].items():
        p=KIT/name
        assert hashlib.sha256(p.read_bytes()).hexdigest()==sha, name
        assert not p.stat().st_mode & 0o222, name
    listener=LISTENER_SNAPSHOT/'sfb-listener'
    expected=json.loads((LISTENER_SNAPSHOT/'snapshot.json').read_text())['files']['sfb-listener']
    assert hashlib.sha256(listener.read_bytes()).hexdigest()==expected, listener
    assert not listener.stat().st_mode & 0o222, listener
    addon_manifest=PADDING_ADDON/'snapshot.json'
    addon_files=json.loads(addon_manifest.read_text())['files']
    for name in ('addon.json','iosurface-remote-server','XsimIOSurface.dylib',
                 'IOSurface.framework/IOSurface','IOSurface.framework/Versions/A/IOSurface'):
        image=PADDING_ADDON/name
        assert hashlib.sha256(image.read_bytes()).hexdigest()==addon_files[name], image
        assert not image.stat().st_mode & 0o222, image
    mode=load_mode_configuration(MODE_CONFIGURATION)
    assets=dict(snapshot=str(manifest),sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),files=data['files'],
                allocator=dict(path=str(PADDING_ADDON/'iosurface-remote-server'),
                    snapshot=str(addon_manifest),sha256=hashlib.sha256(addon_manifest.read_bytes()).hexdigest(),
                    files={n:addon_files[n] for n in ('iosurface-remote-server','XsimIOSurface.dylib',
                        'IOSurface.framework/IOSurface','IOSurface.framework/Versions/A/IOSurface')}),
                listener=dict(path=str(listener),sha256=expected,snapshot=str(LISTENER_SNAPSHOT/'snapshot.json')),
                mode=dict(path=str(MODE_CONFIGURATION),arguments=mode_arguments(mode)))
    metal=_metal_settings()
    if metal['enabled']:
        metal_snap=Path(metal['snapshot']).resolve()
        metal_manifest=verify_metal_snapshot(metal_snap)
        assets['metal']=dict(
            enabled=True,
            snapshot=str(metal_snap),
            snapshot_sha256=hashlib.sha256((metal_snap/'snapshot.json').read_bytes()).hexdigest(),
            service=metal['service'],
            vk_icd=metal['vk_icd'],
            lp_threads=metal['lp_threads'],
            m2v_cache_dir=str(metal['m2v_cache_dir']),
            dumps=metal['dumps'],
            files=metal_manifest['files'],
        )
    return assets

def listener_arguments(arguments, mode):
    """The manifest's sfb-listener argv with the corrected listener and the measured mode.

    The kit manifest carries only --width/--height; the corrected listener also needs
    --scale and --refresh-centihz, and the display must be named LCD so original
    +[CADisplay mainDisplay] selects it (e91f6fe).
    """
    args=list(arguments)
    args[0]=guest(LISTENER_SNAPSHOT/'sfb-listener')
    for flag in ('--width','--height'):
        i=args.index(flag); del args[i:i+2]
    i=args.index('--runtime')+1
    return args[:i]+mode_arguments(mode)+args[i:]+['--display-name','LCD']

def host_arguments(name, arguments, environment):
    """Select the frozen allocator and its matching framework/library copies.

    Other host adapters remain rebased to the kit. Simulator UI jobs use Apple's
    platform-7 IOSurface and the Remote service, not this platform-1 CPU library.
    """
    args=list(arguments); env=dict(environment)
    env['DYLD_FRAMEWORK_PATH']=guest(PADDING_ADDON)+':'+env['DYLD_FRAMEWORK_PATH']
    env['DYLD_LIBRARY_PATH']=guest(PADDING_ADDON)
    if name=='iosurface-remote-server':
        args[0]=guest(PADDING_ADDON/name)
        overrides=json.loads((PADDING_ADDON/'addon.json').read_text())['host_environment'][name]
        env.update({k:v.replace('<installed-bridge>',guest(PADDING_ADDON)) for k,v in overrides.items()})
        if os.environ.get('XSIM_IOSURFACE_QUIET') == '1':
            env['XSIM_IOSURFACE_QUIET'] = '1'
    elif name=='sfb-listener' and os.environ.get('XSIM_FRAME_TRACE') == '1':
        env['XSIM_FRAME_TRACE'] = '1'
    return args,env

def receiver_inventory():
    rows=[]
    names=('iosurface-remote-server','sfb-listener','indigo-input-bridge')
    images={guest(KIT/'bridge'/n):KIT/'bridge'/n for n in names}
    images[guest(PADDING_ADDON/'iosurface-remote-server')]=PADDING_ADDON/'iosurface-remote-server'
    images[guest(LISTENER_SNAPSHOT/'sfb-listener')]=LISTENER_SNAPSHOT/'sfb-listener'
    metal=_metal_settings()
    if metal['enabled'] and metal['snapshot'] is not None:
        server_bin=Path(metal['snapshot']).resolve()/'metal-sim-server'
        images[guest(server_bin)]=server_bin
    for p in Path('/proc').iterdir():
        if not p.name.isdecimal(): continue
        try:
            argv=(p/'cmdline').read_bytes().split(b'\0')
            if not argv or os.fsdecode(argv[0]) not in images: continue
            status=(p/'status').read_text(); maps=(p/'maps').read_text()
            uid=next(l.split()[1:] for l in status.splitlines() if l.startswith('Uid:'))
            assert uid[:2]==['0','0'], (p,uid)
            image=images[os.fsdecode(argv[0])]
            inode=image.stat().st_ino
            matching=[l for l in maps.splitlines() if len(l.split())>4 and l.split()[4]==str(inode)]
            assert matching, (p,image,inode)
            rows.append(dict(identity=owner.identity(int(p.name)),uids=uid,status=status,maps=maps,
                environment=(p/'environ').read_bytes().hex(),image=str(image),
                image_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),image_inode=inode,image_mappings=matching))
        except (FileNotFoundError,ProcessLookupError): continue
    return rows

def rebase_host_kit(value, kit):
    import re
    value=value.replace('/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-ui-bridge-handoff-v1', guest(kit))
    if os.environ.get('XSIM_DISPLAY_HOST_KIT') or os.environ.get('XSIM_BUILD_OUTPUT'):
        value=re.sub(r'/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/[^:\s]*/host-kit/bridge', lambda _: guest(kit), value)
    return value


class Services:
    def __init__(self, output, prefix=None):
        self.out=Path(output); self.jobs=[]; self.processes=[]; self.sockets_owned=False; self.readiness_errors=[]
        socket_root=self.out.resolve() if os.environ.get('XSIM_BUILD_OUTPUT') else owner.BASE
        self.frame=socket_root/'display-m29f.sock'
        self.input=socket_root/'display-m29i.sock'
        self.metal_sock=socket_root/'mvh.sock'
        self.metal_enabled=False
        self._metal_log_file=None
        self.prefix=Path(prefix) if prefix is not None else owner.BASE/'display-l10-prefix'
        self.d=['docker','exec','--user','root','--env','DPREFIX='+str(self.prefix),container_name(),'darling','shell']
        self.kit=KIT/'bridge'
        self.sequence=0
        self._lock=threading.Lock()
        self.extra_service_tasks=[]

    def command(self, name, arguments, timeout=60):
        with self._lock:
            self.sequence+=1
            seq=self.sequence
        prefix=self.d[:self.d.index('darling')]
        return owner.record(name,prefix+['python3','-B',str(owner.SOURCE_ROOT/'tools/run_display_owned_server.py'),'command',self.out/('managed-command-'+str(seq)),str(timeout),'darling','shell',*arguments],timeout+20)

    def wait(self, path, marker, seconds=30):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            if path.exists() and marker in path.read_text(errors='replace'): return
            time.sleep(.05)
        raise RuntimeError('actual readiness absent: '+str(path)+' '+marker)

    def _wait_vulkan_ready(self, proc, path, seconds=20):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            if proc.poll() is not None:
                tail=path.read_text(errors='replace')[-2000:] if path.exists() else ''
                raise RuntimeError(f'metal-vulkan-host exited early with code {proc.returncode}: {tail}')
            if path.exists() and 'metal-vulkan-host ready ' in path.read_text(errors='replace'):
                return
            time.sleep(.05)
        raise RuntimeError('actual readiness absent: '+str(path)+' metal-vulkan-host ready ')

    def _receiver_record(self, service_name, metal_snapshot=None):
        cmd=['docker','exec','--user','root','--env','PYTHONPATH='+str(owner.SOURCE_ROOT)]
        if metal_snapshot is not None:
            cmd.extend(['--env','XSIM_METAL_ENABLE=1','--env','XSIM_METAL_HOST_SNAPSHOT='+str(metal_snapshot)])
        if os.environ.get('XSIM_DISPLAY_HOST_PROVIDER'):
            cmd.extend(['--env','XSIM_DISPLAY_HOST_PROVIDER='+os.environ['XSIM_DISPLAY_HOST_PROVIDER']])
        if os.environ.get('XSIM_DISPLAY_HOST_KIT'):
            cmd.extend(['--env','XSIM_DISPLAY_HOST_KIT='+os.environ['XSIM_DISPLAY_HOST_KIT']])
        if os.environ.get('XSIM_BUILD_OUTPUT'):
            cmd.extend(['--env','XSIM_BUILD_OUTPUT='+os.environ['XSIM_BUILD_OUTPUT']])
        cmd.extend([container_name(),'python3','-B','-c','import json;from tools.run_display_host_services import receiver_inventory;print(json.dumps(receiver_inventory(),indent=2))'])
        owner.record('receiver-'+service_name, cmd)

    def start(self):
        assets=authenticate()
        (self.out/'host-assets.json').write_text(json.dumps(assets,indent=2))
        mode=load_mode_configuration(MODE_CONFIGURATION) if assets else None
        metal=_metal_settings()
        self.metal_enabled=bool(metal['enabled'])
        guest_metal_sock=None
        for p in (self.frame,self.input):
            if len(guest(p).encode()) >= 104: raise ValueError('Darwin socket path exceeds sockaddr_un')
            if p.exists(): raise RuntimeError('socket already owned: '+str(p))
        if self.metal_enabled:
            guest_metal_sock=validate_guest_socket_path(self.metal_sock)
            if self.metal_sock.exists(): raise RuntimeError('socket already owned: '+str(self.metal_sock))
        self.sockets_owned=True
        desktop = os.environ.get('XSIM_DISPLAY_DESKTOP')
        if desktop:
            from tools.display_data_snapshots import qualify_desktop
            qualify_desktop(self.out, desktop)
        else:
            x=subprocess.Popen(['Xvfb','-displayfd','1','-screen','0','800x1000x24','-nolisten','tcp'],stdout=subprocess.PIPE,stderr=(self.out/'xvfb.stderr').open('wb'))
            self.processes.append(x)
            number=x.stdout.readline().decode().strip()
            assert number.isdecimal()
            desktop = ':'+number
        env=dict(os.environ,DISPLAY=desktop,QT_QPA_PLATFORM='xcb',QT_XCB_NO_XI2='1')
        command=[str(self.kit/'xsim-display'),'--socket',str(self.frame),'--input-socket',str(self.input),'--report',str(self.out/'viewer-report.json')]
        (self.out/'viewer-command.json').write_text(json.dumps(dict(command=command,DISPLAY=env['DISPLAY'])))
        if os.environ.get('XSIM_DISPLAY_FRAME_CAPTURE') == '1':
            command = ['python3', str(owner.SOURCE_ROOT/'tools/capture_display_frames.py'), str(self.out), *command]
        v=subprocess.Popen(command,env=env,stdout=(self.out/'viewer.stdout').open('wb'),stderr=(self.out/'viewer.stderr').open('wb'))
        self.processes.append(v)
        end=time.monotonic()+10
        while not(self.frame.is_socket() and self.input.is_socket()):
            if v.poll() is not None or time.monotonic()>end: raise RuntimeError('real Qt sockets absent')
            time.sleep(.05)
        metal_snapshot=None
        if self.metal_enabled:
            metal_snapshot=Path(metal['snapshot']).resolve()
            m2v_cache=Path(metal['m2v_cache_dir'])
            m2v_cache.mkdir(parents=True, exist_ok=True)
            mvh_log=self.out/'metal-vulkan-host.log'
            self._metal_log_file=mvh_log.open('w', encoding='utf-8')
            mvh_env=build_vulkan_host_env(vk_icd=metal['vk_icd'], lp_threads=metal['lp_threads'])
            mvh_cmd=[str(metal_snapshot/'metal-vulkan-host'),'--socket',str(self.metal_sock),'--cache-dir',str(m2v_cache)]
            if os.environ.get('XSIM_FRAME_TRACE') == '1':
                mvh_env['XSIM_FRAME_TRACE'] = '1'
                mvh_cmd.append('--frame-trace')
            mvh=subprocess.Popen(
                mvh_cmd,
                stdout=self._metal_log_file,stderr=subprocess.STDOUT,env=mvh_env,
            )
            self.processes.append(mvh)
            self._wait_vulkan_ready(mvh, mvh_log, seconds=20)
        manifest=json.loads((self.kit/'ui-bridge-manifest.json').read_text())
        selected=['iosurface-remote-server','sfb-listener','indigo-input-bridge']
        tasks=[]
        for name in selected:
            spec=next(s for s in manifest['host_processes_in_order'] if s['name']==name)
            def rebase(value):
                value = rebase_host_kit(value, self.kit)
                return value.replace('<darwin frame socket>',guest(self.frame)).replace('<darwin input socket>',guest(self.input))
            environment={k:rebase(v) for k,v in spec['environment'].items()}
            args=[rebase(v) for v in spec['arguments']]
            args,environment=host_arguments(name,args,environment)
            environment=[k+'='+v for k,v in environment.items()]
            if name=='sfb-listener' and mode: args=listener_arguments(args,mode)
            label='org.xsim.display.managed29.'+name
            log=self.out/(name+'.log')
            cmd=self.d+[guest(self.kit/'launchctl-context'),'submit','-l',label,'-o',guest(log),'-e',guest(log),'--','/usr/bin/env',*environment,*args]
            # Add before submission, so a partially completed request is removed too.
            self.jobs.append(label)
            tasks.append((name,cmd[len(self.d):],log,spec['ready_marker']))
        def _start_service(name, command_args, log, ready_marker):
            self.command('submit-'+name,command_args)
            try:
                self.wait(log,ready_marker)
            except RuntimeError as error:
                with self._lock:
                    self.readiness_errors.append(dict(service=name,error=repr(error)))
        if self.metal_enabled:
            display_provider=metal_snapshot/'display-provider'
            metal_env=[
                'XSIM_HOST_BOOTSTRAP_CONTEXT=inherited',
                'DYLD_FORCE_FLAT_NAMESPACE=1',
                'XSIM_HOST_XPC_STRING_WIRE=1',
                'XSIM_HOST_XPC_SHMEM_WIRE=1',
                'DYLD_LIBRARY_PATH='+guest(display_provider),
                'DYLD_FRAMEWORK_PATH='+guest(display_provider),
                'DYLD_INSERT_LIBRARIES='+':'.join([
                    guest(self.kit/'XsimUlock.dylib'),
                    guest(self.kit/'XsimXPCStringWire.dylib'),
                    guest(metal_snapshot/'XsimXPCShmemWire.dylib'),
                ]),
            ]
            if os.environ.get('XSIM_FRAME_TRACE') == '1':
                metal_env.append('XSIM_FRAME_TRACE=1')
            metal_args=[
                guest(metal_snapshot/'metal-sim-server'),
                '--service',metal['service'],
                '--vulkan-socket',guest_metal_sock,
                '--version','3',
            ]
            if metal['dumps']:
                dumps_dir=self.out/'metal-dumps'
                dumps_dir.mkdir(parents=True,exist_ok=True)
                metal_args.extend(['--dump-dir',guest(dumps_dir)])
            metal_log=self.out/'metal-sim-server.log'
            metal_cmd=self.d+[guest(self.kit/'launchctl-context'),'submit','-l',METAL_SERVICE_LABEL,'-o',guest(metal_log),'-e',guest(metal_log),'--','/usr/bin/env',*metal_env,*metal_args]
            self.jobs.append(METAL_SERVICE_LABEL)
            tasks.append(('metal-sim-server',metal_cmd[len(self.d):],metal_log,'metal-sim-server ready service='+metal['service']))
        extra_tasks=list(getattr(self,'extra_service_tasks',()))
        max_workers=max(1,len(tasks)+len(extra_tasks))
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
            futures=[pool.submit(_start_service,*task) for task in tasks]
            for _,extra_fn in extra_tasks:
                futures.append(pool.submit(extra_fn))
            for fut in futures:
                fut.result()
        self._receiver_record('all', metal_snapshot if self.metal_enabled else None)
        if self.metal_enabled:
            self._receiver_record('metal-sim-server', metal_snapshot)
        if os.environ.get('XSIM_FAST_SHUTDOWN') != '1':
            self.command('managed-job-list',[guest(self.kit/'launchctl-context'),'list'])
        (self.out/'managed-ready.json').write_text(json.dumps(dict(jobs=self.jobs,prefix=str(self.prefix),readiness_errors=self.readiness_errors,passed=not self.readiness_errors)))

    def close(self):
        errors=[]
        if self.jobs and os.environ.get('XSIM_FAST_SHUTDOWN') != '1':
            def _remove_job(label):
                self.command('remove-'+label,[guest(self.kit/'launchctl-context'),'remove',label],20)
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(self.jobs)) as pool:
                futures=[pool.submit(_remove_job,label) for label in reversed(self.jobs)]
                for fut in futures:
                    try: fut.result()
                    except Exception as e: errors.append(repr(e))
        for p in reversed(self.processes):
            if p.poll() is None: p.terminate()
            try: p.wait(timeout=10)
            except subprocess.TimeoutExpired: p.kill();p.wait(timeout=5)
        if self._metal_log_file is not None:
            self._metal_log_file.close()
            self._metal_log_file=None
        if self.sockets_owned:
            owned=[self.frame,self.input]
            if self.metal_enabled:
                owned.append(self.metal_sock)
            for p in owned: p.unlink(missing_ok=True)
        (self.out/'managed-cleanup.json').write_text(json.dumps(dict(removal_errors=errors,process_exits=[p.returncode for p in self.processes])))
