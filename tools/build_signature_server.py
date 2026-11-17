"""Server-only catalog build against the frozen v1 dependency objects."""
import json
import os
from pathlib import Path
import shlex
import shutil
from tools import run_image_cache_lifetime as common
from tools.build_server_hash_perf import sha

ROOT=Path('/mnt/DATA/xsim-linux-cache/v1s')
BASE=Path('/mnt/DATA/xsim-linux-cache/v1/b1')
SOURCE=Path('/mnt/DATA/xsim-linux-cache/rb1/server-sig')
EVIDENCE=Path(__file__).resolve().parents[1]/'.cache/evidence/robustness/20261117-signature-validity-p1-r1'


def build(variant):
    if variant not in ('shadow','candidate','shadow2','candidate2'):
        raise ValueError(variant)
    common.EVIDENCE=EVIDENCE
    build=BASE/'darling/build'
    out=ROOT/('objects-'+variant); out.mkdir(exist_ok=True)
    catalog=ROOT/'catalog'
    catalog_hash=sha(catalog/'server.tsv')
    rows=[r for r in json.loads((build/'compile_commands.json').read_text()) if r.get('output','').startswith('src/external/darlingserver/CMakeFiles/darlingserver.dir/')]
    assert len(rows)==17
    def docker(cwd,args):
        return ['docker','run','--rm','--name','xsim-signature-build','--network','none','--user',f'{os.getuid()}:{os.getgid()}',
            '--mount','type=bind,source=/mnt/DATA/xsim-linux-cache/rb1/darling,target=/src/darling,readonly',
            '--mount',f'type=bind,source={SOURCE},target=/src/darling/src/external/darlingserver,readonly',
            '--mount',f'type=bind,source={build},target=/build,readonly',
            '--mount',f'type=bind,source={out},target=/sig','-w',cwd,'xsim-darling-builder:24.04',*args]
    for i,row in enumerate(rows):
        args=shlex.split(row['command']);rel=row['output'].split('src/external/darlingserver/')[1]
        (out/rel).parent.mkdir(parents=True,exist_ok=True)
        args[args.index('-o')+1]='/sig/'+rel
        args += ['-DXSIM_CATALOG_PATH="'+str(catalog/'server.tsv')+'"','-DXSIM_CATALOG_SHA="'+catalog_hash+'"']
        if variant.startswith('candidate'):
            args += ['-DXSIM_CATALOG_PUBLISH_IMAGE="e4dc8a607cc4f214216a22b858a059922747b322002037dda706df3d1eb9c876"']
        common.command(variant+'-compile-'+str(i),docker(row['directory'],args))
    args=shlex.split((build/'src/external/darlingserver/CMakeFiles/darlingserver.dir/link.txt').read_text())
    args=[a.replace('duct-tape/libdarlingserver_duct_tape.a','/build/src/external/darlingserver/duct-tape/libdarlingserver_duct_tape.a').replace('../../libsimple-linux/liblibsimple_darlingserver.a','/build/src/libsimple-linux/liblibsimple_darlingserver.a') for a in args]
    common.command(variant+'-link',docker('/sig',args))
    bundle=ROOT/('b-'+variant);bundle.mkdir()
    for p in BASE.iterdir():
        if p.name=='helpers': shutil.copytree(p,bundle/p.name)
        elif p.name!='provider':(bundle/p.name).symlink_to(os.path.relpath(p,bundle),target_is_directory=p.is_dir())
    dest=bundle/'provider';dest.mkdir()
    original=json.loads((BASE/'provider/snapshot.json').read_text())
    for name in original['files']:
        path=dest/name;path.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(out/'darlingserver' if name=='darlingserver' else BASE/'provider'/name,path)
    files={n:sha(dest/n) for n in original['files']}
    assert [n for n in files if files[n]!=original['files'][n]]==['darlingserver']
    (dest/'snapshot.json').write_text(json.dumps({**original,'files':files,'parent_snapshot_sha256':sha(BASE/'provider/snapshot.json'),'catalog_snapshot_sha256':sha(catalog/'snapshot.json')},indent=2)+'\n')
    for p in [*dest.rglob('*'),dest]:p.chmod(p.stat().st_mode&~0o222)
    common.note(variant+' frozen '+str(dest)+' '+sha(dest/'snapshot.json'))


def repackage(source, destination):
    if source not in ('shadow2','candidate2','shadow3','candidate3') or destination not in ('shadow3','candidate3','shadow4','candidate4'):
        raise ValueError('bounded packaging repair only')
    old=ROOT/('b-'+source);new=ROOT/('b-'+destination);new.mkdir()
    for p in old.iterdir():
        if p.name in ('helpers','provider'):
            shutil.copytree(p,new/p.name)
        else:
            (new/p.name).symlink_to(os.path.relpath(p.resolve(),new),target_is_directory=p.is_dir())
    # Frozen manifests must survive byte-for-byte. Only directory representation changes.
    for name in ('helpers','provider'):
        manifest=json.loads((new/name/'snapshot.json').read_text())
        for relative,value in manifest['files'].items():
            expected=value if isinstance(value,str) else value['sha256']
            assert sha(new/name/relative)==expected
        assert not (new/name).is_symlink()
    return new


if __name__=='__main__':
    import sys
    if len(sys.argv)==4 and sys.argv[1]=='repackage':
        print(repackage(sys.argv[2],sys.argv[3]))
    else:
        build(sys.argv[1])
