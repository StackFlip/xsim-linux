"""Kernel-owned catalog bulk component builds, measurements and receipts."""
import argparse
import json
import os
from pathlib import Path
import shutil

from tools.observe_native_getcwd import record, DMG_SHA
from tools.build_filesystem_identity import sha, verify_snapshot
from tools import build_catalog_bulk_v86 as builder
from tools.memory_entry_store_reply import build as build_probe, RUNTIME
from tools.run_memory_entry_copy_v85 import archive

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / '.cache/evidence/native-catalog-getattrlistbulk-20261103-r5'
CACHE = Path('/mnt/DATA/xsim-linux-cache')
WORK = CACHE/'native-catalog-bulk-v86'
PREFIX = CACHE/'ncb86p'
OVERLAY = CACHE/'ios26-catalog-bulk-v86-overlay'
OLD_PREFIX = CACHE/'nme85r2p'
OLD_OVERLAY = CACHE/'ios26-memory-entry-copy-v85-r2-overlay'
DOCKER = ['docker','exec','--user','root','xsim-native']
DIRECTORIES = ['System/Library/CoreServices','Applications']
HOST_RUNTIME = CACHE/'host-runtime-mount'/RUNTIME.removeprefix('/ios-mount/')


def save(path, value): path.write_text(json.dumps(value,indent=2)+'\n')


