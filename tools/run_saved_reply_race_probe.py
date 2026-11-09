"""Kernel-owned saved-reply collision race probe: build, launch, restore."""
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
EVIDENCE=Path(__file__).resolve().parents[1]/'.cache/evidence/kernel-saved-reply-repro-20261109-r3'
PROBE_SRC=Path(__file__).resolve().parents[1]/'tools/saved_reply_race_probe.c'
PROBE_DIR=WORK/'probe-r3'
PROBE=PROBE_DIR/'saved_reply_race'
TBD=PROBE_DIR/'lib.tbd'
SNAPSHOT='816d6820f0f1cdc76155d3c4575973dab0c9caf16595fc82918039660afb7638'
DURATION=420

TBD_TEXT='''--- !tapi-tbd
tbd-version: 4
targets: [ x86_64-macos ]
install-name: /usr/lib/libSystem.B.dylib
exports:
 - targets: [ x86_64-macos ]
   symbols: [ _atoi, _mach_port_deallocate, _mach_task_self_, _mach_thread_self,
     _malloc, _printf, _pthread_create, _pthread_join, _pthread_kill,
     _semaphore_create, _semaphore_destroy, _semaphore_signal, _semaphore_wait,
     _fflush, _signal, _usleep, dyld_stub_binder ]
...
'''

def build_probe(evidence):
    PROBE_DIR.mkdir(parents=True,exist_ok=True)
    TBD.write_text(TBD_TEXT)
    obj=PROBE_DIR/'p.o'
    r=record(evidence,'probe-compile',['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-Wall','-Wextra','-Werror','-c',str(PROBE_SRC),'-o',str(obj)])
    r.check_returncode()
    r=record(evidence,'probe-link',['/usr/bin/ld64.lld-19','-arch','x86_64','-platform_version','macos','11.0','11.0','-pie','-e','_main','-o',str(PROBE),str(obj),str(TBD)])
    r.check_returncode()
    (evidence/'probe-pins.json').write_text(json.dumps(dict(source=sha(PROBE_SRC),binary=sha(PROBE),tbd=sha(TBD)),indent=2))

def launch_detached(evidence,name,cmd,duration):
    """Launch detached (setsid-equivalent session) and poll for completion."""
    cmd=[str(x) for x in cmd]
    out,err=evidence/(name+'.stdout'),evidence/(name+'.stderr')
    started=time.monotonic()
    with out.open('wb') as so,err.open('wb') as se:
        proc=subprocess.Popen(cmd,stdout=so,stderr=se,start_new_session=True)
        deadline=time.monotonic()+duration+60
        while True:
            try:
                code=proc.wait(timeout=5)
                break
            except subprocess.TimeoutExpired:
                if time.monotonic()>=deadline:
                    try: os.killpg(proc.pid,9)
                    except ProcessLookupError: pass
                    code=proc.wait()
                    break
    receipt=dict(command=cmd,exit_code=code,elapsed_seconds=time.monotonic()-started,
                 stdout=str(out),stderr=str(err),stdout_sha256=sha(out),stderr_sha256=sha(err))
    (evidence/(name+'.json')).write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt

def wait_gate(evidence):
    deadline=time.monotonic()+4*3600
    while True:
        ps=subprocess.check_output(['ps','-eo','pid,stat,args'],text=True)
        load=os.getloadavg()[0]
        blocking=[l for l in ps.splitlines() if len(l.split(None,2))>=3 and not l.split(None,2)[1].startswith('Z')
                  and any(t in l for t in ('unittest','measure_','observe_'))]
        try: gate(load,ps); ok=True
        except RuntimeError: ok=False
        with (evidence/'load-gates.jsonl').open('a') as f:
            f.write(json.dumps(dict(time=time.time(),load=load,passed=ok,blocking=blocking[:6]))+'\n')
        if ok: return True
        if time.monotonic()>=deadline: return False
        time.sleep(300)

