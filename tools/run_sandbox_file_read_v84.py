"""Seal and measure the server-only Sandbox read extension on xsim-native."""
import argparse
import json
from pathlib import Path
import shutil
import tarfile

from tools.build_filesystem_identity import sha, verify_snapshot
from tools import build_sandbox_file_read_probe as probe
from tools import build_sandbox_file_read_v84_server as builder
from tools.observe_native_getcwd import record, DMG_SHA

ROOT=Path(__file__).resolve().parents[1]
CACHE=Path('/mnt/DATA/xsim-linux-cache')
WORK=CACHE/'native-sandbox-file-read-v84'
SNAPSHOT=WORK/'snapshot-r2'
EVIDENCE=ROOT/'.cache/evidence/native-sandbox-file-read-20261102-r3'
OLD_PREFIX=CACHE/'native-stat-family-device-v1-prefix'
PREFIX=CACHE/'nsfr84p'
OVERLAY=CACHE/'ios26-stat-family-device-v1-overlay'
DOCKER=['docker','exec','--user','root','xsim-native']
RUNTIME='/ios-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
READ_PATH='/Volumes/SystemRoot'+RUNTIME+'/System/Library/CoreServices/MobileCoreTypes.bundle/Info.plist'


def save(path,value):path.write_text(json.dumps(value,indent=2)+'\n')


def run(name,command,timeout=180):
    r=record(EVIDENCE,name,command,timeout);r.check_returncode();return r


def server_archive(destination,binary):
    with tarfile.open(destination,'w') as archive:
        member=archive.gettarinfo(str(binary),arcname='usr/bin/darlingserver')
        member.mode=0o755;member.uid=member.gid=0;member.uname=member.gname='root'
        with binary.open('rb') as stream:archive.addfile(member,stream)


def freeze():
    verify_snapshot(builder.BASE)
    SNAPSHOT.mkdir(exist_ok=False)
    build=WORK/'build-work-r3'
    manifest=json.loads((build/'build/build-provenance.json').read_text())
    binary=Path(manifest['binary'])
    if sha(binary)!=manifest['binary_sha256']:raise ValueError('build changed')
    (SNAPSHOT/'production').mkdir();(SNAPSHOT/'rollback').mkdir()
    shutil.copyfile(binary,SNAPSHOT/'production/darlingserver')
    shutil.copyfile(builder.BASE/'darlingserver',SNAPSHOT/'rollback/darlingserver')
    for name,member in [('install-host-provider.tar','production/darlingserver'),
                        ('rollback/install-prior-server.tar','rollback/darlingserver')]:
        server_archive(SNAPSHOT/name,SNAPSHOT/member)
    probe.build(WORK/'probe-build-r2')
    shutil.copytree(WORK/'probe-build-r2',SNAPSHOT/'probes')
    for name in ['inputs.json','protocol-equality.json','build/build-provenance.json']:
        shutil.copyfile(build/name,SNAPSHOT/Path(name).name)
    with tarfile.open(SNAPSHOT/'server-source.tar.gz','w:gz') as archive:
        for name in ['source','wrapper']:archive.add(build/name,arcname=name)
    sources=['native/patches/darlingserver-sandbox-file-read-v84.patch',
             'native/sandbox_file_read_probe.c','tools/build_sandbox_file_read_v84_server.py',
             'tools/build_sandbox_file_read_probe.py','tools/run_sandbox_file_read_v84.py',
             'tests/test_sandbox_file_read.py','tests/sandbox_file_read_fixture.cpp',
             'docs/sandbox-none-backend.md']
    for name in sources:
        target=SNAPSHOT/'source'/name;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/name,target)
    base=json.loads((builder.BASE/'installation-receipt.json').read_text())
    receipt=dict(predecessor_snapshot=str(builder.BASE),predecessor_snapshot_sha256=builder.BASE_PIN,
        host_install_mapping={'production/darlingserver':'/usr/bin/darlingserver'},overlay_install_mapping={},
        changed_roles=['darlingserver'],provider_sha256={'production/darlingserver':sha(binary)},
        unchanged_host_install_mapping={k:v for k,v in base['host_install_mapping'].items() if k!='darlingserver'},
        unchanged_overlay_install_mapping=base['overlay_install_mapping'],
        unchanged_provider_sha256={k:v for k,v in base['provider_sha256'].items() if k!='darlingserver'},
        rollback_server_sha256=sha(builder.BASE/'darlingserver'),runtime_apple_image_sha256=DMG_SHA)
    save(SNAPSHOT/'installation-receipt.json',receipt)
    save(SNAPSHOT/'handoff.json',dict(owner='kernel',receiving_owner='bootstrap',
        kind='server-only delta over current filesystem-identity server; no adapter or RPC ABI change',
        qualification='component only; see evidence report for measured outputs',
        evidence=str(EVIDENCE/'report.md'),receiver_original_replay_required=True,new_prefix_required=True,
        rollback='rollback/install-prior-server.tar; only receiver operates its own server'))
    (SNAPSHOT/'HANDOFF.md').write_text(
        'Verify snapshot.json SHA, all payload hashes and read-only modes before receiving.\n'
        'Only usr/bin/darlingserver changes. Preserve receiving adapters and overlay.\n'
        'Stop your own authenticated server; install install-host-provider.tar; use a new short DPREFIX.\n'
        'Retain original DMG/provider/credential guards. Measure lsd read check, CFBundle and registration.\n'
        'Rollback: stop your candidate and install rollback/install-prior-server.tar.\n'
        'All four Simulator acceptance checks remain pending. Kernel never installs in bootstrap.\n')
    files={str(p.relative_to(SNAPSHOT)):sha(p) for p in sorted(SNAPSHOT.rglob('*')) if p.is_file()}
    save(SNAPSHOT/'snapshot.json',dict(runtime_apple_files_modified=False,files=files))
    for p in SNAPSHOT.rglob('*'):
        p.chmod(0o555 if p.is_dir() or p.name in ['darlingserver','sandbox_file_read_probe_sim'] else 0o444)
    SNAPSHOT.chmod(0o555);verify_snapshot(SNAPSHOT)
    save(EVIDENCE/'snapshot-verify.json',dict(path=str(SNAPSHOT),sha256=sha(SNAPSHOT/'snapshot.json'),files=len(files)))


