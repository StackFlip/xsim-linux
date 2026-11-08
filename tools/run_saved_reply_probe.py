"""Kernel-owned bounded raw poke reproduction with provider restoration."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from tools.run_app_watch import DOCKER, gate, verify_restored, record
from tools.build_filesystem_identity import sha, verify_snapshot

DATA=Path('/mnt/DATA/xsim-linux-cache')
WORK=DATA/'kernel-saved-reply-capture-20261108-r2'
PROVIDER=WORK/'provider-final'
PREFIX=WORK/'prefix-final'
EVIDENCE=Path(__file__).resolve().parents[1]/'.cache/evidence/kernel-saved-reply-capture-20261108-r2'

def main():
    global EVIDENCE
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--saved-reply', action='store_true', required=True)
    parser.add_argument("--attempt", choices=("1", "2", "3"), default="1")
    args=parser.parse_args()
    EVIDENCE=EVIDENCE/("attempt"+args.attempt)
    EVIDENCE.mkdir(exist_ok=False)
    expected=json.loads((WORK/'qualified-build.json').read_text())['snapshot_sha256']
    probe=WORK/'probe/saved_reply'
    verify_snapshot(PROVIDER)
    if sha(PROVIDER/'snapshot.json')!=expected:
        raise RuntimeError('provider pin differs')
    census=subprocess.check_output(DOCKER+['ps','-eo','pid,stat,comm'],text=True)
    if any('darlingserver' in row and not row.split()[1].startswith('Z') for row in census.splitlines()[1:]):
        raise RuntimeError('owner live')
    def run(name,cmd,timeout=120):return record(EVIDENCE,name,cmd,timeout)
    run('disk-floor',['python3','tools/disk_floor.py']).check_returncode()
    processes=subprocess.check_output(['ps','-eo','pid,stat,args'],text=True)
    load=os.getloadavg()[0]
    (EVIDENCE/'live-preflight.json').write_text(json.dumps(dict(load=load,processes=processes,census=census)))
    wait_gate(EVIDENCE)
    mapping=json.loads((PROVIDER/'handoff.json').read_text())['host_install_mapping']
    backup=Path(tempfile.mkdtemp(prefix='host-backup-',dir=WORK))
    marker=PREFIX/'.init.pid'
    if marker.exists():
        pid=int(marker.read_text())
        rows=[row.split() for row in census.splitlines()[1:]]
        if any(row[0]==str(pid) and not row[1].startswith('Z') for row in rows):
            raise RuntimeError('prefix marker points to a live process')
        (EVIDENCE/'stale-prefix-marker.txt').write_text(str(pid))
        run('clear-stale-marker',DOCKER+['rm','--',str(marker)]).check_returncode()
    restored=[]
    try:
        for name,target in mapping.items():
            run('backup-'+name,['docker','cp','xsim-native:'+target,str(backup/name)]).check_returncode()
            restored.append((name,target))
            run('install-'+name,['docker','cp',str(PROVIDER/name),'xsim-native:'+target]).check_returncode()
            run('mode-'+name,DOCKER+['chmod','755',target]).check_returncode()
        (EVIDENCE/'live-pins.json').write_text(json.dumps(dict(provider=sha(PROVIDER/'snapshot.json'),probe=sha(probe)),indent=2))
        run('launch-disk-floor',['python3','tools/disk_floor.py']).check_returncode()
        wait_gate(EVIDENCE)
        duration=180
        run('raw-poke',DOCKER+['env','DPREFIX='+str(PREFIX),'DSERVER_LOG_LEVEL=debug','timeout','--kill-after=5',str(duration),'darling','shell','/Volumes/SystemRoot'+str(probe)],duration+20).check_returncode()
    finally:
        run('shutdown',DOCKER+['env','DPREFIX='+str(PREFIX),'DSERVER_LOG_LEVEL=debug','timeout','--kill-after=5','40','darling','shutdown'],50)
        for attempt in range(120):
            census=run('shutdown-census-'+str(attempt),DOCKER+['ps','-eo','pid,stat,comm'])
            if not any('darlingserver' in row and not row.split()[1].startswith('Z') for row in census.stdout.decode().splitlines()[1:]): break
            time.sleep(.5)
        else: raise RuntimeError('server remains live; refusing restoration')
        run('server-log',DOCKER+['cat',str(PREFIX/'private/var/log/dserver.log')])
        for name,target in restored:
            run('restore-'+name,['docker','cp',str(backup/name),'xsim-native:'+target]).check_returncode()
        result=run('restored-hashes',DOCKER+['sha256sum',*mapping.values()]);result.check_returncode()
        verify_restored(result.stdout,mapping,backup)
        run('final-census',DOCKER+['ps','-eo','pid,stat,comm'])

def wait_gate(evidence):
    deadline=time.monotonic()+7200
    while True:
        ps=subprocess.check_output(['ps','-eo','pid,stat,args'],text=True)
        load=os.getloadavg()[0]
        try: gate(load,ps); ok=True
        except RuntimeError: ok=False
        with (evidence/'load-gates.jsonl').open('a') as f:
            f.write(json.dumps(dict(time=time.time(),load=load,passed=ok,processes=ps))+'\n')
        if ok: return
        if time.monotonic()>=deadline: raise RuntimeError('load gate timeout')
        time.sleep(30)

if __name__=='__main__':main()