def compare(text, root=HOST_RUNTIME):
    """Compare complete EOF-terminated records with independent read-only stat."""
    events = [json.loads(line) for line in text.splitlines() if line.startswith('{')]
    summaries = [e for e in events if e['kind']=='summary']
    if len(summaries)!=len(DIRECTORIES): raise ValueError('incomplete directory summaries')
    results = []
    for relative, summary in zip(DIRECTORIES,summaries):
        if not summary['path'].endswith('/'+relative): raise ValueError('wrong runtime directory')
        if summary['status'] or summary['errors'] or not summary['eof']: raise ValueError('scan error or missing EOF')
        rows = [e for e in events if e['kind']=='record' and e['path']==summary['path']]
        names = [e['name'] for e in rows]; directory = root/relative
        actual = sorted(os.listdir(directory))
        if len(rows)!=summary['records'] or len(set(names))!=len(names) or sorted(names)!=actual:
            raise ValueError('record/listing mismatch')
        listing = []
        for row in rows:
            st = os.stat(directory/row['name'],follow_symlinks=False)
            mode = st.st_mode&0o170000
            kind = {0o100000:1,0o040000:2,0o060000:3,0o020000:4,0o120000:5,0o140000:6,0o010000:7}[mode]
            if row['returned'] != [0x80000009,0,6 if kind==2 else 0,0,0] or row['type']!=kind or row['error'] or row['stat_errno']:
                raise ValueError('invalid returned attributes or record error')
            if row['stat_fileid']!=st.st_ino or row['stat_mode']!=st.st_mode or row['stat_mtime']!=[st.st_mtime_ns//10**9,st.st_mtime_ns%10**9]:
                raise ValueError('runtime inode/type/mtime differs')
            children = len(os.listdir(directory/row['name'])) if kind==2 else None
            if kind==2 and (row['children']!=children or row['mount']!=0): raise ValueError('directory metadata differs')
            listing.append(dict(name=row['name'],inode=st.st_ino,host_dev=st.st_dev,mode=st.st_mode,mtime_ns=st.st_mtime_ns,children=children))
        results.append(dict(path=relative,records=len(rows),host_entries=len(actual),batches=summary['batches'],listing=listing))
    if any(e['kind'] not in ('record','summary') for e in events): raise ValueError('unexpected probe error')
    return dict(component_pass=True,directories=results)


def freeze(name, final=False):
    target=WORK/name
    if target.exists(): raise ValueError('snapshot already exists')
    if sha(builder.BASE/'snapshot.json')!=builder.PIN: raise ValueError('v85 pin differs')
    verify_snapshot(builder.BASE)
    shutil.copytree(builder.BASE,target)
    for p in [target,*target.rglob('*')]: p.chmod(0o755 if p.is_dir() else 0o644)
    receipt=json.loads((target/'installation-receipt.json').read_text())
    changed=['libxsim_kernel.dylib','libxsim_kernel_sim.dylib']
    for role in changed: shutil.copyfile(WORK/'adapter-build'/role,target/role)
    rollback=target/'rollback-v85';rollback.mkdir()
    for role in changed: shutil.copyfile(builder.BASE/role,rollback/role)
    host=receipt['host_install_mapping'];overlay=receipt['overlay_install_mapping']
    archive(target/'install-host-provider.tar',[(target/changed[0],host[changed[0]].lstrip('/'))])
    archive(target/'install-overlay-provider.tar',[(target/changed[1],overlay[changed[1]])])
    archive(rollback/'install-host-provider.tar',[(rollback/changed[0],host[changed[0]].lstrip('/'))])
    archive(rollback/'install-overlay-provider.tar',[(rollback/changed[1],overlay[changed[1]])])
    receipt.update(predecessor_snapshot=str(builder.BASE),predecessor_snapshot_sha256=builder.PIN,
        changed_roles=changed,prior_provider_sha256=receipt['provider_sha256'],
        provider_sha256={role:sha(target/role) for role in host.keys()|overlay.keys()},
        original_apple_image_sha256=DMG_SHA,
        receiving_requires='Verify immutable manifest and all installed roles; component only, original catalog scan remains unmeasured.')
    save(target/'installation-receipt.json',receipt)
    shutil.copytree(WORK/'adapter-build',target/'catalog-build')
    for name in ['native/filesystem.c','native/filesystem_enumeration_bridge.c','native/catalog_bulk_probe.c',
        'tools/catalog_getattrlistbulk.py','tools/build_catalog_bulk_v86.py','tests/test_device_identity.py',
        'tests/test_catalog_getattrlistbulk.py','tests/catalog_bulk_fixture.c']:
        dest=target/'catalog-source'/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dest)
    if final:
        result=json.loads((EVIDENCE/'attempt1/result.json').read_text())
        if not result['component_pass']: raise ValueError('no measured component pass')
        save(target/'catalog-component-result.json',result)
        shutil.copytree(WORK/'probe-build',target/'catalog-probe-build')
    save(target/'handoff.json',dict(owner='kernel',model='OpenAI gpt-6.1-sol',component_qualified=final,
        original_lsd_replay=False,installed_into_other_owners=False,evidence=str(EVIDENCE/'report.md'),
        scope='InstalledContentLibrary common0xa0000009/dir6/options0 bulk component; ordinary app catalog still unmeasured'))
    save(target/'snapshot.json',dict(runtime_apple_files_modified=False,kind='catalog bulk component',
        predecessor_snapshot_sha256=builder.PIN,
        files={str(p.relative_to(target)):sha(p) for p in sorted(target.rglob('*')) if p.is_file() and p!=target/'snapshot.json'}))
    for p in sorted(target.rglob('*'),reverse=True): p.chmod(0o555 if p.is_dir() else 0o444)
    target.chmod(0o555);verify_snapshot(target)
    return dict(snapshot=str(target.resolve()),sha256=sha(target/'snapshot.json'))


def install(resume=False):
    candidate=WORK/'candidate';verify_snapshot(candidate)
    receipt=json.loads((candidate/'installation-receipt.json').read_text())
    if PREFIX.exists() or (OVERLAY.exists()!=resume): raise ValueError('unexpected candidate prefix or overlay')
    out=EVIDENCE/('receiving-r2' if resume else 'receiving');out.mkdir()
    def run(name,command,timeout=180):
        r=record(out,name,command,timeout);r.check_returncode();return r
    paths={**receipt['host_install_mapping'],**{n:str(OLD_OVERLAY/p) for n,p in receipt['overlay_install_mapping'].items()}}
    r=run('prior-hashes',DOCKER+['sha256sum',*paths.values()])
    for role,line in zip(paths,r.stdout.decode().splitlines()):
        if line.split()[0]!=receipt['prior_provider_sha256'][role]: raise ValueError('prior role differs: '+role)
    run('disk-floor',['python3',ROOT/'tools/disk_floor.py'])
    if resume:
        if json.loads((EVIDENCE/'receiving/stop-prior.json').read_text())['exit_code']!=0:
            raise ValueError('prior owner stop is unverified')
        r=run('cloned-overlay-hashes',DOCKER+['sha256sum',*[str(OVERLAY/p) for p in receipt['overlay_install_mapping'].values()]])
        for role,line in zip(receipt['overlay_install_mapping'],r.stdout.decode().splitlines()):
            if line.split()[0]!=receipt['prior_provider_sha256'][role]: raise ValueError('cloned overlay changed')
    else:
        run('stop-prior',DOCKER+['env','DPREFIX='+str(OLD_PREFIX),'timeout','30','darling','shutdown'])
        shutil.copytree(OLD_OVERLAY,OVERLAY,symlinks=True)
    for role in receipt['changed_roles']:
        dest=receipt['host_install_mapping'].get(role) or str(OVERLAY/receipt['overlay_install_mapping'][role])
        run('install-'+role,DOCKER+['install','-m','755',candidate/role,dest])
    run('disk-floor-start',['python3',ROOT/'tools/disk_floor.py'])
    run('start',DOCKER+['env','DPREFIX='+str(PREFIX),'timeout','--kill-after=5','90','darling','shell','/usr/bin/true'],100)


