"""Qualify cgroup isolation with busy functions inside and outside the target."""
import json
from pathlib import Path
import subprocess
import time
from tools import run_image_cache_lifetime as common

REPO=Path(__file__).resolve().parents[1]
EVIDENCE=REPO/'.cache/evidence/performance/20261117-cpu-profile-r2'
common.EVIDENCE=EVIDENCE


def helper(name):
    return ['docker','run','--rm','--name',name,'--pid=host','--cgroupns=host',
            '--cap-add','PERFMON','--cap-add','SYS_PTRACE','--cap-add','SYS_ADMIN',
            '--security-opt','seccomp=unconfined','--security-opt','apparmor=unconfined',
            '-v',f'{REPO}:{REPO}','-v','/tmp:/tmp','-v','/sys/fs/cgroup:/sys/fs/cgroup:ro',
            '-v','/usr/bin/perf:/host-perf:ro','-v','/lib/x86_64-linux-gnu:/perf-libs:ro',
            '-w',str(REPO),'xsim-pf1:patched']


def group(name):
    pid=json.loads(subprocess.check_output(['docker','inspect',name]))[0]['State']['Pid']
    return Path(f'/proc/{pid}/cgroup').read_text().strip().split(':',2)[2]


def qualify():
    common.lane('synthetic profiler preparation')
    source=REPO/'tests/fixtures/container_perf_busy.c'
    common.command('synthetic-compile',['cc','-g','-O0','-fno-omit-frame-pointer','-pthread',str(source),'-o','/tmp/xsim-perf-busy'])
    running=[]
    try:
        for name in ('xsim-perf-target','xsim-perf-outside'):
            common.command(name,['docker','run','-d','--rm','--name',name,'-v','/tmp/xsim-perf-busy:/busy:ro','xsim-pf1:patched','/busy'])
            running.append(name)
        target=group(running[0]); outside=group(running[1])
        stop=EVIDENCE/'synthetic-stop'
        log=(EVIDENCE/'synthetic-perf.log').open('w')
        cmd=helper('xsim-perf-qualifier')+['python3','-m','tools.observe_container_perf',target,'/tmp/xsim-synthetic-perf.data',str(stop),'--perf',str(REPO/'tools/perf_host.sh')]
        child=subprocess.Popen(cmd,stdout=log,stderr=log)
        time.sleep(8);stop.touch();code=child.wait(timeout=40);log.close()
        common.note(f'Synthetic perf exit {code}; command {cmd}')
        if code:raise RuntimeError('synthetic perf failed')
        script=common.command('synthetic-script',helper('xsim-perf-report')+[str(REPO/'tools/perf_host.sh'),'script','-i','/tmp/xsim-synthetic-perf.data','-F','pid,tid,comm,sym,dso']).stdout
        targetpid=json.loads(subprocess.check_output(['docker','inspect',running[0]]))[0]['State']['Pid']
        outsidepid=json.loads(subprocess.check_output(['docker','inspect',running[1]]))[0]['State']['Pid']
        # Sample headers have two decimal IDs; callchain continuation lines do not.
        ids={int(line.split()[1]) for line in script.splitlines() if len(line.split())>2 and line.split()[1].isdigit()}
        if 'measured_busy' not in script or str(outsidepid) in script or ids != {targetpid}:
            raise RuntimeError(f'isolation/symbol check failed: ids={ids}, target={targetpid}, outside={outsidepid}')
        (EVIDENCE/'synthetic-qualified.json').write_text(json.dumps(dict(command=cmd,target=target,outside=outside,target_pid=targetpid,outside_pid=outsidepid,sample_pids=sorted(ids),named_function=True,exit_code=code),indent=2))
        common.note('Synthetic cgroup sampling qualification passed; busy function present, outside process excluded.')
    finally:
        for name in running:common.command(name+'-stop',['docker','stop',name],check=False)

if __name__=='__main__':qualify()
