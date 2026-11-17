"""Run v1 lifetimes with a timing flush before the packaged shutdown."""
import json, os, struct, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import run_v1_base as base, run_image_cache_lifetime as common, cache_disk_gate
from tools.build_call_timing_server import BASE, EVIDENCE
REPO=Path('/home/sal/dev/xsim-linux')
CONTAINER='xsim-rebase-r7b'
BUNDLE=BASE/'bundle3'

def complete(path):
    if not path.exists() or path.stat().st_size<72:return False
    with path.open('rb') as f:h=struct.unpack('<9Q',f.read(72))
    return h[:3]==(0x31544d49534d4958,1,13) and path.stat().st_size==72+h[5]*104

def controller(root,enabled):
    # Import the unchanged frozen controller, then wrap only its finish notification.
    sys.path.insert(0,str(BUNDLE/'controller'))
    for name in list(sys.modules):
        if name=='tools' or name.startswith('tools.'):del sys.modules[name]
    from tools import run_display_fixedroot as ctl
    original=ctl.request_stop
    def stop(path):
        if Path(path)==root/'finish' and enabled:
            start=time.time()
            cmd=['docker','exec','--user','root',CONTAINER,'pkill','-USR2','-x','darlingserver']
            p=subprocess.run(cmd,capture_output=True,text=True)
            while p.returncode==0 and not complete(root/'call-timing.bin') and time.time()-start<60:time.sleep(.1)
            (root/'flush.json').write_text(json.dumps(dict(command=cmd,exit_code=p.returncode,stdout=p.stdout,stderr=p.stderr,complete=complete(root/'call-timing.bin'),elapsed=time.time()-start)))
        return original(path)
    ctl.request_stop=stop
    ctl.launch(root)

def controller_starts(evidence):
    return sum('controller' in json.loads(p.read_text()).get('command',[])
               for p in evidence.glob('*-launch.json'))

def run(name,enabled):
    common.EVIDENCE=EVIDENCE
    root=BASE/name
    assert not root.exists()
    assert controller_starts(EVIDENCE)<int(os.environ.get('XSIM_TIMING_START_LIMIT','5'))
    env=base.environment(root)
    env.update(XSIM_BUILD_OUTPUT=str(BUNDLE),XSIM_DISPLAY_CONTAINER=CONTAINER,XSIM_DISPLAY_HOST_PROVIDER=str(BUNDLE/'display'),PYTHONPATH=str(BUNDLE/'controller'))
    env.pop('XSIM_CALL_TIMING',None)
    def command(label,args,**kw):return common.command(name+'-'+label,args,**kw)
    cache_disk_gate.gate(EVIDENCE/'disk-gates.jsonl',name+'-prepare')
    command('floor',[sys.executable,'tools/disk_floor.py'])
    old=subprocess.run(['docker','inspect',CONTAINER],capture_output=True)
    if old.returncode==0:
        assert not json.loads(old.stdout)[0]['State']['Running']
        command('remove',['docker','rm',CONTAINER])
    spec=json.loads(subprocess.check_output(['docker','inspect','xsim-display']))[0]
    args=['docker','create','--name',CONTAINER,'--cap-add','SYS_ADMIN','--cap-add','SYS_PTRACE','--device','/dev/fuse','--security-opt','seccomp=unconfined','--security-opt','apparmor=unconfined']
    if enabled:args+=['-e','XSIM_CALL_TIMING='+str(root/'call-timing.bin')]
    for m in spec['Mounts']:args+=['--mount','type=bind,source='+m['Source']+',target='+m['Destination']+('' if m['RW'] else ',readonly')]
    command('create',args+['--workdir','/workspace','xsim-v1:base-r1'])
    command('start',['docker','start',CONTAINER])
    child=None
    try:
        command('mount',['docker','exec','--user','root',CONTAINER,'sh','-c','mkdir -p /ios-mount-root; /usr/local/bin/apfs-fuse -o ro,allow_other /runtime-image.dmg /ios-mount-root'])
        command('prepare',['docker','exec','--user','root','-e','XSIM_DISPLAY_CONTAINER='+CONTAINER,'--workdir',str(BUNDLE/'controller'),CONTAINER,'python3','-B','-m','tools.prepare_clean_boot',str(BUNDLE),str(root)])
        cache_disk_gate.gate(EVIDENCE/'disk-gates.jsonl',name+'-launch')
        command('floor-launch',[sys.executable,'tools/disk_floor.py'])
        argv=[sys.executable,os.environ.get('XSIM_TIMING_WRAPPER',str(Path(__file__).resolve())),'controller',str(root),str(int(enabled))]
        before=cache_disk_gate.reading()
        log=(root/'controller.log').open('w')
        child=subprocess.Popen(argv,env=env,cwd=BUNDLE/'controller',stdout=log,stderr=log)
        (EVIDENCE/(name+'-launch.json')).write_text(json.dumps(dict(command=argv,pid=child.pid,unix=time.time(),monotonic=time.monotonic(),environment={k:v for k,v in env.items() if k.startswith('XSIM_')}),indent=2))
        while child.poll() is None:
            time.sleep(20)
            common.note(name+' running; initializer counts '+str({k:len(v) for k,v in base.initializers(root).items()}))
            if time.time()-before['unix']>3400:raise RuntimeError('outer bound')
        log.close()
        cache_disk_gate.record(before,cache_disk_gate.reading(before['device']),EVIDENCE/'disk-gates.jsonl',name+'-lifetime')
        result=json.loads((root/'fixedroot-result.json').read_text())
        ready=base.initializers(root)
        record=dict(result=result,initializers=ready,controller_exit=child.returncode,record_complete=complete(root/'call-timing.bin') if enabled else None)
        (EVIDENCE/(name+'-result.json')).write_text(json.dumps(record,indent=2))
        common.note(name+' completed '+repr(record))
    finally:
        if child and child.poll() is None:
            (root/'finish').touch();child.wait(timeout=270)
        command('top',['docker','top',CONTAINER],check=False)
        command('stop',['docker','stop','-t','30',CONTAINER],check=False)
if __name__=='__main__':
    if sys.argv[1]=='controller':controller(Path(sys.argv[2]),bool(int(sys.argv[3])))
    else:run(sys.argv[1],bool(int(sys.argv[2])))
