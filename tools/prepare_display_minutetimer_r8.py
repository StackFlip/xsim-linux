"""Compose r8 with fresh device data and the trap-95 provider and three verified frozen inputs."""
import hashlib
import json
import os
from pathlib import Path
import plistlib
import subprocess
from tools.measure_display_render_present import relocate_replay
from tools.display_data_snapshots import command

BASE=Path('/mnt/DATA/xsim-linux-cache')
ROOT=BASE/'display-recorder-composition-20261109-r8'
OLD=BASE/'display-recorder-composition-20261109-r7'
PREFIX=BASE/'display-recorder-r8-prefix'
KERNEL=BASE/'kernel-mk-timer-arm-leeway-20261109-r1/provider-final'

def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def main():
    ROOT.mkdir(exist_ok=True)
    def run(name,args):return command(ROOT,name,['docker','exec','--user','root','xsim-display',*map(str,args)])
    # Full frozen verification runs in the receiving namespace for runtime links.
    check="""import json,hashlib,pathlib,stat,sys
for path,expected in json.loads(sys.argv[1]):
 p=pathlib.Path(path); m=p/'snapshot.json'
 def sha(f):
  f=pathlib.Path(str(f.resolve()).replace('/mnt/DATA/xsim-linux-cache/host-runtime-mount','/ios-mount-root'))
  with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
 assert sha(m)==expected and not m.stat().st_mode&0o222
 data=json.loads(m.read_text())
 for name,value in data['files'].items():
  f=p/name; h=value['sha256'] if isinstance(value,dict) else value
  assert sha(f)==h,(f,h)
  if not f.is_symlink():assert not f.stat().st_mode&0o222,f
 print(path,len(data['files']),expected)
"""
    prior=json.loads((OLD/'composition.json').read_text());pins=prior['pins'];pins['kernel']=dict(path=str(KERNEL),sha256='0faf6d9264d0b5e531be8c61d842a3932189fcb5309eef500268dee5d9d1fe6b')
    run('verify-snapshots',['python3','-c',check,json.dumps([(p['path'],p['sha256']) for p in pins.values()])])
    run('preparation-census',['python3','-c',"from tools.run_display_host_services import receiver_inventory;import json;print(json.dumps(receiver_inventory()))"])
    run('clone-prefix',['cp','-a','--reflink=always',BASE/'display-recorder-r7-prefix',PREFIX])
    for name in ('ui-device','overlay','configuration','ui-configuration'):
        run('clone-'+name,['cp','-a','--reflink=always',OLD/name,ROOT/name])
    fresh="""import pathlib,shutil,sys
from tools.prepare_simulator_bootstrap import prepare_device_data,prepare_installd_directories
root,old,prefix=map(pathlib.Path,sys.argv[1:])
(root/'device').mkdir()
for p in (old/'device').iterdir():
 if p.is_file() and not p.is_symlink():shutil.copy2(p,root/'device'/p.name)
prepare_device_data(root/'device/data');prepare_installd_directories(root/'device/data')
for name in ('.init.pid','.init.pid.lock','.darlingserver.sock'):
 p=prefix/name
 if p.exists() or p.is_symlink():p.unlink()
"""
    run('fresh-device',['python3','-c',fresh,ROOT,OLD,PREFIX])
    replacements=[(OLD,ROOT),(BASE/'display-recorder-r7-prefix',PREFIX)]
    rewrite="""import sys,json,plistlib,os
from pathlib import Path
from tools.measure_display_render_present import relocate_replay
root=Path(sys.argv[1]);old=Path(sys.argv[2]);prefix=Path(sys.argv[3]);oldprefix=Path(sys.argv[4]);rep=[(old,root),(oldprefix,prefix)]
for name in ('configuration','ui-configuration','overlay'):
 for p in (root/name).rglob('*'):
  if p.is_symlink():
   t=os.readlink(p);n=t.replace(str(old),str(root)).replace(str(oldprefix),str(prefix))
   if n!=t:p.unlink();p.symlink_to(n)
  elif p.is_file() and name!='overlay':
   if p.suffix=='.plist':p.write_bytes(plistlib.dumps(relocate_replay(plistlib.loads(p.read_bytes()),rep),sort_keys=False))
   elif p.suffix=='.json':p.write_text(json.dumps(relocate_replay(json.loads(p.read_text()),rep),indent=2)+'\\n')
   elif p.suffix=='.sh':p.write_text(p.read_text().replace(str(old),str(root)).replace(str(oldprefix),str(prefix)))
for name in ('configuration','ui-configuration'):
 p=root/name/'manifest.json';m=json.loads(p.read_text());import hashlib
 m['generated_files']={n:hashlib.sha256((p.parent/n).read_bytes()).hexdigest() for n in m['generated_files']};p.write_text(json.dumps(m,indent=2)+'\\n')
"""
    run('relocate',['python3','-c',rewrite,ROOT,OLD,PREFIX,BASE/'display-recorder-r7-prefix'])
    report=relocate_replay(json.loads((OLD/'installed-report.json').read_text()),replacements)
    report['coherent_source_snapshot']=str(KERNEL/'snapshot.json')
    for name,row in report['files'].items():
        row.update(source=str(KERNEL/name),snapshot=str(KERNEL/name),sha256=sha(KERNEL/name))
        run('install-'+name,['cp','--remove-destination',KERNEL/name,row['installed_path']])
        if name in ('darlingserver','dyld','host-launchd','mldr'):run('mode-'+name,['chmod','755',row['installed_path']])
    manifest=json.loads((KERNEL/'snapshot.json').read_text())
    mappings={**manifest['install_additional_host_files'],**{n:str(ROOT/'overlay'/v) for n,v in manifest['install_additional_overlay_files'].items()}}
    for name,target in mappings.items():
        run('install-'+name,['cp','--remove-destination',KERNEL/name,target])
        report['files'][name]=dict(source=str(KERNEL/name),snapshot=str(KERNEL/name),sha256=sha(KERNEL/name),installed_path=target)
    run('device-owner',['chown','-R','1000:1000',ROOT/'device'])
    (ROOT/'installed-report.json').write_text(json.dumps(report,indent=2)+'\n')
    for name in ('receiving.json','composition.json'):
        data=relocate_replay(json.loads((OLD/name).read_text()),replacements)
        if name=='composition.json':data.update(prior=str(OLD),pins=pins)
        else:data['provider_sha256']=pins['kernel']['sha256']
        (ROOT/name).write_text(json.dumps(data,indent=2)+'\n')
    (ROOT/'server-log-level').write_text('warning\n')
    for name in ('logs','ui-logs'): (ROOT/name).mkdir()

if __name__=='__main__':main()
