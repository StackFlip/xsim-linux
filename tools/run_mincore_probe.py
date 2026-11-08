"""Detached kernel-only mincore comparison; bounded load gate and restoration."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from tools.run_app_watch import DOCKER, gate, verify_restored, record
from tools.build_filesystem_identity import sha, verify_snapshot
from tools.build_mincore_provider import BASE
ROOT=Path(__file__).resolve().parents[1]
WORK=Path('/mnt/DATA/xsim-linux-cache/kernel-mincore-sqlite-20261108-r1')
EVIDENCE=ROOT/'.cache/evidence/kernel-mincore-sqlite-20261108-r1'

def wait_gate(evidence, seconds=7200):
    deadline=time.monotonic()+seconds
    while True:
        ps=subprocess.check_output(['ps','-eo','pid,stat,args'],text=True)
        load=os.getloadavg()[0]
        try: gate(load,ps); ok=True
        except RuntimeError: ok=False
        with (evidence/'load-gates.jsonl').open('a') as f:
            f.write(json.dumps(dict(time=time.time(),load=load,passed=ok,processes=ps))+'\n')
        if ok:
            record(evidence,'disk-floor',['python3',str(ROOT/'tools/disk_floor.py')]).check_returncode()
            return
        if time.monotonic()>=deadline: raise RuntimeError('load gate timed out after two hours')
        time.sleep(30)

def main():
    import argparse
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['before','after']);args=p.parse_args()
    evidence=EVIDENCE/args.mode;evidence.mkdir(exist_ok=False)
    provider=BASE if args.mode=='before' else WORK/'provider-final'
    prefix=BASE.parent/'prefix' if args.mode=='before' else WORK/'prefix'
    verify_snapshot(provider)
    wait_gate(evidence)
    def run(n,c,t=120): return record(evidence,n,c,t)
    census=run('census-before',DOCKER+['ps','-eo','pid,stat,comm'])
    if any('darlingserver' in s and not s.split()[1].startswith('Z') for s in census.stdout.decode().splitlines()[1:]): raise RuntimeError('owner server live')
    mapping=json.loads((provider/'handoff.json').read_text())['host_install_mapping']
    backup=Path(tempfile.mkdtemp(prefix='backup-',dir=WORK));installed=[]
    marker=prefix/'.init.pid'
    if marker.exists(): run('stale-marker',DOCKER+['rm',str(marker)]).check_returncode()
    try:
        for name,target in mapping.items():
            run('backup-'+name,['docker','cp','xsim-native:'+target,str(backup/name)]).check_returncode()
            installed.append((name,target))
            run('install-'+name,['docker','cp',str(provider/name),'xsim-native:'+target]).check_returncode()
            run('mode-'+name,DOCKER+['chmod','755',target]).check_returncode()
        (evidence/'pins.json').write_text(json.dumps(dict(provider_snapshot_sha256=sha(provider/'snapshot.json'),client_sha256=sha(provider/'libsystem_kernel.dylib'),probe_sha256=sha(WORK/'probe/mincore'),scope='Authored Darwin host probe only; no original Apple process launched'),indent=2))
        wait_gate(evidence)
        run('probe',DOCKER+['env','DPREFIX='+str(prefix),'timeout','--kill-after=5','90','darling','shell','/Volumes/SystemRoot'+str(WORK/'probe/mincore')],110).check_returncode()
    finally:
        run('shutdown',DOCKER+['env','DPREFIX='+str(prefix),'timeout','--kill-after=5','40','darling','shutdown'],50)
        for attempt in range(25):
            census=run('census-shutdown-'+str(attempt),DOCKER+['ps','-eo','pid,stat,comm'])
            if not any('darlingserver' in s and not s.split()[1].startswith('Z') for s in census.stdout.decode().splitlines()[1:]): break
            time.sleep(.2)
        else: raise RuntimeError('server remains live; do not restore')
        for name,target in installed: run('restore-'+name,['docker','cp',str(backup/name),'xsim-native:'+target]).check_returncode()
        r=run('restored-hashes',DOCKER+['sha256sum',*mapping.values()]);r.check_returncode();verify_restored(r.stdout,mapping,backup)
        run('census-final',DOCKER+['ps','-eo','pid,stat,comm'])
if __name__=='__main__':main()
