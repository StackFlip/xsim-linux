"""Reproduce a frozen patched lifetime with external cgroup observers."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from tools import run_image_cache_lifetime as common
from tools.qualify_container_perf import helper, group, EVIDENCE, REPO


def run(name, profile=False):
    common.EVIDENCE=EVIDENCE
    root=common.BASE/'pf2'/name
    if root.exists():raise ValueError('fresh attempt tree required')
    if profile and not (EVIDENCE/'synthetic-qualified.json').exists():raise ValueError('qualification required')
    # A failed previous lifetime may still be in uninterruptible filesystem
    # cleanup. Never race Docker removal/recreation against it.
    while True:
        state=subprocess.run(['docker','inspect','--format','{{.State.Running}}','xsim-clean-boot'],capture_output=True,text=True)
        if state.returncode or state.stdout.strip() != 'true':break
        common.note(name+' waiting for owned container cleanup; '+Path('/proc/pressure/io').read_text().splitlines()[1])
        time.sleep(40)
    root.parent.mkdir(parents=True,exist_ok=True)
    common.prepare(name,'patched',root)
    env=common.environment(root)
    common.lane(name+' lifetime')
    common.command(name+'-floor-launch',[sys.executable,'tools/disk_floor.py'])
    scope=group('xsim-clean-boot')
    initpid=json.loads(subprocess.check_output(['docker','inspect','xsim-clean-boot']))[0]['State']['Pid']
    stop=EVIDENCE/(name+'-stop-observers')
    children=[]
    for kind,module,out in [('cpu','tools.observe_container_cpu',str(EVIDENCE/(name+'-cpu.jsonl')))]+([('perf','tools.observe_container_perf','/tmp/xsim-'+name+'-perf.data')] if profile else []):
        argv=helper('xsim-pf2-'+kind)+['python3','-m',module,scope,out,str(stop)]
        if kind=='perf':argv+=['--perf',str(REPO/'tools/perf_host.sh')]
        log=(EVIDENCE/(name+'-'+kind+'.log')).open('w')
        children.append((subprocess.Popen(argv,stdout=log,stderr=log),log))
        common.note(f'{name} {kind} observer command: {argv}')
    try:
        time.sleep(3)
        if any(p.poll() is not None for p,_ in children):raise RuntimeError('observer startup failed')
        if not (EVIDENCE/(name+'-cpu.jsonl')).exists():raise RuntimeError('sampler not ready')
        common.command(name+'-launch',['python3','-B','-m','tools.run_display_fixedroot','detach'],env=env,cwd=common.BUILD/'controller')
        while not (root/'fixedroot-result.json').exists():
            time.sleep(20)
            common.note(name+' lifetime running; '+Path('/proc/pressure/io').read_text().splitlines()[1])
            if any(p.poll() is not None for p,_ in children):raise RuntimeError('observer exited during lifetime')
            if (root/'controller.stderr').exists() and 'Traceback' in (root/'controller.stderr').read_text():raise RuntimeError('controller traceback')
    finally:
        stop.touch()
        for p,log in children:
            p.wait(timeout=40);log.close()
            common.note(f'{name} observer exited {p.returncode}')
    common.command(name+'-final-top',['docker','top','xsim-clean-boot'])
    # Reduce while target filesystem is still accessible for ELF symbols.
    if profile:
        common.command(name+'-perf-script',helper('xsim-pf2-reduce')+[str(REPO/'tools/perf_host.sh'),'script','--no-inline','-i','/tmp/xsim-'+name+'-perf.data','--ns','--symfs',f'/proc/{initpid}/root','-F','comm,pid,tid,time,event,ip,sym,dso'])
    common.command(name+'-stop',['docker','stop','-t','30','xsim-clean-boot'])
    result=json.loads((root/'fixedroot-result.json').read_text())
    (EVIDENCE/(name+'-result.json')).write_text(json.dumps(result,indent=2))
    common.note(f'{name} completed: {result}')

if __name__=='__main__':run(sys.argv[1],profile='--profile' in sys.argv[2:])
