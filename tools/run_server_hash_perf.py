"""Run one isolated server performance lifetime with the qualified CPU sampler."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from tools import run_image_cache_lifetime as common
from tools.qualify_container_perf import helper, group
from tools.build_server_hash_perf import ROOT, EVIDENCE


def pressure_ready():
    def value():
        return float(dict(v.split('=') for v in Path('/proc/pressure/io').read_text().splitlines()[1].split()[1:])['avg60'])
    if value()>60:
        while value()>=40:
            common.note('Waiting for full IO avg60 below 40; '+Path('/proc/pressure/io').read_text().splitlines()[1]);time.sleep(30)


def controller_starts():
    return sum(json.loads(p.read_text()).get("command", []) == ["python3", "-B", "-m", "tools.run_display_fixedroot", "detach"]
               for p in EVIDENCE.glob("*-launch.json"))


def run(name,variant,profile=False):
    common.EVIDENCE=EVIDENCE
    root=ROOT/name
    if profile and not (EVIDENCE/'synthetic-qualified.json').exists():
        raise ValueError('profile qualification required')
    if root.exists():raise ValueError('fresh attempt tree required')
    if controller_starts()>=7:raise ValueError('seven controller starts exhausted')
    while True:
        state=subprocess.run(['docker','inspect','--format','{{.State.Running}}','xsim-clean-boot'],capture_output=True,text=True)
        if state.returncode or state.stdout.strip()!='true':break
        common.note('Waiting for owned cleanup; '+Path('/proc/pressure/io').read_text().splitlines()[1]);time.sleep(30)
    common.lane(name+' preparation');pressure_ready()
    bundle=ROOT/('bundle-'+variant)
    if not bundle.exists():
        bundle.mkdir()
        # Controller assets keep their known-good paths; prepare uses this bundle.
        for part in ('helpers','host-kit','display'):
            shutil.copytree(common.BUILD/part,bundle/part,symlinks=False)
        shutil.copytree(ROOT/('provider-'+variant),bundle/'provider',symlinks=False)
    if (bundle/'provider').is_symlink():
        (bundle/'provider').unlink()
        shutil.copytree(ROOT/('provider-'+variant),bundle/'provider',symlinks=False)
    if not (bundle/'controller').exists():
        (bundle/'controller').symlink_to(common.BUILD/'controller',target_is_directory=True)
    original=common.BUILD
    common.BUILD=bundle
    try:common.prepare(name,'patched',root)
    finally:common.BUILD=original
    env=common.environment(root)
    common.lane(name+' lifetime');pressure_ready()
    common.command(name+'-floor-launch',[sys.executable,'tools/disk_floor.py'])
    (EVIDENCE/(name+'-pressure-before.txt')).write_text(Path('/proc/pressure/io').read_text())
    scope=group('xsim-clean-boot');stop=EVIDENCE/(name+'-stop-observers')
    argv=helper('xsim-pf3-cpu')+['python3','-m','tools.observe_container_cpu',scope,str(EVIDENCE/(name+'-cpu.jsonl')),str(stop)]
    log=(EVIDENCE/(name+'-cpu.log')).open('w');child=subprocess.Popen(argv,stdout=log,stderr=log)
    common.note(f'{name} sampler command {argv}')
    perf_child = None
    if profile:
        perf_stop = EVIDENCE/(name+'-stop-perf')
        perf_path = '/tmp/xsim-'+name+'-perf.data'
        perf_argv = helper('xsim-pf3-perf')+['python3','-m','tools.observe_container_perf',scope,perf_path,str(perf_stop),'--perf',str(Path.cwd()/'tools/perf_host.sh')]
        perf_log = (EVIDENCE/(name+'-perf.log')).open('w')
        perf_child = subprocess.Popen(perf_argv,stdout=perf_log,stderr=perf_log)
        common.note(f'{name} profiler command {perf_argv}')
    try:
        time.sleep(3)
        if child.poll() is not None:raise RuntimeError('sampler failed')
        common.command(name+'-launch',['python3','-B','-m','tools.run_display_fixedroot','detach'],env=env,cwd=original/'controller')
        while not (root/'fixedroot-result.json').exists():
            time.sleep(20)
            common.note(name+' lifetime; '+Path('/proc/pressure/io').read_text().splitlines()[1])
            if child.poll() is not None:raise RuntimeError('sampler exited')
            if perf_child is not None:
                home = root/'home-recognition.jsonl'
                if home.exists() and home_recognized(home.read_text()):
                    perf_stop.touch(); perf_child.wait(timeout=40); perf_log.close()
                    common.note(f'{name} profiler stopped after home recognition; exit {perf_child.returncode}')
                    perf_child = None
    finally:
        if perf_child is not None:
            perf_stop.touch(); perf_child.wait(timeout=40); perf_log.close()
        stop.touch();child.wait(timeout=40);log.close()
        (EVIDENCE/(name+'-pressure-after.txt')).write_text(Path('/proc/pressure/io').read_text())
    common.command(name+'-final-top',['docker','top','xsim-clean-boot'])
    result=json.loads((root/'fixedroot-result.json').read_text())
    (EVIDENCE/(name+'-result.json')).write_text(json.dumps(result,indent=2))
    common.note(f'{name} controller result: {result}')
    if profile:
        initpid=json.loads(subprocess.check_output(['docker','inspect','xsim-clean-boot']))[0]['State']['Pid']
        script_path = '/tmp/xsim-'+name+'-perf.script'
        argv=helper('xsim-pf3-reduce')+[str(Path.cwd()/'tools/perf_host.sh'),'script','--no-inline','-i',perf_path,'--ns','--symfs',f'/proc/{initpid}/root','-F','comm,pid,tid,time,event,ip,sym,dso']
        started=time.time()
        with open(script_path,'w') as out:
            reduced=subprocess.run(argv,stdout=out,stderr=subprocess.PIPE,text=True)
        (EVIDENCE/(name+'-perf-script.json')).write_text(json.dumps(dict(command=argv,exit_code=reduced.returncode,stdout_file=script_path,stderr=reduced.stderr,elapsed=time.time()-started),indent=2))
        common.note(f'{name} perf script exit {reduced.returncode}, output {script_path}')
    common.command(name+'-stop',['docker','stop','-t','30','xsim-clean-boot'])

def home_recognized(text):
    for line in text.splitlines():
        try: row=json.loads(line)
        except json.JSONDecodeError: continue
        if {'settings','calendar','photos'} <= set(row.get('stdout','').lower().split()): return True
    return False


if __name__=='__main__':run(sys.argv[1],sys.argv[2],profile='--profile' in sys.argv[3:])
