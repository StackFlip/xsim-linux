"""Private, input-free second-boot performance capture on xsim-display."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import sample_process_stacks as sampler


def gate(root):
    p=subprocess.run(['pgrep','-af','[u]nittest|[m]easure_|[o]bserve_'],capture_output=True,text=True)
    f=subprocess.run(['python3','tools/disk_floor.py'],capture_output=True,text=True)
    row=dict(unix=time.time(),load=os.getloadavg(),command=p.args,exit_code=p.returncode,stdout=p.stdout,stderr=p.stderr,
             disk=dict(command=f.args,exit_code=f.returncode,stdout=f.stdout,stderr=f.stderr))
    (root/'perf-gate.json').write_text(json.dumps(row,indent=2))
    return p.returncode==1 and row['load'][0]<6 and f.returncode==0


def prepare(root,prefix,provider,reuse):
    from tools import prepare_display_secondboot as base
    from tools import prepare_display_named_queue as named
    from tools.build_filesystem_identity import verify_snapshot,sha
    verify_snapshot(provider)
    subprocess.run(['docker','exec','--user','root','xsim-display','python3','-c',
        'from tools.run_display_host_services import receiver_inventory; assert not receiver_inventory()'],check=True)
    base.ROOT=root;base.main()
    if not reuse:
        subprocess.run(['docker','exec','--user','root','xsim-display','cp','-a','--reflink=always',str(named.base.PREFIX),str(prefix)],check=True)
    code='''from pathlib import Path
from tools import prepare_display_named_queue as n
import sys
n.PROVIDER=Path(sys.argv[3]);n.PIN=sys.argv[4];n.finish(sys.argv[1],sys.argv[2])
'''
    subprocess.run(['docker','exec','--user','root','xsim-display','python3','-c',code,str(root),str(prefix),str(provider),sha(provider/'snapshot.json')],check=True)
    subprocess.run(['docker','exec','--user','root','xsim-display','python3','-c',
        'from pathlib import Path;import sys;p=Path(sys.argv[1]);[x.unlink() for x in p.iterdir() if x.name.startswith(".init.pid") or x.name==".darlingserver.sock"]',str(prefix)],check=True)


def launch(root,prefix):
    from tools.measure_display_clockstop import ClockStop
    from tools.run_display_savedreply import process_cpu
    if not gate(root):return 2
    env=dict(os.environ,XSIM_RENDER_OUTPUT=str(root),XSIM_RENDER_PREFIX=str(prefix),XSIM_DISPLAY_KEEP_SERVING='1',XSIM_DISPLAY_SYSTEMSTATUS='1',XSIM_DISPLAY_FRAME_CAPTURE='1',XSIM_DISPLAY_HOST_PROVIDER='/mnt/DATA/xsim-linux-cache/display-sfb-lookup-20261109-r2/provider')
    env.pop('XSIM_DISPLAY_DESKTOP',None);env.pop('XSIM_HOME_INPUT',None)
    cmd=['setsid','nohup',sys.executable,'tools/run_display_minutetimer.py','execute']
    start=time.time();child=subprocess.Popen(cmd,env=env,stdout=(root/'lifecycle.stdout').open('w'),stderr=(root/'lifecycle.stderr').open('w'))
    (root/'perf-launch.json').write_text(json.dumps(dict(command=cmd,environment={k:v for k,v in env.items() if k.startswith('XSIM_')},pid=child.pid,unix=start),indent=2))
    clock=ClockStop(root);home=None;sampled=False
    try:
        while child.poll() is None:
            clock.check(time.time())
            if clock.home and home is None:
                home=time.time();(root/'perf-home.json').write_text(json.dumps(dict(unix=home,seconds=home-start)))
            with (root/'perf-cpu.jsonl').open('a') as f:f.write(json.dumps(dict(unix=time.time(),load=os.getloadavg(),cpu=process_cpu()))+'\n')
            if home and time.time()-home>=300 and not sampled:
                for p in root.glob('original-*.json'):
                    row=json.loads(p.read_text())
                    if any(x.endswith('/SpringBoard.app/SpringBoard') for x in row['images']):
                        args=['docker','exec','--user','root','xsim-display','python3','/workspace/tools/sample_process_stacks.py',str(row['pid']),str(row['start_ticks']),str(root/'stacks')]
                        result=subprocess.run(args,capture_output=True,text=True,timeout=660)
                        (root/'sampler-result.json').write_text(json.dumps(dict(command=args,exit_code=result.returncode,stdout=result.stdout,stderr=result.stderr),indent=2))
                        sampled=True;break
                (root/'finish').touch()
            if time.time()-start>3600:(root/'finish').touch()
            time.sleep(10)
    finally:
        if child.poll() is None:(root/'finish').touch();child.wait(timeout=180)
    (root/'perf-result.json').write_text(json.dumps(dict(exit_code=child.returncode,elapsed=time.time()-start,home=home,sampled=sampled),indent=2))
    return child.returncode

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['prepare','launch']);p.add_argument('root',type=Path);p.add_argument('prefix',type=Path);p.add_argument('--provider',type=Path);p.add_argument('--reuse',action='store_true');a=p.parse_args()
    if a.mode=='prepare':prepare(a.root,a.prefix,a.provider,a.reuse)
    else:sys.exit(launch(a.root,a.prefix))
