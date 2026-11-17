"""Build only darlingserver against v1/b1; freeze the signature candidate payload."""
import json
import os
from pathlib import Path
import shlex
import shutil
from tools import run_image_cache_lifetime as common
from tools.build_server_hash_perf import sha
ROOT=Path('/mnt/DATA/xsim-linux-cache/v1b')
SOURCE=Path('/mnt/DATA/xsim-linux-cache/rb1/server-sbx')
BASE=Path('/mnt/DATA/xsim-linux-cache/v1/b1')
PARENT=Path('/mnt/DATA/xsim-linux-cache/v1s/b-candidate4')
CATALOG=Path('/mnt/DATA/xsim-linux-cache/v1s/catalog')
EVIDENCE=Path(__file__).resolve().parents[1]/'.cache/evidence/robustness/20261117-sandbox-token-service-r1'
def build(variant):
 if variant not in ('shadow','shadow2','candidate','candidate2'):raise ValueError(variant)
 common.EVIDENCE=EVIDENCE
 ROOT.mkdir(exist_ok=True);out=ROOT/('objects-'+variant)
 reuse=ROOT/('objects-shadow' if variant=='shadow2' else 'objects-shadow2')
 if variant!='shadow':shutil.copytree(reuse,out)
 else:out.mkdir()
 build=BASE/'darling/build'
 rows=[r for r in json.loads((build/'compile_commands.json').read_text()) if r.get('output','').startswith('src/external/darlingserver/CMakeFiles/darlingserver.dir/')]
 assert len(rows)==17
 def docker(cwd,args):
  return ['docker','run','--rm','--name','xsim-token-build','--network','none','--user',f'{os.getuid()}:{os.getgid()}',
   '--mount','type=bind,source=/mnt/DATA/xsim-linux-cache/rb1/darling,target=/src/darling,readonly',
   '--mount',f'type=bind,source={SOURCE},target=/src/darling/src/external/darlingserver,readonly',
   '--mount',f'type=bind,source={build},target=/build,readonly',
   '--mount',f'type=bind,source={out},target=/out','-w',cwd,'xsim-darling-builder:24.04',*args]
 for i,row in enumerate(rows):
  if variant!='shadow' and i not in ((4,9) if variant=='candidate2' else (4,)):continue
  args=shlex.split(row['command']);rel=row['output'].split('src/external/darlingserver/')[1]
  (out/rel).parent.mkdir(parents=True,exist_ok=True);args[args.index('-o')+1]='/out/'+rel
  args += ['-DXSIM_CATALOG_PATH="'+str(CATALOG/'server.tsv')+'"','-DXSIM_CATALOG_SHA="'+sha(CATALOG/'server.tsv')+'"',
   '-DXSIM_CATALOG_PUBLISH_IMAGE="e4dc8a607cc4f214216a22b858a059922747b322002037dda706df3d1eb9c876"']
  if variant.startswith('candidate'):args+=['-DXSIM_TOKEN_PUBLISH=1']
  common.command(variant+'-compile-'+str(i),docker(row['directory'],args))
 args=shlex.split((build/'src/external/darlingserver/CMakeFiles/darlingserver.dir/link.txt').read_text())
 args=[a.replace('duct-tape/libdarlingserver_duct_tape.a','/build/src/external/darlingserver/duct-tape/libdarlingserver_duct_tape.a').replace('../../libsimple-linux/liblibsimple_darlingserver.a','/build/src/libsimple-linux/liblibsimple_darlingserver.a') for a in args]
 common.command(variant+'-link',docker('/out',args))
 bundle=ROOT/('b-'+variant);bundle.mkdir()
 for p in PARENT.iterdir():
  if p.name=='provider':continue
  if p.name=='helpers':shutil.copytree(p,bundle/p.name)
  else:(bundle/p.name).symlink_to(os.path.relpath(p.resolve(),bundle),target_is_directory=p.is_dir())
 dest=bundle/'provider';dest.mkdir()
 manifest=json.loads((PARENT/'provider/snapshot.json').read_text())
 for name in manifest['files']:
  p=dest/name;p.parent.mkdir(parents=True,exist_ok=True)
  shutil.copy2(out/'darlingserver' if name=='darlingserver' else PARENT/'provider'/name,p)
 files={n:sha(dest/n) for n in manifest['files']}
 assert [n for n in files if files[n]!=manifest['files'][n]]==['darlingserver']
 (dest/'snapshot.json').write_text(json.dumps({**manifest,'files':files,'parent_snapshot_sha256':sha(PARENT/'provider/snapshot.json')},indent=2)+'\n')
 for p in [*dest.rglob('*'),dest]:p.chmod(p.stat().st_mode&~0o222)
 common.note(variant+' frozen '+sha(dest/'snapshot.json'))
if __name__=='__main__':
 import sys
 build(sys.argv[1])
