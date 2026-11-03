"""Kernel-owned writable-store preflight and atomic-swap component receipts."""
import argparse
import json
from pathlib import Path
import re
import shutil
import struct

from tools import build_store_replace_v87 as builder
from tools.build_filesystem_identity import ROOT, sha, verify_snapshot
from tools.observe_native_getcwd import record, DMG_SHA
from tools.memory_entry_store_reply import build as build_probe
from tools.run_memory_entry_copy_v85 import archive

CACHE=Path('/mnt/DATA/xsim-linux-cache')
WORK=builder.WORK
EVIDENCE=ROOT/'.cache/evidence/native-store-replace-getattrlist-20261103-r6'
PREFIX=CACHE/'nsr87p'
OVERLAY=CACHE/'ios26-store-replace-v87-overlay'
OLD_PREFIX=CACHE/'ncb86p'
OLD_OVERLAY=CACHE/'ios26-catalog-bulk-v86-overlay'
DOCKER=['docker','exec','--user','root','xsim-native']
ATTRS=[0xd7dfde0d,0,5,0x3601,0x350]


def save(path,value):path.write_text(json.dumps(value,indent=2)+'\n')


def decode(data,packed=False):
    if len(data)<24:raise ValueError('short record')
    length,*actual=struct.unpack_from('<6I',data)
    if length>len(data) or length<24:raise ValueError('invalid full size')
    if any(g&~wanted for g,wanted in zip(actual,ATTRS)):raise ValueError('unrequested valid attribute')
    if actual[1] or actual[2] or not actual[0]&0x80000000:raise ValueError('invalid regular-file groups')
    masks=ATTRS if packed else actual
    widths=[[(1,8),(4,8),(8,4),(0x200,16),(0x400,16),(0x800,16),(0x1000,16),
             (0x4000,32),(0x8000,4),(0x10000,4),(0x20000,4),(0x40000,4),
             (0x80000,4),(0x100000,4),(0x400000,8),(0x800000,16),(0x1000000,16),
             (0x2000000,8),(0x4000000,8),(0x10000000,16),(0x40000000,4)],
            [],[],[(1,4),(0x200,8),(0x400,8),(0x1000,8),(0x2000,8)],
            [(0x10,8),(0x40,4),(0x100,8),(0x200,8)]]
    fields={};cursor=24
    for group,table in enumerate(widths):
        for bit,width in table:
            if not masks[group]&bit:continue
            if cursor+width>length:raise ValueError('field outside record')
            value=data[cursor:cursor+width]
            if bit==1 and group==0:
                delta,n=struct.unpack('<iI',value);start=cursor+delta
                if delta<8 or not n or start+n>length or data[start+n-1]:raise ValueError('invalid name reference')
                fields['name']=data[start:start+n-1].decode()
            elif group==0 and bit in (0x200,0x400,0x800,0x1000,0x10000000):
                fields[f'{group}:{bit:x}']=list(struct.unpack('<qq',value))
            else:fields[f'{group}:{bit:x}']=int.from_bytes(value,'little')
            cursor+=width
    return dict(length=length,returned=actual,fields=fields,record_hex=data[:length].hex())


def parse(text):
    rows=re.findall(r'^PREFLIGHT result=(-?\d+) errno=(\d+) capacity=1310 options=0x25 record=([0-9a-f]+)$',text,re.M)
    if len(rows)!=1 or rows[0][:2]!=('0','0'):raise ValueError('preflight did not succeed once')
    data=bytes.fromhex(rows[0][2])
    if len(data)!=1310:raise ValueError('missing output bytes')
    result=decode(data)
    if data[result['length']:]!=b'\xa5'*(1310-result['length']):raise ValueError('copyout overrun')
    rows=re.findall(r'^SWAP result=(-?\d+) errno=(\d+) before=(\d+),(\d+) after=(\d+),(\d+) pass=(\d+)$',text,re.M)
    if len(rows)!=1:raise ValueError('missing swap result')
    rc,error,a,b,c,d,passed=map(int,rows[0])
    if rc or error or not a or a==b or (a,b)!=(d,c) or passed!=1:raise ValueError('inodes did not swap')
    if text.count('SUMMARY component_only=1 cleanup=0 pass=1')!=1:raise ValueError('component cleanup failed')
    return dict(component_pass=True,getattrlist=result,swap=dict(before=[a,b],after=[c,d],result=rc))


