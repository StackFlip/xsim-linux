"""Build, seal and measure kernel-owned access_extended; at most three attempts."""
import argparse
import json
from pathlib import Path
import shutil
from tools import build_access_extended_v88 as b
from tools.build_filesystem_identity import ROOT,sha,verify_snapshot
from tools.observe_native_getcwd import record,DMG_SHA
from tools.memory_entry_store_reply import build as probe_build
from tools.run_memory_entry_copy_v85 import archive
from tools.store_replace_getattrlist import installed
WORK=b.WORK
EVIDENCE=ROOT/'.cache/evidence/native-access-extended-20261103-r7'
PREFIX=Path('/mnt/DATA/xsim-linux-cache/nax88p')
OVERLAY=Path('/mnt/DATA/xsim-linux-cache/ios26-access-extended-v88-overlay')
OLD_PREFIX=Path('/mnt/DATA/xsim-linux-cache/nsr87p')
OLD_OVERLAY=Path('/mnt/DATA/xsim-linux-cache/ios26-store-replace-v87-overlay')
DOCKER=['docker','exec','--user','root','xsim-native']
CHANGED=['libsystem_kernel.dylib','libxsim_kernel.dylib','libxsim_kernel_sim.dylib']
def save(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
def parse(text):
    lines=text.splitlines()
    access=[l for l in lines if l.startswith('ACCESS ')]
    if len(access)!=1 or not access[0].endswith('rc=0 errno=0 result=0'):raise ValueError('access failed')
    for expected in ['MALFORMED rc=-1 errno=22 result=99','MISSING rc=0 errno=0 result=2',
                     'SUMMARY component_only=1 pass=1 original_bytes_captured=0']:
        if lines.count(expected)!=1:raise ValueError('missing result: '+expected)
    return dict(component_pass=True,descriptor_count=1,offset=16,flags=1024,request_size=1040,
        original_bytes_captured=False,results=[0],malformed_errno=22,missing_results=[2],stdout=text)
def freeze(name):
    target=WORK/name
    if sha(b.BASE/'snapshot.json')!=b.PIN:raise ValueError('predecessor changed')
    verify_snapshot(b.BASE);shutil.copytree(b.BASE,target)
    for p in [target,*target.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    receipt=json.loads((target/'installation-receipt.json').read_text())
    rollback=target/'rollback-v87';rollback.mkdir()
    for role in CHANGED:
        shutil.copyfile(b.BASE/role,rollback/role);shutil.copyfile(WORK/'adapter-build'/role,target/role)
    host=receipt['host_install_mapping'];overlay=receipt['overlay_install_mapping']
    for folder in (target,rollback):
        archive(folder/'install-host-provider.tar',[(folder/r,host[r].lstrip('/')) for r in CHANGED if r in host])
        archive(folder/'install-overlay-provider.tar',[(folder/r,overlay[r]) for r in CHANGED if r in overlay])
    receipt.update(predecessor_snapshot=str(b.BASE),predecessor_snapshot_sha256=b.PIN,changed_roles=CHANGED,
        provider_sha256={r:sha(target/r) for r in host.keys()|overlay.keys()},original_apple_image_sha256=DMG_SHA)
    save(target/'installation-receipt.json',receipt)
    shutil.copytree(WORK/'adapter-build',target/'access-build')
    for source in ['native/filesystem.c','native/access_extended.h','native/access_extended_probe.c',
        'tools/build_store_replace_v87.py','tools/build_access_extended_v88.py','tools/access_extended_v88.py',
        'tests/access_extended_fixture.c','tests/test_access_extended.py']:
        p=target/'access-source'/source;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/source,p)
    for source in EVIDENCE.glob('attempt*/result.json'):
        shutil.copyfile(source,target/('access-'+source.parent.name+'-result.json'))
    save(target/'access-handoff.json',dict(original_bytes_captured=False,original_replay=False,
        xnu_uid_argument_ignored=True,static_shape='one offset16 WRITE_OK destination URL descriptor plus1024 path bytes',
        unsupported_rights='ENOTSUP per entry; deletion/metadata/append/ownership not approximated',
        receiving_next='Retain original entries/results and measure actual lsd store replacement on v88'))
    save(target/'snapshot.json',dict(kind='access_extended component',runtime_apple_files_modified=False,
        predecessor_snapshot_sha256=b.PIN,files={str(p.relative_to(target)):sha(p) for p in sorted(target.rglob('*')) if p.is_file() and p!=target/'snapshot.json'}))
    for p in sorted(target.rglob('*'),reverse=True):p.chmod(0o555 if p.is_dir() else 0o444)
    target.chmod(0o555);verify_snapshot(target)
    return dict(path=str(target),sha256=sha(target/'snapshot.json'))
def install():
    out=EVIDENCE/'receiving';out.mkdir()
    candidate=WORK/'candidate';verify_snapshot(candidate)
    if PREFIX.exists() or OVERLAY.exists():raise ValueError('prefix already exists')
    def run(n,c):record(out,n,c).check_returncode()
    installed(out,'prior',b.BASE,OLD_OVERLAY)
    run('disk-floor',['python3',ROOT/'tools/disk_floor.py'])
    run('stop-prior',DOCKER+['env','DPREFIX='+str(OLD_PREFIX),'timeout','30','darling','shutdown'])
    shutil.copytree(OLD_OVERLAY,OVERLAY,symlinks=True)
    receipt=json.loads((candidate/'installation-receipt.json').read_text())
    for role in CHANGED:
        dest=receipt['host_install_mapping'].get(role) or str(OVERLAY/receipt['overlay_install_mapping'][role])
        run('install-'+role,DOCKER+['install','-m','755',candidate/role,dest])
    installed(out,'candidate',candidate,OVERLAY)
    run('disk-floor-start',['python3',ROOT/'tools/disk_floor.py'])
    run('start',DOCKER+['env','DPREFIX='+str(PREFIX),'timeout','90','darling','shell','/usr/bin/true'])
def measure(attempt):
    if attempt not in ('attempt1','attempt2','attempt3'):raise ValueError('three attempts maximum')
    out=EVIDENCE/attempt;out.mkdir()
    candidate=WORK/'candidate';verify_snapshot(candidate)
    save(out/'intent.json',dict(container='xsim-native',prefix=str(PREFIX),overlay=str(OVERLAY),dmg_sha256=DMG_SHA,
        snapshot_sha256=sha(candidate/'snapshot.json'),controller_sha256=sha(Path(__file__)),original_bytes_captured=False))
    def run(n,c):
        r=record(out,n,c);r.check_returncode();return r
    installed(out,'providers',candidate,OVERLAY)
    r=run('dmg',DOCKER+['sha256sum','/runtime-image.dmg'])
    if r.stdout.decode().split()[0]!=DMG_SHA:raise ValueError('DMG changed')
    data=PREFIX/'private/var/access-extended-component'
    run('mkdir',DOCKER+['mkdir','-p',str(data)])
    run('disk-floor',['python3',ROOT/'tools/disk_floor.py'])
    guest='/Volumes/SystemRoot'+str(OVERLAY)
    r=run('live',DOCKER+['env','DPREFIX='+str(PREFIX),'timeout','150','darling','shell','env',
        *[n+'='+guest for n in ['DYLD_ROOT_PATH','IPHONE_SIMULATOR_ROOT','SIMULATOR_ROOT']],
        '/Volumes/SystemRoot'+str(WORK/'probe-build/memory_entry_store_reply_probe_sim'),'/private/var/access-extended-component'])
    result=parse(r.stdout.decode());save(out/'result.json',result)
    run('rmdir',DOCKER+['rmdir',str(data)])
    run('processes-after',DOCKER+['ps','-eo','pid=,stat=,args='])
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['candidate','install','measure','freeze','build-probe']);p.add_argument('attempt',nargs='?',default='attempt1');a=p.parse_args()
    EVIDENCE.mkdir(exist_ok=True,parents=True)
    if a.action=='build-probe':print(probe_build(WORK/'probe-build',ROOT/'native/access_extended_probe.c'))
    elif a.action=='candidate':print(json.dumps(freeze('candidate')))
    elif a.action=='freeze':print(json.dumps(freeze('snapshot')))
    elif a.action=='install':install()
    else:print(json.dumps(measure(a.attempt)))
if __name__=='__main__':main()
