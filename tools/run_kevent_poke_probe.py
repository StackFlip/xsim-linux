"""Kernel-owned bounded raw poke reproduction with provider restoration."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
from tools.run_app_watch import DOCKER, gate, verify_restored, record
from tools.build_filesystem_identity import sha, verify_snapshot

DATA=Path('/mnt/DATA/xsim-linux-cache')
WORK=DATA/'kernel-dispatch-kevent-enomem-20261108-r1'
PROVIDER=DATA/'kernel-display-role2-provider-20261108-r1/provider'
PREFIX=PROVIDER.parent/'prefix'
EVIDENCE=Path(__file__).resolve().parents[1]/'.cache/evidence/kernel-dispatch-kevent-enomem-20261108-r1'

def main():
    global WORK, PROVIDER, PREFIX, EVIDENCE
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--registry', action='store_true')
    parser.add_argument('--thread-info', action='store_true')
    args=parser.parse_args()
    expected='d6144f0a40f402c7478e299e758290110501ec943487d4a67a1d336a9c755177'
    if args.registry:
        WORK=DATA/'kernel-workloop-registry-20261108-r1'
        PROVIDER=WORK/'provider'
        PREFIX=WORK/'prefix'
        EVIDENCE=Path(__file__).resolve().parents[1]/'.cache/evidence/kernel-workloop-registry-20261108-r1'
        expected=json.loads((WORK/'qualified-build.json').read_text())['sha256']
    if args.thread_info:
        WORK=DATA/'kernel-thread-info-flavor-20261108-r1'
        PROVIDER=WORK/'provider'
        PREFIX=WORK/'prefix'
        EVIDENCE=Path(__file__).resolve().parents[1]/'.cache/evidence/kernel-thread-info-flavor-20261108-r1'
        expected='1f87be2eaecbadf58ca7d66718fd43327582026241502390398e1519d4f92d11'
    probe=WORK/('probe/thread_info' if args.thread_info else 'probe-v2/poke')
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
    gate(load,processes)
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
        gate(os.getloadavg()[0],subprocess.check_output(['ps','-eo','pid,stat,args'],text=True))
        duration=600 if args.registry else 90
        run('raw-poke',DOCKER+['env','DPREFIX='+str(PREFIX),'timeout','--kill-after=5',str(duration),'darling','shell','/Volumes/SystemRoot'+str(probe), *(['1000'] if args.registry else [])],duration+20).check_returncode()
    finally:
        run('shutdown',DOCKER+['env','DPREFIX='+str(PREFIX),'timeout','--kill-after=5','40','darling','shutdown'],50)
        for name,target in restored:
            run('restore-'+name,['docker','cp',str(backup/name),'xsim-native:'+target]).check_returncode()
        result=run('restored-hashes',DOCKER+['sha256sum',*mapping.values()]);result.check_returncode()
        verify_restored(result.stdout,mapping,backup)
        run('final-census',DOCKER+['ps','-eo','pid,stat,comm'])

if __name__=='__main__':main()
