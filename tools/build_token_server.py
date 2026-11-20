"""Build only darlingserver against v1/b1; freeze the signature candidate payload."""
import json
import os
from pathlib import Path
import shlex
import shutil
from tools import run_image_cache_lifetime as common
from tools.build_server_hash_perf import sha
ROOT=Path('/mnt/DATA/xsim-linux-cache/v1b-claude')
SOURCE=Path('/mnt/DATA/xsim-linux-cache/rb1/server-sbx-claude')
BASE=Path('/mnt/DATA/xsim-linux-cache/v1/b1')
PARENT=Path('/mnt/DATA/xsim-linux-cache/v1s/b-candidate4')
CATALOG=Path('/mnt/DATA/xsim-linux-cache/v1s/catalog')
# Absolute: the race worktree has no .cache of its own.
EVIDENCE=Path('/home/sal/dev/xsim-linux/.cache/evidence/robustness/20261120-token-service-race/claude')
VARIANTS=('shadow','candidate','candidate2')
NAME='xsim-token-build-claude'
# candidate2 = candidate plus duct-tape memory.c (memory-entry share mask) compiled
# from the same server worktree and linked ahead of the duct-tape archive.
DUCT_TAPE=('memory.c',)
def build(variant,tag=None):
 # tag names the output directories (objects-<tag>, b-<tag>); default the variant.
 tag=tag or variant
 # Both variants compile all 17 server objects: headers shared by several
 # translation units change, so no object is reused across variants.
 if variant not in VARIANTS:raise ValueError(variant)
 common.EVIDENCE=EVIDENCE
 ROOT.mkdir(exist_ok=True);out=ROOT/('objects-'+tag)
 out.mkdir()
 build=BASE/'darling/build'
 rows=[r for r in json.loads((build/'compile_commands.json').read_text()) if r.get('output','').startswith('src/external/darlingserver/CMakeFiles/darlingserver.dir/')]
 assert len(rows)==17
 if variant=='candidate2':
  rows=rows+[r for r in json.loads((build/'compile_commands.json').read_text())
   if r.get('output','').startswith('src/external/darlingserver/duct-tape/CMakeFiles/darlingserver_duct_tape.dir/src/')
   and r['file'].rsplit('/',1)[1] in DUCT_TAPE]
  assert len(rows)==17+len(DUCT_TAPE)
 def docker(cwd,args):
  return ['docker','run','--rm','--name',NAME,'--network','none','--user',f'{os.getuid()}:{os.getgid()}',
   '--mount','type=bind,source=/mnt/DATA/xsim-linux-cache/rb1/darling,target=/src/darling,readonly',
   '--mount',f'type=bind,source={SOURCE},target=/src/darling/src/external/darlingserver,readonly',
   '--mount',f'type=bind,source={build},target=/build,readonly',
   '--mount',f'type=bind,source={out},target=/out','-w',cwd,'xsim-darling-builder:24.04',*args]
 for i,row in enumerate(rows):
  args=shlex.split(row['command']);rel=row['output'].split('src/external/darlingserver/')[1]
  (out/rel).parent.mkdir(parents=True,exist_ok=True);args[args.index('-o')+1]='/out/'+rel
  args += ['-DXSIM_CATALOG_PATH="'+str(CATALOG/'server.tsv')+'"','-DXSIM_CATALOG_SHA="'+sha(CATALOG/'server.tsv')+'"',
   '-DXSIM_CATALOG_PUBLISH_IMAGE="e4dc8a607cc4f214216a22b858a059922747b322002037dda706df3d1eb9c876"']
  if variant.startswith('candidate') and '/duct-tape/' not in '/'+rel:args+=['-DXSIM_TOKEN_PUBLISH=1']
  common.command(tag+'-compile-'+str(i),docker(row['directory'],args))
 args=shlex.split((build/'src/external/darlingserver/CMakeFiles/darlingserver.dir/link.txt').read_text())
 extra=['/out/'+r['output'].split('src/external/darlingserver/')[1] for r in rows[17:]]
 if extra:
  # Objects before the archive define every symbol of their source file, so
  # the archive's own member for that file is never pulled.
  at=next(i for i,a in enumerate(args) if a.endswith('duct-tape/libdarlingserver_duct_tape.a'))
  args=args[:at]+extra+args[at:]
 args=[a.replace('duct-tape/libdarlingserver_duct_tape.a','/build/src/external/darlingserver/duct-tape/libdarlingserver_duct_tape.a').replace('../../libsimple-linux/liblibsimple_darlingserver.a','/build/src/libsimple-linux/liblibsimple_darlingserver.a') for a in args]
 common.command(tag+'-link',docker('/out',args))
 bundle=ROOT/('b-'+tag);bundle.mkdir()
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
 common.note(tag+' frozen '+sha(dest/'snapshot.json'))
if __name__=='__main__':
 import sys
 build(sys.argv[1])