def measure():
    output=EVIDENCE/'attempt1';output.mkdir()
    candidate=WORK/'candidate';verify_snapshot(candidate)
    save(output/'intent.json',dict(container='xsim-native',prefix=str(PREFIX),overlay=str(OVERLAY),
        snapshot_sha256=sha(candidate/'snapshot.json'),dmg_sha256=DMG_SHA,component_only=True))
    def run(name,command,timeout=180):
        r=record(output,name,command,timeout);r.check_returncode();return r
    # The bound input itself is freshly hashed, not just a remembered path.
    r=run('original-dmg',DOCKER+['sha256sum','/runtime-image.dmg'])
    if r.stdout.decode().split()[0]!=DMG_SHA: raise ValueError('original DMG differs')
    receipt=json.loads((candidate/'installation-receipt.json').read_text())
    paths={**receipt['host_install_mapping'],**{n:str(OVERLAY/p) for n,p in receipt['overlay_install_mapping'].items()}}
    r=run('installed-hashes',DOCKER+['sha256sum',*paths.values()])
    for role,line in zip(paths,r.stdout.decode().splitlines()):
        if line.split()[0]!=receipt['provider_sha256'][role]: raise ValueError('installed role differs: '+role)
    run('original-scanner-hash',DOCKER+['sha256sum',RUNTIME+'/System/Library/PrivateFrameworks/InstalledContentLibrary.framework/InstalledContentLibrary'])
    run('disk-floor',['python3',ROOT/'tools/disk_floor.py'])
    guest='/Volumes/SystemRoot'+str(OVERLAY)
    result=run('live',DOCKER+['env','DPREFIX='+str(PREFIX),'timeout','--kill-after=5','240','darling','shell','env',
        *[n+'='+guest for n in ['DYLD_ROOT_PATH','IPHONE_SIMULATOR_ROOT','SIMULATOR_ROOT']],
        '/Volumes/SystemRoot'+str((WORK/'probe-build/memory_entry_store_reply_probe_sim').resolve()),
        *['/Volumes/SystemRoot'+RUNTIME+'/'+p for p in DIRECTORIES]],250)
    measured=compare(result.stdout.decode());save(output/'result.json',measured)
    run('processes-after',DOCKER+['ps','-eo','pid=,stat=,args='])
    return measured


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['record','build-probe','candidate','install','install-resume','measure','freeze'])
    parser.add_argument('name',nargs='?')
    parser.add_argument('--timeout', type=int, default=120)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    if args.action=='build-probe': print(build_probe(WORK/'probe-build',ROOT/'native/catalog_bulk_probe.c'));return 0
    if args.action=='candidate': print(json.dumps(freeze('candidate')));return 0
    if args.action=='freeze': print(json.dumps(freeze('snapshot',True)));return 0
    if args.action=='install': install();return 0
    if args.action=='install-resume': install(True);return 0
    if args.action=='measure': print(json.dumps(measure()));return 0
    command = args.command
    if command and command[0] == '--': command = command[1:]
    if not command: parser.error('explicit command required')
    return record(EVIDENCE, args.name, command, args.timeout).returncode


if __name__ == '__main__':
    raise SystemExit(main())
