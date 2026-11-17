"""Adapter-only round ten builds, probes and bounded measurements."""
import json
import os
from pathlib import Path
import shutil
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import workloop_wait_round as r, run_workloop_components as components
from tools import run_image_cache_lifetime as common
from tools.patch_darling_kernel import set_platform
from tools.build_xsim import sha
r.OUT=Path('/mnt/DATA/xsim-linux-cache/v1x')
r.EVIDENCE=r.ROOT/'.cache/evidence/performance/20261117-workloop-wait-r10'
r.CONTROL=Path('/mnt/DATA/xsim-linux-cache/v1w/b1/bundle')
common.EVIDENCE=r.EVIDENCE

def configure(variant):
    r.runner.BASE=r.OUT;r.runner.EVIDENCE=r.EVIDENCE
    r.runner.BUNDLE=r.CONTROL if variant=='control' else r.OUT/variant/'bundle'
    r.runner.CONTAINER='xsim-rebase-r10'

def build(name, event=False):
    out=r.OUT/name;out.mkdir(parents=True)
    defines=['-DXSIM_WORKLOOP_LOCAL_HANDOFF','-DXSIM_WORKQUEUE_LOCAL_EVENT_LOCK']
    if event:defines+=['-DXSIM_WORKLOOP_EVENT_WAIT']
    for source,record in [('workloop','019-base-workloop.json'),('workqueue','017-base-workqueue.json')]:
        c=json.loads((r.OLD/'logs/adapters/commands'/record).read_text())['command']
        c[c.index('-c')+1]=str(r.ROOT/'native'/f'{source}.c')
        c[c.index('-o')+1]=str(out/f'{source}.o');c[c.index('-MF')+1]=str(out/f'{source}.d')
        common.command(name+'-'+source,[c[0],*defines,*c[1:]])
    c=json.loads((r.OLD/'logs/adapters/commands/053-base-link.json').read_text())['command']
    c[c.index('-o')+1]=str(out/'linked.dylib')
    c=[str(out/Path(x).name) if x.endswith(('/objects/workloop.o','/objects/workqueue.o')) else x for x in c]
    common.command(name+'-link',c)
    bundle=out/'bundle';shutil.copytree(r.CONTROL,bundle)
    provider=bundle/'provider';manifest=json.loads((provider/'snapshot.json').read_text())
    for rel in manifest['files']:
        if Path(rel).name in ('libxsim_kernel_base.dylib','libxsim_kernel_base_sim.dylib'):
            p=provider/rel;p.chmod(0o644);shutil.copyfile(out/'linked.dylib',p)
            if p.name.endswith('_sim.dylib'):set_platform(p,7)
    hashes={p:sha(provider/p) for p in manifest['files']}
    changed=[p for p in hashes if hashes[p]!=manifest['files'][p]]
    assert len(changed)==2,changed
    p=provider/'snapshot.json';p.chmod(0o644);p.write_text(json.dumps({**manifest,'files':hashes,'parent_snapshot_sha256':sha(r.CONTROL/'provider/snapshot.json'),'round10_defines':defines},indent=2))
    p=bundle/'snapshot.json';p.chmod(0o644);p.write_text(json.dumps({'files':{str(p.relative_to(bundle)):sha(p) for p in bundle.rglob('*') if p.is_file() and p!=bundle/'snapshot.json'}},indent=2))
    for p in [*bundle.rglob('*'),bundle]:p.chmod(p.stat().st_mode & ~0o222)
    (r.EVIDENCE/(name+'-hashes.json')).write_text(json.dumps(dict(changed=changed,files=hashes,provider_sha256=sha(provider/'snapshot.json'),bundle_sha256=sha(bundle/'snapshot.json')),indent=2))
    common.note(name+' built and frozen; only base adapter host/simulator files differ from B.')

def probes():
    out=r.OUT/'probes';out.mkdir(parents=True,exist_ok=True)
    for name in ('workloop','workloop_latency','workloop_readiness'):
        src=r.ROOT/'native'/f'{name}_probe.c'
        if name=='workloop':
            shutil.copyfile('/mnt/DATA/xsim-linux-cache/v1w/probes/workloop',out/name);continue
        obj=out/f'{name}.o'
        common.command(name+'-compile',['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-std=c11','-O2','-c',src,'-o',obj])
        symbols=common.command(name+'-symbols',['llvm-nm-19','--undefined-only','--just-symbol-name',obj]).stdout.splitlines()+['dyld_stub_binder']
        tbd=out/f'{name}.tbd';tbd.write_text('--- !tapi-tbd\ntbd-version: 4\ntargets: [ x86_64-macos ]\ninstall-name: /usr/lib/libSystem.B.dylib\nexports:\n  - targets: [ x86_64-macos ]\n    symbols: [ '+', '.join(symbols)+' ]\n...\n')
        common.command(name+'-link',['ld64.lld','-arch','x86_64','-platform_version','macos','11.0','11.0',tbd,obj,'-o',out/name])


def measure():
    # A failed its normal-message latency gate; only the independent C proceeds.
    from tools.summarize_workloop_round import summarize
    from tools.run_workloop_round_lifetimes import problems
    os.environ['XSIM_TIMING_WRAPPER']=str(Path(__file__).resolve())
    os.environ['XSIM_TIMING_START_LIMIT']='7'
    os.environ['XSIM_R10_VARIANT']='bc'
    configure('bc')
    for name in ('bc-first','bc-second'):
        r.runner.run(name,True)
        result=summarize(name)
        issues=problems(result)
        common.note(name+' summary '+json.dumps(dict(times=result.get('times'),issues=issues)))
        if issues:raise RuntimeError('Stop C: '+repr(issues))

if __name__=='__main__':
    action=sys.argv[1]
    if action=='measure':measure()
    elif action=='build':build(sys.argv[2],len(sys.argv)>3)
    elif action=='probes':probes()
    elif action=='component':
        os.environ['XSIM_COMPONENT_PREFIX']='xsim-workloop-r10-component-'
        os.environ['XSIM_COMPONENT_PROBES']='workloop,workloop_latency,workloop_readiness:clear,workloop_readiness:dispatch,workloop_readiness:level'
        components.run(sys.argv[2])
    else:
        configure(os.environ['XSIM_R10_VARIANT'])
        if action=='controller':r.runner.controller(Path(sys.argv[2]),bool(int(sys.argv[3])))
        else:r.runner.run(sys.argv[2],bool(int(sys.argv[3])))
