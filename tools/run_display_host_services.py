"""Own the real frozen display receivers in the authenticated host user context."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from tools import run_display_owned_server as owner

KIT = owner.BASE/'display-host-bridge-installable-v3'

def guest(path):
    return '/Volumes/SystemRoot'+str(Path(path).resolve())

def authenticate():
    manifest=KIT/'snapshot.json'
    data=json.loads(manifest.read_text())
    for name, sha in data['files'].items():
        p=KIT/name
        assert hashlib.sha256(p.read_bytes()).hexdigest()==sha, name
        assert not p.stat().st_mode & 0o222, name
    return dict(snapshot=str(manifest),sha256=hashlib.sha256(manifest.read_bytes()).hexdigest(),files=data['files'])

def receiver_inventory():
    rows=[]
    for p in Path('/proc').iterdir():
        if not p.name.isdecimal(): continue
        try:
            argv=(p/'cmdline').read_bytes().split(b'\0')
            names=('iosurface-remote-server','sfb-listener','indigo-input-bridge')
            if not argv or os.fsdecode(argv[0]) not in [guest(KIT/'bridge'/n) for n in names]: continue
            status=(p/'status').read_text(); maps=(p/'maps').read_text()
            uid=next(l.split()[1:] for l in status.splitlines() if l.startswith('Uid:'))
            assert uid[:2]==['0','0'], (p,uid)
            image=KIT/'bridge'/Path(os.fsdecode(argv[0])).name
            inode=image.stat().st_ino
            matching=[l for l in maps.splitlines() if len(l.split())>4 and l.split()[4]==str(inode)]
            assert matching, (p,image,inode)
            rows.append(dict(identity=owner.identity(int(p.name)),uids=uid,status=status,maps=maps,
                environment=(p/'environ').read_bytes().hex(),image=str(image),
                image_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),image_inode=inode,image_mappings=matching))
        except (FileNotFoundError,ProcessLookupError): continue
    return rows

class Services:
    def __init__(self, output):
        self.out=Path(output); self.jobs=[]; self.processes=[]; self.sockets_owned=False; self.readiness_errors=[]
        self.frame=owner.BASE/'display-m29f.sock'
        self.input=owner.BASE/'display-m29i.sock'
        self.prefix=owner.BASE/'display-l10-prefix'
        self.d=['docker','exec','--user','root','--env','DPREFIX='+str(self.prefix),'xsim-display','darling','shell']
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
        (self.out/'host-assets.json').write_text(json.dumps(authenticate(),indent=2))
        for p in (self.frame,self.input):
            if len(guest(p).encode()) >= 104: raise ValueError('Darwin socket path exceeds sockaddr_un')
            if p.exists(): raise RuntimeError('socket already owned: '+str(p))
        self.sockets_owned=True
        x=subprocess.Popen(['Xvfb','-displayfd','1','-screen','0','800x1000x24','-nolisten','tcp'],stdout=subprocess.PIPE,stderr=(self.out/'xvfb.stderr').open('wb'))
        self.processes.append(x)
        number=x.stdout.readline().decode().strip()
        assert number.isdecimal()
        env=dict(os.environ,DISPLAY=':'+number,QT_QPA_PLATFORM='xcb',QT_XCB_NO_XI2='1')
        command=[str(self.kit/'xsim-display'),'--socket',str(self.frame),'--input-socket',str(self.input),'--report',str(self.out/'viewer-report.json')]
        (self.out/'viewer-command.json').write_text(json.dumps(dict(command=command,DISPLAY=env['DISPLAY'])))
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
            old='/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-ui-bridge-handoff-v1'
            def rebase(value):
                return value.replace(old,guest(self.kit)).replace('<darwin frame socket>',guest(self.frame)).replace('<darwin input socket>',guest(self.input))
            environment=[k+'='+rebase(v) for k,v in spec['environment'].items()]
            args=[rebase(v) for v in spec['arguments']]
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
                owner.record('receiver-'+name,['docker','exec','--user','root','--env','PYTHONPATH='+str(owner.SOURCE_ROOT),'xsim-display','python3','-B','-c','import json;from tools.run_display_host_services import receiver_inventory;print(json.dumps(receiver_inventory(),indent=2))'])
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