def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--saved-reply-race',action='store_true',required=True)
    parser.add_argument('--attempt',default='1')
    parser.add_argument('--iters',default='4000')
    parser.add_argument('--spinners',default='6')
    args=parser.parse_args()
    evidence=EVIDENCE/('attempt'+args.attempt)
    evidence.mkdir(parents=True,exist_ok=True)
    expected=json.loads((WORK/'qualified-build.json').read_text())['snapshot_sha256']
    verify_snapshot(PROVIDER)
    if sha(PROVIDER/'snapshot.json')!=expected: raise RuntimeError('provider pin differs')
    if sha(PROVIDER/'snapshot.json')!=SNAPSHOT: raise RuntimeError('snapshot is not 816d6820')
    census=subprocess.check_output(DOCKER+['ps','-eo','pid,stat,comm'],text=True)
    if any('darlingserver' in row and not row.split()[1].startswith('Z') for row in census.splitlines()[1:]):
        raise RuntimeError('owner live')
    build_probe(evidence)
    def run(name,cmd,timeout=120):return record(evidence,name,cmd,timeout)
    run('disk-floor',['python3','tools/disk_floor.py']).check_returncode()
    if not wait_gate(evidence):
        (evidence/'gate-refused.txt').write_text('live gate refused for 4 hours; no launch\n')
        return 3
    run('launch-disk-floor',['python3','tools/disk_floor.py']).check_returncode()
    mapping=json.loads((PROVIDER/'handoff.json').read_text())['host_install_mapping']
    backup=Path(tempfile.mkdtemp(prefix='r3-host-backup-',dir=WORK))
    marker=PREFIX/'.init.pid'
    if marker.exists():
        pid=int(marker.read_text())
        rows=[row.split() for row in census.splitlines()[1:]]
        if any(row[0]==str(pid) and not row[1].startswith('Z') for row in rows):
            raise RuntimeError('prefix marker points to a live process')
        (evidence/'stale-prefix-marker.txt').write_text(str(pid))
        run('clear-stale-marker',DOCKER+['rm','--',str(marker)]).check_returncode()
    restored=[]
    try:
        for name,target in mapping.items():
            run('backup-'+name,['docker','cp','xsim-native:'+target,str(backup/name)]).check_returncode()
            restored.append((name,target))
            run('install-'+name,['docker','cp',str(PROVIDER/name),'xsim-native:'+target]).check_returncode()
            run('mode-'+name,DOCKER+['chmod','755',target]).check_returncode()
        (evidence/'live-pins.json').write_text(json.dumps(dict(provider=sha(PROVIDER/'snapshot.json'),probe=sha(PROBE)),indent=2))
        if not wait_gate(evidence):
            (evidence/'gate-refused-prelaunch.txt').write_text('live gate refused for 4 hours before launch; no launch\n')
            return 3
        receipt=launch_detached(evidence,'raw-poke',
            DOCKER+['env','DPREFIX='+str(PREFIX),'DSERVER_LOG_LEVEL=debug','timeout','--kill-after=10',str(DURATION),
                    'darling','shell','/Volumes/SystemRoot'+str(PROBE),args.iters,args.spinners],DURATION)
    finally:
        run('shutdown',DOCKER+['env','DPREFIX='+str(PREFIX),'DSERVER_LOG_LEVEL=debug','timeout','--kill-after=5','60','darling','shutdown'],80)
        for attempt in range(120):
            census=run('shutdown-census-'+str(attempt),DOCKER+['ps','-eo','pid,stat,comm'])
            if not any('darlingserver' in row and not row.split()[1].startswith('Z') for row in census.stdout.decode().splitlines()[1:]): break
            time.sleep(.5)
        else: raise RuntimeError('server remains live; refusing restoration')
        run('server-log',DOCKER+['cat',str(PREFIX/'private/var/log/dserver.log')])
        # Receipt name differs from the analyzer's output file: record()
        # overwrites <name>.json, which clobbered the analysis in attempt 2.
        run('analyze-session',['python3','-m','tools.analyze_saved_reply_session',
            str(evidence/'server-log.stdout'),'--json',str(evidence/'session-analysis.json')]).check_returncode()
        for name,target in restored:
            run('restore-'+name,['docker','cp',str(backup/name),'xsim-native:'+target]).check_returncode()
        result=run('restored-hashes',DOCKER+['sha256sum',*mapping.values()]);result.check_returncode()
        verify_restored(result.stdout,mapping,backup)
        run('final-census',DOCKER+['ps','-eo','pid,stat,comm'])

if __name__=='__main__':main()