def freeze(name,final=False):
    target=WORK/name
    if target.exists():raise ValueError('snapshot exists')
    if sha(builder.BASE/'snapshot.json')!=builder.PIN:raise ValueError('v86 changed')
    verify_snapshot(builder.BASE);shutil.copytree(builder.BASE,target)
    for p in [target,*target.rglob('*')]:p.chmod(0o755 if p.is_dir() else 0o644)
    receipt=json.loads((target/'installation-receipt.json').read_text())
    changed=json.loads((WORK/'adapter-build/store-build.json').read_text())['changed_roles']
    rollback=target/'rollback-v86';rollback.mkdir()
    for role in changed:
        shutil.copyfile(builder.BASE/role,rollback/role);shutil.copyfile(WORK/'adapter-build'/role,target/role)
    host=receipt['host_install_mapping'];overlay=receipt['overlay_install_mapping']
    for directory in [target,rollback]:
        archive(directory/'install-host-provider.tar',[(directory/role,host[role].lstrip('/')) for role in changed if role in host])
        archive(directory/'install-overlay-provider.tar',[(directory/role,overlay[role]) for role in changed if role in overlay])
    receipt.update(predecessor_snapshot=str(builder.BASE),predecessor_snapshot_sha256=builder.PIN,
        changed_roles=changed,prior_provider_sha256=receipt['provider_sha256'],
        provider_sha256={role:sha(target/role) for role in host.keys()|overlay.keys()},
        original_apple_image_sha256=DMG_SHA,
        receiving_requires='Verify manifest and installed roles; measure original lsd replacement independently.')
    save(target/'installation-receipt.json',receipt)
    shutil.copytree(WORK/'adapter-build',target/'store-build')
    for name in ['native/filesystem.c','native/filesystem_enumeration_bridge.c','native/store_replace_probe.c',
                 'tools/build_store_replace_v87.py','tools/store_replace_getattrlist.py',
                 'tests/test_store_replace_getattrlist.py','tests/store_replace_fixture.c',
                 'tests/test_fullpath_extended.py']:
        dest=target/'store-source'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dest)
    if final:
        results=sorted(EVIDENCE.glob('attempt[1-3]/result.json'))
        if len(results)!=1:raise ValueError('expected one successful measured component')
        result=json.loads(results[0].read_text())
        if not result['component_pass']:raise ValueError('no measured component pass')
        save(target/'store-component-result.json',result)
        shutil.copytree(WORK/'probe-build',target/'store-probe-build')
    save(target/'handoff.json',dict(owner='kernel',model='OpenAI gpt-6.1-sol',component_qualified=final,
        original_lsd_replay=False,installed_into_other_owners=False,evidence=str(EVIDENCE/'report.md'),
        scope='CSI writable regular-file preflight and syscall488 atomic rename exchange; no original persistence claim'))
    save(target/'snapshot.json',dict(runtime_apple_files_modified=False,kind='writable store replacement component',
        predecessor_snapshot_sha256=builder.PIN,
        files={str(p.relative_to(target)):sha(p) for p in sorted(target.rglob('*')) if p.is_file() and p!=target/'snapshot.json'}))
    for p in sorted(target.rglob('*'),reverse=True):p.chmod(0o555 if p.is_dir() else 0o444)
    target.chmod(0o555);verify_snapshot(target)
    return dict(snapshot=str(target.resolve()),sha256=sha(target/'snapshot.json'))


def installed(output,label,snapshot,overlay):
    receipt=json.loads((snapshot/'installation-receipt.json').read_text())
    paths={**receipt['host_install_mapping'],**{n:str(overlay/p) for n,p in receipt['overlay_install_mapping'].items()}}
    r=record(output,label,DOCKER+['sha256sum',*paths.values()]);r.check_returncode()
    if len(r.stdout.decode().splitlines())!=len(paths):raise ValueError('missing provider hashes')
    for role,line in zip(paths,r.stdout.decode().splitlines()):
        if line.split()[0]!=receipt['provider_sha256'][role]:raise ValueError('installed role differs: '+role)


