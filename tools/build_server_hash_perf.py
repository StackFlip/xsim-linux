"""Relink only the performance server, retaining all existing dependency objects."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import sys
from tools import run_image_cache_lifetime as common

ROOT=Path('/mnt/DATA/xsim-linux-cache/pf3')
SOURCE=ROOT/'server'
BUILD=common.BUILD/'darling/build'
EVIDENCE=Path(__file__).resolve().parents[1]/'.cache/evidence/performance/20261117-server-hash-r3'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def build(variant):
    common.EVIDENCE=EVIDENCE
    common.lane(variant+' compile preparation')
    out=ROOT/('objects-'+variant); out.mkdir(exist_ok=True)
    commands=json.loads((BUILD/'compile_commands.json').read_text())
    rows=[r for r in commands if r.get('output','').startswith('src/external/darlingserver/CMakeFiles/darlingserver.dir/')]
    assert len(rows)==17
    def docker(cwd,args):
        return ['docker','run','--rm','--name','xsim-perf-build','--network','none','--user',f'{os.getuid()}:{os.getgid()}',
          '--mount','type=bind,source=/home/sal/dev/stackflip/darling,target=/src/darling,readonly',
          '--mount',f'type=bind,source={SOURCE},target=/src/darling/src/external/darlingserver,readonly',
          '--mount',f'type=bind,source={BUILD},target=/build,readonly',
          '--mount',f'type=bind,source={out},target=/perf','-w',cwd,'xsim-darling-builder:24.04',*args]
    for i,row in enumerate(rows):
        common.lane(variant+' compile '+str(i))
        args=shlex.split(row['command']); rel=row['output'].split('src/external/darlingserver/')[1]
        (out/rel).parent.mkdir(parents=True,exist_ok=True)
        args[args.index('-o')+1]='/perf/'+rel
        if variant=='ab': args.append('-O2')
        common.command(variant+'-compile-'+str(i),docker(row['directory'],args))
    common.lane(variant+' link')
    args=shlex.split((BUILD/'src/external/darlingserver/CMakeFiles/darlingserver.dir/link.txt').read_text())
    args=[a.replace('duct-tape/libdarlingserver_duct_tape.a','/build/src/external/darlingserver/duct-tape/libdarlingserver_duct_tape.a').replace('../../libsimple-linux/liblibsimple_darlingserver.a','/build/src/libsimple-linux/liblibsimple_darlingserver.a') for a in args]
    common.command(variant+'-link',docker('/perf',args))
    common.lane(variant+' freeze')
    parent=common.BUILD/'provider'; dest=ROOT/('provider-'+variant); dest.mkdir()
    original=json.loads((parent/'snapshot.json').read_text())
    for p in parent.rglob('*'):
        if p.is_dir(): continue
        rel=p.relative_to(parent)
        if str(rel)=='snapshot.json':continue
        d=dest/rel;d.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(out/'darlingserver' if str(rel)=='darlingserver' else p,d)
    files={str(p.relative_to(dest)):sha(p) for p in dest.rglob('*') if p.is_file()}
    assert set(files)==set(original['files'])
    assert [n for n in files if files[n]!=original['files'][n]]==['darlingserver']
    meta={**original,'files':files,'parent_snapshot_sha256':sha(parent/'snapshot.json'),'variant':variant}
    (dest/'snapshot.json').write_text(json.dumps(meta,indent=2)+'\n')
    for p in [*dest.rglob('*'),dest]:p.chmod(p.stat().st_mode & ~0o222)
    common.note(f'{variant} frozen provider {dest}; snapshot SHA256 {sha(dest/"snapshot.json")}; only darlingserver differs; all real copies.')

if __name__=='__main__':build(sys.argv[1])
