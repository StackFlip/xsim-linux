"""Own the real frozen display receivers in the authenticated host user context."""
from tools.display_container import container_name
import hashlib
import json
import os
from pathlib import Path
import subprocess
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
if os.environ.get('XSIM_BUILD_OUTPUT'):
    KIT = Path(os.environ['XSIM_BUILD_OUTPUT'])/'host-kit'
MODE_CONFIGURATION = PADDING_ADDON/'host-mode-configuration.json'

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
    return dict(snapshot=str(manifest),sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),files=data['files'],
                allocator=dict(path=str(PADDING_ADDON/'iosurface-remote-server'),
                    snapshot=str(addon_manifest),sha256=hashlib.sha256(addon_manifest.read_bytes()).hexdigest(),
                    files={n:addon_files[n] for n in ('iosurface-remote-server','XsimIOSurface.dylib',
                        'IOSurface.framework/IOSurface','IOSurface.framework/Versions/A/IOSurface')}),
                listener=dict(path=str(listener),sha256=expected,snapshot=str(LISTENER_SNAPSHOT/'snapshot.json')),
                mode=dict(path=str(MODE_CONFIGURATION),arguments=mode_arguments(mode)))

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
    return args,env

def receiver_inventory():
    rows=[]
    for p in Path('/proc').iterdir():
        if not p.name.isdecimal(): continue
        try:
            argv=(p/'cmdline').read_bytes().split(b'\0')
            names=('iosurface-remote-server','sfb-listener','indigo-input-bridge')
            images={guest(KIT/'bridge'/n):KIT/'bridge'/n for n in names}
            images[guest(PADDING_ADDON/'iosurface-remote-server')]=PADDING_ADDON/'iosurface-remote-server'
            images[guest(LISTENER_SNAPSHOT/'sfb-listener')]=LISTENER_SNAPSHOT/'sfb-listener'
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
    if os.environ.get('XSIM_BUILD_OUTPUT'):
        value=re.sub(r'/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/[^:\s]*/host-kit/bridge', lambda _: guest(kit), value)
    return value


class Services:
    def __init__(self, output, prefix=None):
        self.out=Path(output); self.jobs=[]; self.processes=[]; self.sockets_owned=False; self.readiness_errors=[]
        self.frame=owner.BASE/('clean-m29f.sock' if os.environ.get('XSIM_BUILD_OUTPUT') else 'display-m29f.sock')
        self.input=owner.BASE/('clean-m29i.sock' if os.environ.get('XSIM_BUILD_OUTPUT') else 'display-m29i.sock')
        self.prefix=Path(prefix) if prefix is not None else owner.BASE/'display-l10-prefix'
        self.d=['docker','exec','--user','root','--env','DPREFIX='+str(self.prefix),container_name(),'darling','shell']
        self.kit=KIT/'bridge'
        self.sequence=0

    def command(self, name, arguments, timeout=60):
        self.sequence+=1
        prefix=self.d[:self.d.index('darling')]
        return owner.record(name,prefix+['python3','-B',str(owner.SOURCE_ROOT/'tools/run_display_owned_server.py'),'command',self.out/('managed-command-'+str(self.sequence)),str(timeout),'darling','shell',*arguments],timeout+20)

    def wait(self, path, marker, seconds=30):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            if path.exists() and marker in path.read_text(errors='replace'): return
            time.sleep(.05)
        raise RuntimeError('actual readiness absent: '+str(path)+' '+marker)

    def start(self):
        assets=authenticate()
        (self.out/'host-assets.json').write_text(json.dumps(assets,indent=2))
        mode=load_mode_configuration(MODE_CONFIGURATION) if assets else None
        for p in (self.frame,self.input):
            if len(guest(p).encode()) >= 104: raise ValueError('Darwin socket path exceeds sockaddr_un')
            if p.exists(): raise RuntimeError('socket already owned: '+str(p))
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
        manifest=json.loads((self.kit/'ui-bridge-manifest.json').read_text())
        selected=['iosurface-remote-server','sfb-listener','indigo-input-bridge']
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
            self.command('submit-'+name,cmd[len(self.d):])
            try:
                self.wait(log,spec['ready_marker'])
            except RuntimeError as error:
                self.readiness_errors.append(dict(service=name,error=repr(error)))
            finally:
                owner.record('receiver-'+name,['docker','exec','--user','root','--env','PYTHONPATH='+str(owner.SOURCE_ROOT),container_name(),'python3','-B','-c','import json;from tools.run_display_host_services import receiver_inventory;print(json.dumps(receiver_inventory(),indent=2))'])
        self.command('managed-job-list',[guest(self.kit/'launchctl-context'),'list'])
        (self.out/'managed-ready.json').write_text(json.dumps(dict(jobs=self.jobs,prefix=str(self.prefix),readiness_errors=self.readiness_errors,passed=not self.readiness_errors)))

    def close(self):
        errors=[]
        for label in reversed(self.jobs):
            try: self.command('remove-'+label,[guest(self.kit/'launchctl-context'),'remove',label],20)
            except Exception as e: errors.append(repr(e))
        for p in reversed(self.processes):
            if p.poll() is None: p.terminate()
            try: p.wait(timeout=10)
            except subprocess.TimeoutExpired: p.kill();p.wait(timeout=5)
        if self.sockets_owned:
            for p in (self.frame,self.input): p.unlink(missing_ok=True)
        (self.out/'managed-cleanup.json').write_text(json.dumps(dict(removal_errors=errors,process_exits=[p.returncode for p in self.processes])))
