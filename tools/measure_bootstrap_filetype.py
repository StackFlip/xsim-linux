"""Short synthetic file-type run using the established bootstrap restore lifecycle."""
import json
import shutil
import os
import signal
import time
from pathlib import Path
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.observe_native_getcwd import record
from tools.memory_entry_store_reply import build

ROOT=Path(__file__).resolve().parents[1]
CACHE=Path('/mnt/DATA/xsim-linux-cache')
PRIOR_WORK=CACHE/'bootstrap-lsd-store-filetype-20261106-r1'
FILETYPE_WORK=CACHE/'bootstrap-lsd-store-filetype-20261106-r2'
WORK=FILETYPE_WORK
EVIDENCE=ROOT/'.cache/evidence/bootstrap-lsd-store-filetype-20261106-r2'
COPY=CACHE/'bootstrap-lsd-store-ownership-20261106-r1-copy2'

def decode_type(hexdata):
    b=bytes.fromhex(hexdata)
    if len(b)<28 or struct.unpack_from('<I',b)[0]!=len(b):raise ValueError('invalid record')
    common=struct.unpack_from('<I',b,4)[0]
    if not common&8:raise ValueError('no type')
    offset=24+(8 if common&1 else 0)+(4 if common&2 else 0)+(8 if common&4 else 0)
    return struct.unpack_from('<I',b,offset)[0]

def validate_server(saved, raw_stat, argv):
    if saved['argv'] != ['darlingserver',str(CACHE/'bgs5p'),'0','0','4','0']:
        raise ValueError('not the bootstrap candidate')
    if int(raw_stat[raw_stat.rindex(')')+2:].split()[19]) != int(saved['start']) or argv != saved['argv']:
        raise ValueError('server lifetime changed')


def require_unused_attempts(evidence):
    if (evidence/'live3.json').exists():
        raise RuntimeError('Three synthetic attempts are retained; do not overwrite or replay this round')

def command(program):
    guest='/Volumes/SystemRoot'
    overlay=guest+str(COPY/'prepared/overlay')
    scratch=guest+str(WORK/'scratch/var/db/lsd')
    return ['docker','exec','--user','root','xsim-bootstrap','env','DPREFIX='+str(CACHE/'bgs5p'),
        'timeout','--kill-after=3','90','darling','shell','/usr/bin/env',
        *[k+'='+overlay for k in ('DYLD_ROOT_PATH','IPHONE_SIMULATOR_ROOT','SIMULATOR_ROOT')],
        guest+str(program),scratch+'/com.apple.LaunchServices-20971544-v2.csstore',scratch+'/(12345678~).csstore',scratch]

