"""Receive the immutable v84 server delta and measure original bootstrap lsd."""
import json
import os
from pathlib import Path
import plistlib
import shutil
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import measure_bootstrap_registration_stage as stage
from tools import receive_bootstrap_stat_family as receiving
from tools import measure_bootstrap_mapdb as mapdb
from tools.observe_native_getcwd import record

prior = stage.prior
r = prior.r
c = prior.c
ROOT = c.LARGE / 'bootstrap-sandbox-v84-receiving-20261102-r5'
PREPARED = ROOT / 'prepared'
PREFIX = c.LARGE / 'bsv84p'
SENDER = c.LARGE / 'native-sandbox-file-read-v84/snapshot-r2'
PIN = '1c4859bba3ae1e97c1cc732b5d490380258a6f2d8ae006a6745cc7e06b20e734'
OLD = c.LARGE / 'bootstrap-stat-family-receiving-20261102-r2/prepared'
SELF = '/workspace/tools/receive_bootstrap_sandbox_v84.py'


def prepare():
    manifest = receiving.verify(SENDER, PIN)
    baseline = json.loads((OLD / 'candidate-state.json').read_text())
    r.base.complete(Path(baseline['source_snapshot']), baseline['source_snapshot_sha256'])
    assert baseline['source_snapshot_sha256'] == '3189a8ddef1ee4db429cafcd5ad0420c1ae303f93bf161f7345973b104756911'
    assert not PREPARED.exists() and not PREFIX.exists()
    ROOT.mkdir(exist_ok=True); PREPARED.mkdir(); c.OUT = ROOT
    # The source prefix must be cold, including any live process using it.
    assert not any(p['state'] != 'Z' and str(c.LARGE/'bsfr2p') in p['argv'] for p in c.census())
    for src, dst in [(c.LARGE/'bsfr2p', PREFIX), (c.LARGE/'bsfr2p-bridge', Path(str(PREFIX)+'-bridge'))]:
        c.run('clone-'+dst.name, r.cold_prefix_clone_command(src, dst))
    marker = PREFIX/'.init.pid'
    if marker.exists(): marker.rename(ROOT/'source-init.pid')
    for name in ('overlay','configuration','device','dependencies','provider'):
        c.run('clone-'+name, c.DOCKER+['cp','-a','--reflink=always',str(OLD/name),str(PREPARED/name)])
    for original in (OLD/'overlay').rglob('*'):
        if original.is_symlink():
            target = Path(os.path.normpath(str(original.parent/os.readlink(original))))
            link = PREPARED/'overlay'/original.relative_to(OLD/'overlay')
            link.unlink(); link.symlink_to(os.path.relpath(target,link.parent))
    provider = PREPARED/'provider'
    provider.chmod(0o755)
    (provider/'snapshot.json').unlink()
    target = provider/'darlingserver'; target.unlink()
    shutil.copy2(SENDER/'production/darlingserver',target)
    assert c.sha(target) == manifest['files']['production/darlingserver']
    c.save(provider/'sandbox-v84-provenance.json',dict(sender=str(SENDER),sender_sha256=PIN,base=baseline['source_snapshot_sha256']))
    r.base.freeze(provider,dict(kind='Bootstrap v84 server delta',sender_sha256=PIN))
    for directory in [provider, *(p for p in provider.rglob('*') if p.is_dir())]:directory.chmod(0o555)
    def relocate(v):
        if isinstance(v,str):return v.replace(str(OLD),str(PREPARED)).replace(str(c.LARGE/'bsfr2p'),str(PREFIX))
        if isinstance(v,list):return [relocate(x) for x in v]
        if isinstance(v,dict):return {k:relocate(x) for k,x in v.items()}
        return v
    for path in (PREPARED/'configuration').rglob('*'):
        if path.suffix == '.plist':path.write_bytes(plistlib.dumps(relocate(plistlib.loads(path.read_bytes())),sort_keys=False))
        elif path.suffix == '.json':c.save(path,relocate(json.loads(path.read_text())))
    spec = relocate(json.loads((OLD/'run-spec.json').read_text()))
    spec.update(manifest_sha256=c.sha(PREPARED/'configuration/manifest.json'),job_sha256=c.sha(PREPARED/'configuration/jobs/com.apple.lsd.plist'))
    c.save(PREPARED/'run-spec.json',spec)
    state=relocate(baseline)
    state.update(source_snapshot=str(provider),source_snapshot_sha256=c.sha(provider/'snapshot.json'))
    state['providers']['darlingserver']=c.sha(target)
    assert {n for n in baseline['providers'] if baseline['providers'][n]!=state['providers'][n]} == {'darlingserver'}
    c.save(PREPARED/'candidate-state.json',state)
    c.save(PREPARED/'receiving.json',dict(provider=state['source_snapshot_sha256'],handoff=PIN,prefix=str(PREFIX),verdict='ACCEPT: all 26 payload hashes and read-only modes verified; server-only delta',providers=state['providers']))


def mode(pin=None):
    assert pin is None
    receiving.verify(SENDER,PIN)
    receipt=json.loads((PREPARED/'receiving.json').read_text())
    r.DESCRIPTOR_ROOT=ROOT; r.DESCRIPTOR_HANDOFF=PREPARED/'provider'
    r.PREPARED=PREPARED; r.OUT=ROOT/'artifacts'; r.PREFIX=PREFIX
    r.PROVIDER=receipt['provider']
    manifest=receiving.verify(PREPARED/'provider',r.PROVIDER)
    r.ADAPTERS={n:manifest['files'][n] for n in ('darlingserver','libxsim_kernel.dylib','libxsim_kernel_sim.dylib','libsystem_sim_kernel.dylib')}
    return manifest


def configuration(process,maps=None,daemon=False):
    cfg=ORIGINAL_CONFIGURATION(process,maps,daemon)
    tail=mapdb.configure(cfg,PREPARED)
    stages=cfg['stages']
    stages['registration_return']['finish']=False
    stages['registration_return']['static_add']=['outer_return']
    stages['outer_return']=tail['stages'].pop('registration_return')
    stages['outer_return']['remove']=list(stages)
    stages['outer_return']['static_add']=['registration_log','runloop','listener']
    stages.update(tail['stages'])
    cfg['images']['cf']=tail['images']['cf']
    return cfg


ORIGINAL_CONFIGURATION=stage.configuration

def main():
    ROOT.mkdir(exist_ok=True)
    if '--record' in sys.argv:
        i=sys.argv.index('--record');return record(ROOT,sys.argv[i+1],sys.argv[i+2:],10800).returncode
    if '--prepare' in sys.argv:return prepare()
    receiving.mode=mode
    stage.ROOT=ROOT;stage.SELF=SELF;stage.configuration=configuration
    oldrun=c.run
    def routed(label,command,*args,**kwargs):
        command=[SELF if str(v)=='/workspace/tools/measure_bootstrap_registration_stage.py' else str(c.ROOT/'tools/receive_bootstrap_sandbox_v84.py') if str(v)==str(c.ROOT/'tools/measure_bootstrap_registration_stage.py') else v for v in command]
        return oldrun(label,command,*args,**kwargs)
    c.run=routed
    return stage.main()

if __name__=='__main__':sys.exit(main())
