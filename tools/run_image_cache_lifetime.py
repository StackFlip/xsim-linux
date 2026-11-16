"""One paired APFS-cache measurement using the frozen known-good controller."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

BASE=Path('/mnt/DATA/xsim-linux-cache')
BUILD=BASE/'ip2/b3'
EVIDENCE=Path(__file__).resolve().parents[1]/'.cache/evidence/performance/20261117-image-mount-cache-r1'


def busy(top):
    return any(word in top for word in ('darlingserver','launchd','cmake','ninja','make ',
        'cc1','build_xsim','build_clean','prepare_clean_boot','chown -R'))


def environment(root):
    template=json.loads((EVIDENCE.parents[1]/'robustness/20261116-flags-settings-r1/d-command.json').read_text())['environment']
    return {**os.environ,**template,'XSIM_RENDER_OUTPUT':str(root),'XSIM_RENDER_PREFIX':str(root/'prefix')}


def note(text):
    with (EVIDENCE/'report.md').open('a') as stream:stream.write('\n'+time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())+': '+text+'\n')


def command(label,argv,env=None,cwd=None,check=True):
    start=time.time()
    result=subprocess.run(list(map(str,argv)),env=env,cwd=cwd,capture_output=True,text=True)
    row=dict(command=list(map(str,argv)),cwd=str(cwd) if cwd else None,exit_code=result.returncode,
        stdout=result.stdout,stderr=result.stderr,elapsed=time.time()-start)
    (EVIDENCE/(label+'.json')).write_text(json.dumps(row,indent=2))
    note(f'{label}: exit {result.returncode}, elapsed {row["elapsed"]:.3f}s; receipt {label}.json.')
    if check:result.check_returncode()
    return result


def lane(label):
    while True:
        names=subprocess.check_output(['docker','ps','--format','{{.Names}}'],text=True).splitlines()
        tops={n:subprocess.check_output(['docker','top',n],text=True) for n in names if n.startswith('xsim-rebase-')}
        row=dict(unix=time.time(),tops=tops,pressure=Path('/proc/pressure/io').read_text())
        row['busy']=any(busy(t) for t in tops.values())
        with (EVIDENCE/'lane-wait.jsonl').open('a') as f:f.write(json.dumps(row)+'\n')
        note(f'{label} disk lane busy={row["busy"]}; '+row['pressure'].splitlines()[1])
        if not row['busy']:return
        time.sleep(50)


def run(name,variant,resume=False):
    root=BASE/'pf1'/name
    if root.exists() and not resume:raise ValueError('fresh attempt tree required')
    if not resume:
        prepare(name,variant,root)
    launch(name,variant,root)


def prepare(name,variant,root):
    lane(name+' preparation')
    command(name+'-floor', [sys.executable,'tools/disk_floor.py'])
    command(name+'-remove',['docker','rm','xsim-clean-boot'],check=False)
    command(name+'-create',[sys.executable,'tools/create_clean_container.py','xsim-pf1:'+variant,EVIDENCE/(name+'-container')])
    command(name+'-start',['docker','start','xsim-clean-boot'])
    command(name+'-mount',['docker','exec','--user','root','xsim-clean-boot','sh','-c','mkdir -p /ios-mount-root; /usr/local/bin/apfs-fuse -o ro,allow_other /runtime-image.dmg /ios-mount-root'])
    command(name+'-prepare',['docker','exec','--user','root','--workdir',BUILD/'controller','xsim-clean-boot','python3','-B','-m','tools.prepare_clean_boot',BUILD,root])
    # Only these historical sockets belong to the clean controller; fresh trees
    # supply all other logs, markers, power sockets and server receipts.
    from tools import run_display_host_services as services
    env=environment(root)
    with_env=os.environ.copy()
    os.environ['XSIM_BUILD_OUTPUT']=str(BUILD)
    try:
        svc=services.Services(root)
        for socket in (svc.frame,svc.input):
            if socket.exists() or socket.is_symlink():socket.unlink()
    finally:
        os.environ.clear();os.environ.update(with_env)


def launch(name,variant,root):
    env=environment(root)
    lane(name+' lifetime')
    command(name+'-floor-launch',[sys.executable,'tools/disk_floor.py'])
    tops=command(name+'-top',['docker','top','xsim-clean-boot','-eo','pid,args']).stdout
    pid=int(next(l.split()[0] for l in tops.splitlines() if 'apfs-fuse -o' in l))
    digest=command(name+'-helper-binary',['docker','exec','--user','root','xsim-clean-boot','sha256sum','/usr/local/bin/apfs-fuse']).stdout.split()[0]
    (EVIDENCE/(name+'-pressure-before.txt')).write_text(Path('/proc/pressure/io').read_text())
    stop=EVIDENCE/(name+'-cpu-stop')
    observer=subprocess.Popen(['docker','run','--rm','--name','xsim-clean-helper-observer','--pid=host','--cap-add','SYS_PTRACE','--security-opt','apparmor=unconfined','--user','root','--mount','type=bind,source='+str(Path(__file__).resolve().parents[1])+',target='+str(Path(__file__).resolve().parents[1]),'--mount','type=bind,source='+str(BASE)+',target='+str(BASE),'--workdir',str(Path(__file__).resolve().parents[1]),'xsim-pf1:'+variant,'python3','-m','tools.observe_helper_cpu',str(pid),str(EVIDENCE/(name+'-cpu.jsonl')),str(stop),digest],stdout=(EVIDENCE/(name+'-cpu.stdout')).open('w'),stderr=(EVIDENCE/(name+'-cpu.stderr')).open('w'))
    deadline=time.monotonic()+10
    while not (EVIDENCE/(name+'-cpu.jsonl.identity.json')).exists():
        if observer.poll() is not None or time.monotonic()>deadline:raise RuntimeError('sampler failed readiness')
        time.sleep(.1)
    note(f'{name}: helper {variant} pid{pid} sha256 {digest}; sampler ready before controller launch.')
    command(name+'-launch',['python3','-B','-m','tools.run_display_fixedroot','detach'],env=env,cwd=BUILD/'controller')
    while not (root/'fixedroot-result.json').exists():
        time.sleep(20)
        note(f'{name} lifetime running; '+Path('/proc/pressure/io').read_text().splitlines()[1])
        if (root/'controller.stderr').exists() and 'Traceback' in (root/'controller.stderr').read_text():
            raise RuntimeError('controller traceback; inspect before cleanup')
    stop.touch();observer.wait(timeout=10)
    (EVIDENCE/(name+'-pressure-after.txt')).write_text(Path('/proc/pressure/io').read_text())
    command(name+'-final-top',['docker','top','xsim-clean-boot'])
    command(name+'-stop',['docker','stop','-t','30','xsim-clean-boot'])
    result=json.loads((root/'fixedroot-result.json').read_text())
    (EVIDENCE/(name+'-result.json')).write_text(json.dumps(result,indent=2))
    note(f'{name} completed: {result}; CPU sampler exit{observer.returncode}.')


if __name__=='__main__':run(sys.argv[1],sys.argv[2],resume='--resume-prepared' in sys.argv[3:])
