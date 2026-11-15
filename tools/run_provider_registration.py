"""Passive registration boundary capture for the paired provider experiment."""
from tools.display_container import container_name
import hashlib
import json
import os
import signal
from pathlib import Path
import subprocess
import sys
import time

_hashes={}

def snapshot(proc=Path('/proc'), hash_files=True):
    rows=[]
    for p in proc.glob('[0-9]*'):
        try:
            argv=(p/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace')
            if not any(s in argv for s in ('launchd_sim','bootstrap-host-rendezvous')):continue
            if 'python' in argv or 'docker' in argv:continue
            fields=(p/'stat').read_text().rsplit(')',1)[1].split()
            maps=(p/'maps').read_text();images={}
            for line in maps.splitlines():
                parts=line.split(maxsplit=5)
                if len(parts)!=6 or not parts[5].startswith('/'):continue
                name=parts[5];f=p/'root'/name.lstrip('/')
                if not hash_files:
                    images[name]=None
                    continue
                try:
                    st=f.stat();key=(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns)
                    if key not in _hashes:
                        signal.alarm(2)
                        try:
                            with f.open('rb') as stream:_hashes[key]=hashlib.file_digest(stream,'sha256').hexdigest()
                        finally:signal.alarm(0)
                    images[name]=_hashes[key]
                except (OSError,TimeoutError):images[name]=None
            rows.append(dict(pid=int(p.name),argv=argv,state=fields[0],start=fields[19],raw_exit_code=fields[49],maps=maps,images=images))
        except (OSError,IndexError):continue
    return rows

def sample(root):
    root=Path(root)
    def expired(signum,frame):raise TimeoutError('mapped file read deadline')
    signal.signal(signal.SIGALRM,expired)
    captured=False
    with (root/'registration-processes.jsonl').open('w') as f:
        while not (root/'registration-sample-stop').exists():
            rows=snapshot(hash_files=os.environ.get('XSIM_REGISTRATION_STACK') != '1')
            f.write(json.dumps(dict(unix=time.time(),processes=rows))+'\n');f.flush()
            if os.environ.get('XSIM_REGISTRATION_STACK')=='1' and not captured:
                target=next((p for p in rows if p['argv'].startswith('launchd_sim ') and len(p['images'])>10),None)
                if target:
                    captured=True
                    cfg=dict(starttime=target['start'],output=str(root/'launchd-stack.json'),await_abort=True)
                    env=dict(os.environ,XSIM_STACK_CONFIG=json.dumps(cfg))
                    from tools.display_data_snapshots import command
                    command(root,'stack',['gdb','-q','-nx','-batch','-p',str(target['pid']),'-ex','source tools/live_stack_observer.py'],env=env,timeout=30)
            time.sleep(.1)

def execute():
    from tools import run_display_minutetimer as clock
    from tools.display_data_snapshots import command
    root=Path(os.environ['XSIM_RENDER_OUTPUT']);prefix=Path(os.environ['XSIM_RENDER_PREFIX'])
    original=clock.display.lifecycle.command
    def record(label,argv,timeout=120,check=True):
        if label!='register-host':return original(label,argv,timeout,check)
        sampler=subprocess.Popen(['docker','exec','--user','root','-e','XSIM_REGISTRATION_STACK='+os.environ.get('XSIM_REGISTRATION_STACK','0'),container_name(),'python3','-m','tools.run_provider_registration','sample',str(root)])
        try:return original(label,argv,timeout,check)
        finally:
            (root/'registration-sample-stop').touch();sampler.wait(timeout=30)
            command(root,'registration-audit',['docker','exec','--user','root',container_name(),'python3','tools/run_display_owned_server.py','audit',str(root/'installed-report.json')])
            for name,source in [('server',prefix/'private/var/log/dserver.log'),('launchd',prefix/'private/var/tmp/org.xsim.device.43b7326b-fa62-45de-8bdf-7836e1d245ca.launchd_sim/launchd.log')]:
                command(root,'registration-'+name,['docker','exec','--user','root',container_name(),'cat',str(source)])
    clock.display.lifecycle.command=record
    clock.execute()

def launch():
    from tools import run_display_fixedroot as controller
    original = subprocess.Popen
    def popen(args, *a, **kw):
        if args == [sys.executable,'-m','tools.run_display_fixedroot','execute']:
            args = [sys.executable,'-m','tools.run_provider_registration','execute']
        return original(args,*a,**kw)
    subprocess.Popen = popen
    try: controller.launch(os.environ['XSIM_RENDER_OUTPUT'])
    finally: subprocess.Popen = original

if __name__=='__main__':
    if sys.argv[1]=='sample':sample(sys.argv[2])
    elif sys.argv[1]=='launch':launch()
    else:execute()