def main():
    global WORK, EVIDENCE
    xattr = '--xattr' in sys.argv
    if xattr:
        WORK=CACHE/'bootstrap-lsd-xattr-transfer-20261106-r1'
        EVIDENCE=ROOT/'.cache/evidence/bootstrap-lsd-xattr-transfer-20261106-r1'
    from tools import measure_containermanager_fate as fate
    fate.SELF='/workspace/tools/measure_bootstrap_filetype.py'
    fate.group.CANDIDATE_MARKER_RECEIPTS += ((CACHE/'bootstrap-lsd-store-enoent-20261106-r2/run2/candidate-owner.stdout', 'a1e75730eb8b706b06ffc1e4bfe251ae1666c03d9ca124385a32e6b3738812cd'), (PRIOR_WORK/'run6/candidate-owner.stdout', '30ce7275be9f8dd02dd7f348590b82d434a7a95e337f93ef7e4b47d00cbcb3a8'), (PRIOR_WORK/'run5/candidate-owner.stdout', '4c75868fc40a3f9bfd680f7d89b07ad17330441a72801098b303fa0224793a79'))
    fate.group.CANDIDATE_MARKER_RECEIPTS += ((FILETYPE_WORK/'run2/candidate-owner.stdout', '68339fee97d5a10abcf4e98a7c00ab3d4da3ee4c825b5b6ffb31e1634c6aa092'),)
    fate.group.CANDIDATE_MARKER_RECEIPTS += ((FILETYPE_WORK/'run3/candidate-owner.stdout', '9639f170201351278cf10655d347ed51957f5b6fbdefbbc5b7d3a4a67921f11f'),)
    fate.group.CANDIDATE_MARKER_RECEIPTS += ((CACHE/'bootstrap-lsd-store-calltrace-20261106-r1/run2/candidate-owner.stdout', '4593f2e8e5b037775e2cdc34f36217730e807dc9f534b24e52a188fc00a24ac0'),)
    if '--container-action' in sys.argv or '--verify-restored' in sys.argv:
        return fate.main()
    if '--archive-user-marker' in sys.argv:
        proof=json.loads((WORK/'run4/candidate-marker-preflight.json').read_text())
        marker=CACHE/'bgs5p/.init.pid'
        raw=marker.read_bytes()
        assert raw.hex()==proof['marker']['raw_hex']
        pid=int(raw);saved=next(r for r in proof['census'] if r['pid']==pid)
        current=Path('/proc')/str(pid)
        fields=(current/'stat').read_text().split(') ',1)[1].split()
        assert fields[0]=='Z' and fields[19]==saved['start']
        assert (current/'status').read_text().split('Uid:',1)[1].split()[0]=='1000'
        assert (marker.stat().st_ino,marker.stat().st_dev)==(proof['marker']['identity']['ino'],proof['marker']['identity']['dev'])
        marker.rename(WORK/'orphan-user-init.pid')
        return 0
    if '--stop-server' in sys.argv:
        saved=json.loads((FILETYPE_WORK/'run3/candidate-owner.stdout').read_text())['server'][0]
        proc=Path('/proc')/str(saved['pid'])
        validate_server(saved,(proc/'stat').read_text(),(proc/'cmdline').read_bytes().rstrip(b'\0').decode().split('\0'))
        os.kill(saved['pid'],signal.SIGTERM)
        return 0
    if '--recover' in sys.argv:
        fate.OUT=WORK/sys.argv[sys.argv.index('--recover')+1]
        fate.GROUP_MODE=True;fate.OWNERSHIP_ROOT=fate.GROUP_ROOT=COPY;fate.select_groups()
        c=fate.c
        with fate.binding():
            token='recovery-'+str(time.time_ns())
            c.run(token+'-stop-candidate',c.DOCKER+['env','DPREFIX='+str(CACHE/'bgs5p'),'timeout','--kill-after=3','40','darling','shutdown'],55,False)
            c.run(token+'-restore-files',c.inner('install'))
            c.run(token+'-archive-accepted',c.inner('archive-accepted-stopped'))
            c.start('accepted',token)
            c.verify_settled(token+'-final')
        return 0
    require_unused_attempts(EVIDENCE)
    attempt=next(n for n in range(1,4) if not (EVIDENCE/f'live{n}.json').exists())
    WORK.mkdir(exist_ok=True)
    scratch=WORK/'scratch/var/db/lsd';scratch.mkdir(parents=True,exist_ok=True)
    (scratch/'directory-control').mkdir(exist_ok=True)
    for name in ('com.apple.LaunchServices-20971544-v2.csstore','(12345678~).csstore'):
        if xattr and name.startswith('com.apple.'):
            shutil.copyfile(COPY/'prepared/device/data/var/db/lsd'/name,scratch/name)
        else:
            (scratch/name).write_bytes(b'synthetic type fixture\n')
        (scratch/name).chmod(0o660)
    build_dir=WORK/f'build{attempt}'
    program=build_dir/'memory_entry_store_reply_probe_sim'
    if not program.exists():program=build(build_dir,ROOT/'tools/bootstrap_filetype_probe.c')
    fate.OUT=WORK/('run'+str(len(list(WORK.glob('run*')))+1));fate.OUT.mkdir()
    fate.GROUP_MODE=True;fate.OWNERSHIP_ROOT=fate.GROUP_ROOT=COPY;fate.select_groups()
    c=fate.c
    with fate.binding():
        prior=c.run
        def run(label,args,*pos,**kw):
            if label=='original-run':
                record(EVIDENCE,'disk-floor-live',['python3','tools/disk_floor.py']).check_returncode()
                result=record(EVIDENCE,f'live{attempt}',command(program)+(['--xattr'] if xattr else []),110)
                # Defer a failed probe until the lifecycle has restored the accepted owner.
                return dict(exit_code=result.returncode)
            return prior(label,args,*pos,**kw)
        c.run=run
        staged=False
        try:
            c.verify_settled('entry-owner-settled')
            c.run('stage-runtime',c.inner('stage-runtime','candidate'));staged=True
            c.measure()
        finally:
            if staged:c.run('reverse-runtime',c.inner('reverse-runtime','candidate'))
            c.verify_settled('final-settled')
    return json.loads((EVIDENCE/f'live{attempt}.json').read_text())['exit_code']
if __name__=='__main__':raise SystemExit(main())
