"""Round-8 adapter-only builds and private timing lifetimes."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import run_call_timing_lifetime as runner
from tools import run_image_cache_lifetime as common
from tools.build_xsim import sha
from tools.patch_darling_kernel import set_platform
ROOT=Path(__file__).resolve().parents[1]
OUT=Path('/mnt/DATA/xsim-linux-cache/v1w')
OLD=OUT.parent/'v1/b1'
CONTROL=OUT.parent/'v1t/bundle3'
EVIDENCE=ROOT/'.cache/evidence/performance/20261117-workloop-wait-r8'

def compile_command(out, defines):
    c=json.loads((OLD/'logs/adapters/commands/019-base-workloop.json').read_text())['command']
    c[c.index('-c')+1]=str(ROOT/'native/workloop.c')
    c[c.index('-o')+1]=str(out/'workloop.o')
    c[c.index('-MF')+1]=str(out/'workloop.o.d')
    return [c[0], *defines, *c[1:]]

def build(name,defines):
    common.EVIDENCE=EVIDENCE
    out=OUT/name;out.mkdir(parents=True)
    common.command(name+'-compile',compile_command(out,defines))
    c=json.loads((OLD/'logs/adapters/commands/053-base-link.json').read_text())['command']
    c[c.index('-o')+1]=str(out/'linked.dylib')
    c=[str(out/'workloop.o') if x.endswith('/objects/workloop.o') else x for x in c]
    common.command(name+'-link',c)
    bundle=out/'bundle';shutil.copytree(CONTROL,bundle,symlinks=False)
    provider=bundle/'provider'
    manifest=json.loads((provider/'snapshot.json').read_text())
    changed=[]
    for rel in manifest['files']:
        if Path(rel).name not in ('libxsim_kernel_base.dylib','libxsim_kernel_base_sim.dylib'):continue
        p=provider/rel;p.chmod(0o644);shutil.copyfile(out/'linked.dylib',p)
        if p.name.endswith('_sim.dylib'):set_platform(p,7)
        changed.append(rel)
    assert len(changed)==2,changed
    hashes={p:sha(provider/p) for p in manifest['files']}
    assert sorted(p for p in hashes if hashes[p]!=manifest['files'][p])==sorted(changed)
    p=provider/'snapshot.json';p.chmod(0o644);p.write_text(json.dumps({**manifest,'files':hashes,'parent_snapshot_sha256':sha(CONTROL/'provider/snapshot.json'),'round8_defines':defines},indent=2))
    p=bundle/'snapshot.json';p.chmod(0o644);p.write_text(json.dumps({'files':{str(p.relative_to(bundle)):sha(p) for p in bundle.rglob('*') if p.is_file() and p!=bundle/'snapshot.json'}},indent=2))
    for p in [*bundle.rglob('*'),bundle]:p.chmod(p.stat().st_mode & ~0o222)
    (EVIDENCE/(name+'-hashes.json')).write_text(json.dumps(dict(changed=changed,files=hashes,provider_sha256=sha(provider/'snapshot.json'),bundle_sha256=sha(bundle/'snapshot.json')),indent=2))
    common.note(name+' built and frozen; only two base adapter files differ from timing control.')

def configure(variant):
    runner.BASE=OUT;runner.EVIDENCE=EVIDENCE;runner.BUNDLE=OUT/variant/'bundle';runner.CONTAINER='xsim-workloop-r8'

if __name__=='__main__':
    action=sys.argv[1]
    if action=='build':build(sys.argv[2],sys.argv[3:])
    else:
        configure(os.environ['XSIM_R8_VARIANT'])
        if action=='controller':runner.controller(Path(sys.argv[2]),bool(int(sys.argv[3])))
        else:runner.run(sys.argv[2],bool(int(sys.argv[3])))
