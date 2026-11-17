"""Run one private real-partition lifetime with load receipts, no file observer."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from tools import lifetime_load


def environment(base, container, tree):
    base,tree=Path(base),Path(tree)
    return dict(os.environ, PYTHONPATH=str(base/'b1/controller'), PYTHONDONTWRITEBYTECODE='1',
        XSIM_FILESYSTEM_ROOT=str(base), XSIM_BUILD_OUTPUT=str(base/'b1'),
        XSIM_DISPLAY_CONTAINER=container, XSIM_RENDER_OUTPUT=str(tree),
        XSIM_RENDER_PREFIX=str(tree/'prefix'), XSIM_DISPLAY_HOST_PROVIDER=str(base/'b1/display'),
        XSIM_FRAME_INTERVAL='10', XSIM_PREFERENCES_WATCH='1', XSIM_PREFERENCES_FOLLOW_HANDSHAKE='1',
        XSIM_CLEAN_GATE='0',XSIM_SETTINGS_INTERACT='1',XSIM_SETTINGS_SECOND_BOOT='1',
        XSIM_REGISTRATION_ONLY='0',XSIM_DISPLAY_KEEP_SERVING='1',XSIM_DISPLAY_SYSTEMSTATUS='1',
        XSIM_DISPLAY_FRAME_CAPTURE='1',XSIM_DISPLAY_DATA_SNAPSHOTS='1')


def run(base, container, tree, evidence):
    base,tree,evidence=map(Path,(base,tree,evidence));evidence.mkdir(parents=True,exist_ok=False)
    env=environment(base,container,tree)
    names=subprocess.check_output(['docker','ps','--filter','name=xsim-rebase-','--format','{{.Names}}'],text=True).splitlines()
    census={n:subprocess.check_output(['docker','top',n,'-eo','pid,stat,comm,args'],text=True) for n in names}
    (evidence/'rebase-census.json').write_text(json.dumps(census,indent=2))
    from tools.run_filesystem_matrix import live_servers
    if any(live_servers(t) for t in census.values()):raise RuntimeError('another lifetime active; retry after it ends')
    for path,floor in (('/mnt/DATA',50), (str(base),60 if str(base).startswith('/home/') else 50)):
        p=subprocess.run([sys.executable,'-B','tools/disk_floor.py','--path',path,'--floor-gib',str(floor)],capture_output=True,text=True)
        (evidence/('floor-'+str(floor)+'-'+Path(path).name+'.json')).write_text(json.dumps(dict(command=p.args,exit=p.returncode,stdout=p.stdout,stderr=p.stderr)))
        p.check_returncode()
    stop=evidence/'load-stop';sampler=threading.Thread(target=lifetime_load.monitor,args=(evidence/'load.jsonl',stop));sampler.start()
    args=[sys.executable,'-B','-m','tools.run_display_fixedroot','launch'];start=time.time()
    (evidence/'command.json').write_text(json.dumps(dict(command=args,environment={k:v for k,v in env.items() if k.startswith('XSIM_')},started=start),indent=2))
    try:
        with (evidence/'stdout').open('w') as out,(evidence/'stderr').open('w') as err:
            p=subprocess.run(args,cwd=base/'b1/controller',env=env,stdout=out,stderr=err)
        (evidence/'result.json').write_text(json.dumps(dict(exit_code=p.returncode,elapsed=time.time()-start),indent=2))
    finally:
        stop.touch();sampler.join()
        top=subprocess.run(['docker','top',container,'-eo','pid,stat,comm,args'],capture_output=True,text=True)
        (evidence/'final-top.txt').write_text(top.stdout+top.stderr)

if __name__=='__main__':run(*sys.argv[1:])
