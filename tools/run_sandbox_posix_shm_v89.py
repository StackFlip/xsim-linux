"""Freeze the complete v88-derived provider; measure only in kernel's container."""
import argparse
import json
from pathlib import Path
import shutil
import tarfile
import struct
from tools import build_sandbox_posix_shm_v89_server as builder
from tools import build_sandbox_posix_shm_probe as probe
from tools.build_filesystem_identity import sha, verify_snapshot
from tools.observe_native_getcwd import record, DMG_SHA
from tools.run_sandbox_file_read_v84 import server_archive
from tools.run_memory_entry_copy_v85 import archive
from tools.store_replace_getattrlist import installed
ROOT=Path(__file__).resolve().parents[1]
WORK=Path('/mnt/DATA/xsim-linux-cache/native-sandbox-posix-shm-v89')
SNAPSHOT=WORK/'snapshot'
EVIDENCE=ROOT/'.cache/evidence/native-sandbox-posix-shm-20261103-r8'
PREFIX=WORK.parent/'nps89p'
OLD_PREFIX=WORK.parent/'nax88p'
OVERLAY=WORK.parent/'ios26-access-extended-v88-overlay'
DOCKER=['docker','exec','--user','root','xsim-native']
SOURCES=['native/sandbox_posix_shm_probe.c','native/patches/darlingserver-sandbox-posix-shm-v89.patch',
 'tools/build_sandbox_posix_shm_v89_server.py','tools/build_sandbox_posix_shm_probe.py',
 'tools/run_sandbox_posix_shm_v89.py','tests/test_sandbox_posix_shm.py','tests/sandbox_posix_shm_fixture.cpp']
