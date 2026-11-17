"""Server-only timing build against immutable v1 dependencies."""
import json, os, shlex, shutil, subprocess
from pathlib import Path
from tools import cache_disk_gate, run_image_cache_lifetime as common
from tools.build_xsim import sha
BASE=Path('/mnt/DATA/xsim-linux-cache/v1t')
OLD=BASE.parent/'v1/b1'
BUILD=OLD/'darling/build'
SOURCE=BASE.parent/'rb1/server-timing'
EVIDENCE=Path('/home/sal/dev/xsim-linux/.cache/evidence/performance/20261117-call-timing-r7b')

def build():
    common.EVIDENCE=EVIDENCE
    BASE.mkdir(exist_ok=True)
    out=BASE/'objects3';out.mkdir()
    cache_disk_gate.gate(EVIDENCE/'disk-gates.jsonl','build')
    def docker(cwd,args):
        return ['docker','run','--rm','--name','xsim-r7b-build','--network','none','--user',f'{os.getuid()}:{os.getgid()}',
          '-v',str(BASE.parent/'rb1/darling')+':/src/darling:ro',
          '-v',str(SOURCE)+':/src/darling/src/external/darlingserver:ro',
          '-v',str(SOURCE/'duct-tape/xnu')+':/src/darling/src/external/darlingserver/duct-tape/xnu:ro',
          '-v',str(BUILD)+':/build:ro','-v',str(out)+':/perf','-w',cwd,'xsim-darling-builder:24.04',*args]
    rows=[r for r in json.loads((BUILD/'compile_commands.json').read_text()) if r.get('output','').startswith('src/external/darlingserver/CMakeFiles/darlingserver.dir/') or r['file'].endswith('/duct-tape/src/thread.c')]
    assert len(rows)==18
    for i,r in enumerate(rows):
        args=shlex.split(r['command']);rel=r['output'].split('src/external/darlingserver/')[1]
        (out/rel).parent.mkdir(parents=True,exist_ok=True);args[args.index('-o')+1]='/perf/'+rel
        common.command('large-compile-'+str(i),docker(r['directory'],args))
    shutil.copyfile(BUILD/'src/external/darlingserver/duct-tape/libdarlingserver_duct_tape.a',out/'duct.a')
    common.command('large-archive',docker('/perf',['ar','r','duct.a','duct-tape/CMakeFiles/darlingserver_duct_tape.dir/src/thread.c.o']))
    args=shlex.split((BUILD/'src/external/darlingserver/CMakeFiles/darlingserver.dir/link.txt').read_text())
    args=[a.replace('duct-tape/libdarlingserver_duct_tape.a','/perf/duct.a').replace('../../libsimple-linux/liblibsimple_darlingserver.a','/build/src/libsimple-linux/liblibsimple_darlingserver.a') for a in args]
    common.command('large-link',docker('/perf',args))
    freeze(out)

def freeze(out):
    bundle=BASE/'bundle3';bundle.mkdir(exist_ok=True)
    for name in ('controller','display','host-kit','helpers','validators'):
        if not (bundle/name).exists():
            shutil.copytree(OLD/name,bundle/name,symlinks=False)
    provider=bundle/'provider';shutil.copytree(OLD/'provider',provider)
    (provider/'darlingserver').chmod(0o755);shutil.copyfile(out/'darlingserver',provider/'darlingserver')
    original=json.loads((OLD/'provider/snapshot.json').read_text())
    files={str(p.relative_to(provider)):sha(p) for p in provider.rglob('*') if p.is_file() and p.name!='snapshot.json'}
    assert set(files)==set(original['files'])
    assert [n for n in files if files[n]!=original['files'][n]]==['darlingserver']
    (provider/'snapshot.json').chmod(0o644)
    (provider/'snapshot.json').write_text(json.dumps({**original,'files':files,'parent_snapshot_sha256':sha(OLD/'provider/snapshot.json'),'timing_commit':subprocess.check_output(['git','-C',str(SOURCE),'rev-parse','HEAD'],text=True).strip()},indent=2))
    manifest={str(p.relative_to(bundle)):sha(p) for p in bundle.rglob('*') if p.is_file()}
    (bundle/'snapshot.json').write_text(json.dumps({'files':manifest},indent=2))
    for p in [*bundle.rglob('*'),bundle]:p.chmod(p.stat().st_mode & ~0o222)
    common.note('Build and real-copy frozen bundle complete; only provider darlingserver differs. Provider SHA '+sha(provider/'snapshot.json')+'; bundle SHA '+sha(bundle/'snapshot.json'))
if __name__=='__main__':
    import sys
    common.EVIDENCE=EVIDENCE
    freeze(BASE/'objects3') if '--freeze-only' in sys.argv else build()