def unchanged_mappings():
    r=json.loads((SNAPSHOT/'installation-receipt.json').read_text())
    return list(r['unchanged_host_install_mapping'].items())+[
        (n,str(OVERLAY/p)) for n,p in r['unchanged_overlay_install_mapping'].items()]


def check_installed(label,server_sha):
    pairs=[('darlingserver','/usr/bin/darlingserver'),*unchanged_mappings()]
    r=run(label,[*DOCKER,'sha256sum',*[p for _,p in pairs]])
    wanted=json.loads((SNAPSHOT/'installation-receipt.json').read_text())['unchanged_provider_sha256']
    for (name,_),line in zip(pairs,r.stdout.decode().splitlines(),strict=True):
        if line.split()[0]!=(server_sha if name=='darlingserver' else wanted[name]):
            raise ValueError('installed provider mismatch: '+name)


def install_run():
    verify_snapshot(SNAPSHOT)
    if PREFIX.exists():raise ValueError('candidate prefix exists; reuse after investigating')
    receipt=json.loads((SNAPSHOT/'installation-receipt.json').read_text())
    check_installed('entry-installed',receipt['rollback_server_sha256'])
    ps=run('entry-processes',[*DOCKER,'ps','-eo','pid=,stat=,args='])
    owned=[l for l in ps.stdout.decode().splitlines() if 'darlingserver '+str(OLD_PREFIX)+' ' in l and not l.split()[1].startswith('Z')]
    if len(owned)!=1:raise ValueError('expected current owned server')
    run('disk-floor-install',['python3','tools/disk_floor.py'])
    run('stop-prior',[*DOCKER,'env','DPREFIX='+str(OLD_PREFIX),'timeout','30','darling','shutdown'])
    stopped=run('stopped-processes',[*DOCKER,'ps','-eo','pid=,stat=,args='])
    if any('darlingserver ' in l and not l.split()[1].startswith('Z') for l in stopped.stdout.decode().splitlines()):
        raise ValueError('a live server remains')
    run('install-sealed-server',[*DOCKER,'install','-m','755',str(SNAPSHOT/'production/darlingserver'),'/usr/bin/darlingserver'])
    server_sha=receipt['provider_sha256']['production/darlingserver'];check_installed('candidate-installed',server_sha)
    run('disk-floor-start',['python3','tools/disk_floor.py'])
    run('start-candidate',[*DOCKER,'env','DPREFIX='+str(PREFIX),'timeout','--kill-after=3','90','darling','shell','/usr/bin/true'],100)
    measure()


def measure():
    verify_snapshot(SNAPSHOT)
    ps=run('candidate-processes',[*DOCKER,'ps','-eo','pid=,stat=,args='])
    pids=[l.split()[0] for l in ps.stdout.decode().splitlines() if 'darlingserver '+str(PREFIX)+' ' in l and not l.split()[1].startswith('Z')]
    if len(pids)!=1:raise ValueError('expected one candidate server')
    run('candidate-server-identity',[*DOCKER,'sh','-c','cat /proc/'+pids[0]+'/stat; sha256sum /proc/'+pids[0]+'/exe'])
    run('original-library-pins',[*DOCKER,'nsenter','-t',pids[0],'-m','sha256sum',
        RUNTIME+'/usr/lib/system/libsystem_sandbox.dylib',RUNTIME+'/usr/lib/system/libsystem_c.dylib'])
    data=WORK/'data';(data/'tmp').mkdir(parents=True,exist_ok=True)
    guest='/Volumes/SystemRoot'+str(OVERLAY);home='/Volumes/SystemRoot'+str(data)
    env=[n+'='+guest for n in ['DYLD_ROOT_PATH','IPHONE_SIMULATOR_ROOT','SIMULATOR_ROOT']]
    env += [n+'='+home for n in ['HOME','CFFIXED_USER_HOME','SIMULATOR_SHARED_RESOURCES_DIRECTORY','IPHONE_SHARED_RESOURCES_DIRECTORY']]
    env += ['TMPDIR='+home+'/tmp/']
    run('disk-floor-probe',['python3','tools/disk_floor.py'])
    run('live-probe',[*DOCKER,'env','DPREFIX='+str(PREFIX),'timeout','--kill-after=5','240','darling','shell','env',
        *env,'/Volumes/SystemRoot'+str(SNAPSHOT/'probes/sandbox_file_read_probe_sim'),'main',READ_PATH],250)
    receipt=json.loads((SNAPSHOT/'installation-receipt.json').read_text())
    server_sha=receipt['provider_sha256']['production/darlingserver']
    check_installed('closing-installed',server_sha)
    run('closing-processes',[*DOCKER,'ps','-eo','pid=,stat=,args='])
    save(EVIDENCE/'runtime-pins.json',dict(dmg_sha256=DMG_SHA,snapshot_sha256=sha(SNAPSHOT/'snapshot.json'),
        server_sha256=server_sha,prefix=str(PREFIX),overlay=str(OVERLAY)))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--freeze',action='store_true');p.add_argument('--install-run',action='store_true')
    a=p.parse_args()
    if a.freeze:freeze()
    if a.install_run:install_run()