def install():
    candidate=WORK/'candidate';verify_snapshot(candidate)
    receipt=json.loads((candidate/'installation-receipt.json').read_text())
    if PREFIX.exists() or OVERLAY.exists():raise ValueError('candidate already exists')
    out=EVIDENCE/'receiving';out.mkdir()
    def run(name,cmd,timeout=180):
        r=record(out,name,cmd,timeout);r.check_returncode();return r
    installed(out,'v86-hashes',builder.BASE,OLD_OVERLAY)
    run('disk-floor',['python3',ROOT/'tools/disk_floor.py'])
    run('stop-prior',DOCKER+['env','DPREFIX='+str(OLD_PREFIX),'timeout','30','darling','shutdown'])
    shutil.copytree(OLD_OVERLAY,OVERLAY,symlinks=True)
    for role in receipt['changed_roles']:
        path=receipt['host_install_mapping'].get(role) or str(OVERLAY/receipt['overlay_install_mapping'][role])
        run('install-'+role,DOCKER+['install','-m','755',candidate/role,path])
    installed(out,'v87-hashes',candidate,OVERLAY)
    run('disk-floor-start',['python3',ROOT/'tools/disk_floor.py'])
    run('start',DOCKER+['env','DPREFIX='+str(PREFIX),'timeout','--kill-after=5','90','darling','shell','/usr/bin/true'],100)


def measure(attempt='attempt1'):
    if attempt not in ('attempt1','attempt2','attempt3'):raise ValueError('at most three attempts')
    output=EVIDENCE/attempt;output.mkdir()
    candidate=WORK/'candidate';verify_snapshot(candidate)
    save(output/'intent.json',dict(container='xsim-native',prefix=str(PREFIX),overlay=str(OVERLAY),
        snapshot_sha256=sha(candidate/'snapshot.json'),dmg_sha256=DMG_SHA,component_only=True,
        controller_sha256=sha(Path(__file__)),probe_sha256=sha(WORK/'probe-build/memory_entry_store_reply_probe_sim')))
    def run(name,cmd,timeout=180):
        r=record(output,name,cmd,timeout);r.check_returncode();return r
    r=run('original-dmg',DOCKER+['sha256sum','/runtime-image.dmg'])
    if r.stdout.decode().split()[0]!=DMG_SHA:raise ValueError('DMG differs')
    installed(output,'installed-hashes',candidate,OVERLAY)
    data=PREFIX/'private/var/xsim-store-replace-component'
    run('create-data-directory',DOCKER+['mkdir',str(data)])
    run('disk-floor',['python3',ROOT/'tools/disk_floor.py'])
    guest='/Volumes/SystemRoot'+str(OVERLAY)
    r=record(output,'live',DOCKER+['env','DPREFIX='+str(PREFIX),'timeout','--kill-after=5','180','darling','shell','env',
        *[n+'='+guest for n in ['DYLD_ROOT_PATH','IPHONE_SIMULATOR_ROOT','SIMULATOR_ROOT']],
        '/Volumes/SystemRoot'+str(WORK/'probe-build/memory_entry_store_reply_probe_sim'),
        '/private/var/xsim-store-replace-component'],190)
    r.check_returncode();result=parse(r.stdout.decode());save(output/'result.json',result)
    run('remove-empty-data-directory',DOCKER+['rmdir',str(data)])
    run('processes-after',DOCKER+['ps','-eo','pid=,stat=,args='])
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['record','build-probe','candidate','install','measure','freeze'])
    p.add_argument('name',nargs='?');p.add_argument('--timeout',type=int,default=180)
    p.add_argument('command',nargs=argparse.REMAINDER);a=p.parse_args()
    EVIDENCE.mkdir(parents=True,exist_ok=True)
    if a.action=='build-probe':print(build_probe(WORK/'probe-build',ROOT/'native/store_replace_probe.c'));return 0
    if a.action=='candidate':print(json.dumps(freeze('candidate')));return 0
    if a.action=='freeze':print(json.dumps(freeze('snapshot',True)));return 0
    if a.action=='install':install();return 0
    if a.action=='measure':print(json.dumps(measure(a.name or 'attempt1')));return 0
    command=a.command[1:] if a.command and a.command[0]=='--' else a.command
    if not command:p.error('explicit command required')
    return record(EVIDENCE,a.name,command,a.timeout).returncode


if __name__=='__main__':raise SystemExit(main())