def save(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
def run(n,c,t=180):
 r=record(EVIDENCE,n,c,t);r.check_returncode();return r

def static_shape(slice_path, sandbox_path):
 b=slice_path.read_bytes()
 def cf(a):
  pointer,length=struct.unpack_from('<QQ',b,a+16)
  pointer&=0xffffffff
  return b[pointer:pointer+length].decode()
 operations=[cf(a&0xffffffff) for a in struct.unpack_from('<QQQ',b,0xee1d0)]
 lib=sandbox_path.read_bytes()
 if lib[:4]!=bytes.fromhex('cafebabe'):raise ValueError('expected original universal library')
 offset=struct.unpack_from('>I',lib,16)[0];lib=lib[offset:]
 target=0x10f0+struct.unpack_from('<i',lib,0x10f0+17*4)[0]
 if target!=0xfa8:raise ValueError('unexpected public filter17 jump')
 return dict(operations=operations,name_format=cf(0xde6b8),slice_sha256=sha(slice_path),
  sandbox_sha256=sha(sandbox_path),public_filter=17,internal_filter=5,jump_target=hex(target),
  call_offset='0x6a634',flags_load_offset='0x6a4c8',name_format_cf_offset='0xde6b8',
  operation_array_offset='0xee1d0')

def candidate():
 if sha(builder.BASE/'snapshot.json')!=builder.BASE_PIN:raise ValueError('v88 changed')
 verify_snapshot(builder.BASE)
 out=WORK/'candidate';shutil.copytree(builder.BASE,out)
 for p in [out,*out.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
 provenance=json.loads((WORK/'build/build/build-provenance.json').read_text())
 binary=Path(provenance['binary'])
 if sha(binary)!=provenance['binary_sha256']:raise ValueError('build changed')
 shutil.copyfile(binary,out/'darlingserver')
 receipt=json.loads((out/'installation-receipt.json').read_text())
 receipt.update(predecessor_snapshot=str(builder.BASE),predecessor_snapshot_sha256=builder.BASE_PIN,
  prior_provider_sha256=receipt['provider_sha256'].copy(),changed_roles=['darlingserver'])
 receipt['provider_sha256']['darlingserver']=sha(binary)
 save(out/'installation-receipt.json',receipt)
 for kind,mapping in [('host',receipt['host_install_mapping']),('overlay',receipt['overlay_install_mapping'])]:
  archive(out/('install-'+kind+'-provider.tar'),[(out/r,p.lstrip('/')) for r,p in mapping.items()])
 rollback=out/'rollback-v88';rollback.mkdir();server_archive(rollback/'install-prior-server.tar',builder.BASE/'darlingserver')
 shutil.copyfile(WORK/'build/build/build-provenance.json',out/'posix-shm-build-provenance.json')
 shutil.copyfile(WORK/'build/protocol-equality.json',out/'posix-shm-protocol-equality.json')
 with tarfile.open(out/'posix-shm-server-source.tar.gz','w:gz') as a:
  for name in ['source','wrapper']:a.add(WORK/'build'/name,arcname=name)
 probe.build(WORK/'probe-build');shutil.copytree(WORK/'probe-build',out/'posix-shm-probe')
 for s in SOURCES:
  d=out/'posix-shm-source'/s;d.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/s,d)
 seal_candidate()
 return out

def seal_candidate():
 out=WORK/'candidate'
 for source in SOURCES:
  shutil.copyfile(ROOT/source,out/'posix-shm-source'/source)
 manifest(out)
 for p in sorted(out.rglob('*'),reverse=True):p.chmod(0o555 if p.is_dir() else 0o444)
 out.chmod(0o555)
 verify_snapshot(out)

def manifest(out):
 save(out/'snapshot.json',dict(runtime_apple_files_modified=False,predecessor_snapshot_sha256=builder.BASE_PIN,
  files={str(p.relative_to(out)):sha(p) for p in sorted(out.rglob('*')) if p.is_file() and p!=out/'snapshot.json'}))

def install_run():
 out=WORK/'candidate';verify_snapshot(out)
 if PREFIX.exists():raise ValueError('candidate prefix exists; reuse after investigating')
 installed(EVIDENCE,'prior',builder.BASE,OVERLAY)
 ps=run('entry-processes',DOCKER+['ps','-eo','pid=,stat=,args='])
 owned=[l for l in ps.stdout.decode().splitlines() if 'darlingserver '+str(OLD_PREFIX)+' ' in l and not l.split()[1].startswith('Z')]
 if len(owned)!=1:raise ValueError('expected current owned server')
 run('disk-floor-install',['python3','tools/disk_floor.py'])
 run('stop-prior',DOCKER+['env','DPREFIX='+str(OLD_PREFIX),'timeout','30','darling','shutdown'])
 ps=run('stopped-processes',DOCKER+['ps','-eo','pid=,stat=,args='])
 if any('darlingserver ' in l and not l.split()[1].startswith('Z') for l in ps.stdout.decode().splitlines()):raise ValueError('live server remains')
 run('install-server',DOCKER+['install','-m','755',str(out/'darlingserver'),'/usr/bin/darlingserver'])
 installed(EVIDENCE,'candidate',out,OVERLAY)
 run('disk-floor-start',['python3','tools/disk_floor.py'])
 run('start',DOCKER+['env','DPREFIX='+str(PREFIX),'timeout','90','darling','shell','/usr/bin/true'],100)
 measure(1)

def measure(attempt):
 if attempt not in (1,2,3):raise ValueError('at most three attempts')
 out=EVIDENCE/('attempt'+str(attempt));out.mkdir(exist_ok=False)
 installed(out,'providers',WORK/'candidate',OVERLAY)
 record(out,'image-sha',DOCKER+['sha256sum','/runtime-image.dmg'],600).check_returncode()
 if (out/'image-sha.stdout').read_text().split()[0]!=DMG_SHA:raise ValueError('DMG changed')
 record(out,'disk-floor',['python3','tools/disk_floor.py']).check_returncode()
 guest='/Volumes/SystemRoot'+str(OVERLAY)
 r=record(out,'live',DOCKER+['env','DPREFIX='+str(PREFIX),'timeout','--kill-after=5','240','darling','shell','env',
  'DYLD_ROOT_PATH='+guest,'IPHONE_SIMULATOR_ROOT='+guest,'SIMULATOR_ROOT='+guest,
  '/Volumes/SystemRoot'+str(WORK/'candidate/posix-shm-probe/sandbox_posix_shm_probe_sim'),'main','/FBW1:com.apple.SpringBoard'],250)
 r.check_returncode()
 text=r.stdout.decode()
 for marker in ['label=self_none result=0','label=unknown_self result=-45','label=cross_process_live_none_token result=-45',
                'label=unsupported_operation result=-78','label=unaligned_output result=-45','label=create_none result=0']:
  if marker not in text:raise ValueError('missing '+marker)
 if 'pass=0' in text or 'failures=1' in text:raise ValueError('probe failure')
 save(out/'result.json',dict(component_pass=True,original_process_replay=False,stdout=text))
 installed(out,'closing',WORK/'candidate',OVERLAY)
 record(out,'closing-processes',DOCKER+['ps','-eo','pid=,stat=,args=']).check_returncode()

def freeze():
 out=WORK/'candidate';shutil.copytree(out,SNAPSHOT)
 for p in [SNAPSHOT,*SNAPSHOT.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
 for s in SOURCES:
  if sha(ROOT/s)!=sha(SNAPSHOT/'posix-shm-source'/s):raise ValueError('source changed after build: '+s)
 shutil.copytree(EVIDENCE,SNAPSHOT/'posix-shm-qualification',ignore=shutil.ignore_patterns('report.md'))
 save(SNAPSHOT/'posix-shm-handoff.json',dict(evidence=str(EVIDENCE/'report.md'),component_only=True,
  complete_provider_base='v88 including access_extended',changed_roles=['darlingserver'],
  independent_original_FrontBoard_replay_required=True))
 manifest(SNAPSHOT)
 for p in sorted(SNAPSHOT.rglob('*'),reverse=True):p.chmod(0o555 if p.is_dir() else 0o444)
 SNAPSHOT.chmod(0o555);verify_snapshot(SNAPSHOT)
 save(EVIDENCE/'frozen.json',dict(path=str(SNAPSHOT),sha256=sha(SNAPSHOT/'snapshot.json')))

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['candidate','install-run','freeze']);a=p.parse_args()
 {'candidate':candidate,'install-run':install_run,'freeze':freeze}[a.action]()
