#!/usr/bin/env python3
"""Evidence runner restricted to the kernel owner's container.

Records exact commands, streams, exits and timing. No implicit provider install,
restart, mount or observer attachment. Lifecycle operations must be explicit.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

DATA = Path('/mnt/DATA/xsim-linux-cache/native-filesystem-identity-20261029-r1')
CONTAINER = 'xsim-native'


def record(name, command, timeout=120):
    DATA.mkdir(parents=True, exist_ok=True)
    target = DATA / name
    target.mkdir(exist_ok=False)
    start = time.monotonic()
    try:
        p = subprocess.run(command, capture_output=True, timeout=timeout)
        code, stdout, stderr = p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired as error:
        code, stdout, stderr = 124, error.stdout or b'', error.stderr or b''
    (target/'stdout').write_bytes(stdout)
    (target/'stderr').write_bytes(stderr)
    result = dict(command=command, exit_code=code, elapsed_seconds=time.monotonic()-start,
                  stdout_sha256=hashlib.sha256(stdout).hexdigest(),
                  stderr_sha256=hashlib.sha256(stderr).hexdigest())
    (target/'receipt.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('--timeout', type=int, default=120)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command
    if command and command[0] == '--': command = command[1:]
    if not command: parser.error('explicit command required')
    if any(x.startswith('xsim-') and x != CONTAINER for x in command):
        parser.error('another owner container is forbidden')
    return record(args.name, command, args.timeout)

if __name__ == '__main__':
    raise SystemExit(main())


def inner_measure(label="run7", adapter_name="adapter-r5", server_name="server-r3"):
    """Single candidate lifetime; restores all installed bytes in finally."""
    import os
    import shutil
    import sys
    root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root))
    from tools.build_filesystem_identity import BASE,sha,verify_snapshot
    from tools.prepare_native_overlay import prepare
    if not Path('/.dockerenv').exists():raise RuntimeError('owner container required')
    run=DATA/label;run.mkdir()
    def save(name,value):(run/(name+'.json')).write_text(json.dumps(value,indent=2)+'\n')
    def command(name,args,timeout=120):return record(label+'-'+name,args,timeout)
    def live():
        rows=[]
        for p in Path('/proc').iterdir():
            if not p.name.isdigit():continue
            try:
                stat=(p/'stat').read_text();fields=stat[stat.rfind(')')+2:].split()
                comm=(p/'comm').read_text().strip()
                if fields[0]!='Z' and comm in ['darlingserver','mldr','gdb']:
                    rows.append(dict(pid=int(p.name),comm=comm,birth=fields[19],args=(p/'cmdline').read_bytes().replace(b'\0',b' ').decode(),maps=(p/'maps').read_text()))
            except (FileNotFoundError,ProcessLookupError):pass
        return rows
    initial=live();save('initial-live',initial)
    if initial:raise RuntimeError('initial owner lifetime is occupied')
    verify_snapshot(BASE)
    manifest=json.loads((BASE/'snapshot.json').read_text())
    system=Path('/usr/libexec/darling')
    paths={'darlingserver':Path('/usr/bin/darlingserver'),'mldr':system/'usr/libexec/darling/mldr','dyld':system/'usr/lib/dyld','host-launchd':system/'sbin/launchd'}
    for name in ['libsystem_kernel.dylib','libsystem_pthread.dylib','libsystem_platform.dylib','libxsim_kernel.dylib']:paths[name]=system/'usr/lib/system'/name
    overlay=DATA.parent/'ios26-sandbox-v54-r1-overlay'
    paths['libsystem_sim_kernel.dylib']=overlay/'usr/lib/system/libsystem_sim_kernel.dylib'
    paths['libxsim_kernel_sim.dylib']=overlay/'usr/lib/system/libxsim_kernel.dylib'
    before={n:sha(p) for n,p in paths.items()}
    if before!=manifest['production_sha256']:raise RuntimeError('installed composition is not frozen v54')
    save('authenticated-baseline',dict(providers=before,provider_snapshot_sha256=sha(BASE/'snapshot.json'),mountinfo=Path('/proc/self/mountinfo').read_text(),prefix=str(DATA.parent/'native-sandbox-v54-r1-prefix'),prefix_marker=(DATA.parent/'native-sandbox-v54-r1-prefix/.init.pid').read_text(),live=[]))
    adapter=DATA/adapter_name;server=DATA/server_name/'build/server/darlingserver'
    provenance=json.loads((DATA/server_name/'build/build-provenance.json').read_text())
    if sha(server)!=provenance['binary_sha256']:raise RuntimeError('server build receipt mismatch')
    prefix=DATA/'p3'
    if len(str(prefix)+'/var/run/shellspawn.sock')>=104:raise RuntimeError('Darwin socket path exceeds supported width')
    previous=DATA/'candidate-prefix-run2'
    if previous.exists() and not prefix.exists():previous.rename(prefix)
    if not prefix.exists() and command('clone-prefix',['cp','-a','--reflink=always',str(DATA.parent/'native-sandbox-v54-r1-prefix'),str(prefix)]):raise RuntimeError('prefix clone failed')
    marker=prefix/'.init.pid'
    if marker.exists():marker.rename(prefix/('.init.pid.historical-'+label))
    runtime=DATA/('runtime-'+label);runtime.mkdir()
    replacements={paths['darlingserver']:server,paths['libxsim_kernel.dylib']:adapter/'libxsim_kernel.dylib',system/'usr/lib/system/libxsim_kernel_base.dylib':adapter/'libxsim_kernel_base.dylib'}
    backups={}
    mounted=False
    try:
        if command('mount',[str(DATA.parent/'apfs-fuse/build/apfs-fuse'),'-o','ro','/runtime-image.dmg',str(runtime)]):raise RuntimeError('mount failed')
        mounted=True
        rt=runtime/'root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
        save('original-pins',dict(lsd_sha256=sha(rt/'usr/libexec/lsd'),image_sha256=sha('/runtime-image.dmg'),provider_snapshot_sha256=sha(BASE/'snapshot.json'),server_sha256=sha(server),adapter_sha256=sha(adapter/'libxsim_kernel.dylib'),candidate_snapshot_sha256=sha(DATA/'diagnostic-provider/snapshot.json') if (DATA/'diagnostic-provider/snapshot.json').exists() else None))
        prepare(rt,DATA/('overlay-'+label),rt,adapter/'libxsim_kernel_sim.dylib',BASE/'libsystem_sim_kernel.dylib')
        shutil.copyfile(adapter/'libxsim_kernel_base_sim.dylib',DATA/('overlay-'+label)/'usr/lib/system/libxsim_kernel_base.dylib')
        for target,source in replacements.items():
            metadata=target.stat() if target.exists() else None
            backups[target]=(target.read_bytes() if metadata else None,metadata)
            save('backup-'+target.name,dict(path=str(target),sha256=sha(target) if metadata else None,mode=metadata.st_mode if metadata else None,uid=metadata.st_uid if metadata else None,gid=metadata.st_gid if metadata else None,atime_ns=metadata.st_atime_ns if metadata else None,mtime_ns=metadata.st_mtime_ns if metadata else None))
            target.write_bytes(source.read_bytes())
            if target.name=='darlingserver':target.chmod(0o755)
        env=['env','DPREFIX='+str(prefix),'DSERVER_LOG_LEVEL=debug']
        command('candidate-start',env+['timeout','--kill-after=3','8','darling','shell','/usr/bin/id'],18)
        save('candidate-live',live())
        direct_in_server_namespace(label,server_name)
        test_path='/Volumes/SystemRoot'+str(runtime)
        component=command('component',env+['timeout','--kill-after=3','90','darling','shell','/Volumes/SystemRoot'+str(adapter/'identity-probe'),test_path],100)
        save('component-result',dict(exit_code=component,scope='live appended SCM_RIGHTS RPC and mapped fstat; unsupported enumeration'))
        home=DATA/('device-'+label);(home/'tmp').mkdir(parents=True)
        darwin='/Volumes/SystemRoot'+str(DATA/('overlay-'+label))
        variables=['DYLD_ROOT_PATH='+darwin,'IPHONE_SIMULATOR_ROOT='+darwin,'SIMULATOR_ROOT='+darwin,
                   'HOME=/Volumes/SystemRoot'+str(home),'CFFIXED_USER_HOME=/Volumes/SystemRoot'+str(home),'TMPDIR=/Volumes/SystemRoot'+str(home/'tmp')+'/']
        original=command('original-lsd',env+['timeout','--kill-after=5','90','darling','shell','env',*variables,'/Volumes/SystemRoot'+str(rt/'usr/libexec/lsd')],105)
        save('original-result',dict(exit_code=original,selected_url_receiving=False,scope='direct original lsd startup, no qualified selection observer'))
        save('after-original-live',live())
    finally:
        env=['env','DPREFIX='+str(prefix)]
        command('candidate-shutdown',env+['timeout','--kill-after=3','60','darling','shutdown'],70)
        for _ in range(50):
            survivors=live()
            if not survivors:break
            time.sleep(.1)
        save('after-shutdown-live',survivors)
        # If graceful shutdown leaves a process, refuse file replacement until
        # its exact candidate-prefix identity is accounted for by the caller.
        if survivors:raise RuntimeError('candidate lifetime remains live; restoration requires exact owner cleanup')
        for target,(data,metadata) in backups.items():
            if data is None:target.unlink()
            else:
                target.write_bytes(data);os.chmod(target,metadata.st_mode);os.chown(target,metadata.st_uid,metadata.st_gid)
                os.utime(target,ns=(metadata.st_atime_ns,metadata.st_mtime_ns))
        if mounted:command('unmount',['umount',str(runtime)])
        after={n:sha(p) for n,p in paths.items()}
        save('restoration',dict(providers=after,providers_equal=after==before,live=live(),mountinfo=Path('/proc/self/mountinfo').read_text()))
        if before!=after:raise RuntimeError('restoration mismatch')


def restore_failed_measurement(label="run4"):
    """Recover the known candidate after the retained graceful-close refusal."""
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from tools.build_filesystem_identity import BASE,sha
    for p in Path('/proc').iterdir():
        if not p.name.isdigit():continue
        try:
            s=(p/'stat').read_text();state=s[s.rfind(')')+2:].split()[0]
            if state not in ['Z','X'] and (p/'comm').read_text().strip() in ['darlingserver','mldr']:
                raise RuntimeError('owner still has live candidate')
        except (FileNotFoundError,ProcessLookupError):pass
    system=Path('/usr/libexec/darling/usr/lib/system')
    restored={}
    for name,target in [('darlingserver',Path('/usr/bin/darlingserver')),('libxsim_kernel.dylib',system/'libxsim_kernel.dylib')]:
        target.write_bytes((BASE/name).read_bytes());restored[name]=sha(target)
        receipt=DATA/label/('backup-'+target.name+'.json')
        if receipt.exists():
            import os
            m=json.loads(receipt.read_text());os.chmod(target,m['mode']);os.chown(target,m['uid'],m['gid']);os.utime(target,ns=(m['atime_ns'],m['mtime_ns']))
    (system/'libxsim_kernel_base.dylib').unlink(missing_ok=True)
    record('recovery-unmount-'+label,['umount',str(DATA/('runtime-'+label))])
    (DATA/('recovery-'+label+'.json')).write_text(json.dumps(dict(restored=restored,metadata_limitation='initial install timestamps were not serialized before the refused finally; content and existing inode/mode/owner retained'),indent=2)+'\n')


def direct_loader_command(program,overlay,prefix):
    """Loader's documented argv[1]/__mldr_sockpath boundary, no shellspawn."""
    return ['env','__mldr_sockpath='+str(prefix/'.darlingserver.sock'),
            '__mldr_DYLD_ROOT_PATH=/usr/libexec/darling',
            'timeout','--kill-after=3','20','/usr/libexec/darling/usr/libexec/darling/mldr',
            '/usr/libexec/darling/usr/libexec/darling/vchroot',str(prefix),'/usr/bin/env',
            *(['DYLD_ROOT_PATH=/Volumes/SystemRoot'+str(overlay)] if overlay else []),
            '/Volumes/SystemRoot'+str(program)]


def direct_in_server_namespace(label="run5",server_name="server-r3"):
    from tools.build_filesystem_identity import sha
    prefix=DATA/'p3';found=[]
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():continue
        try:
            argv=(proc/'cmdline').read_bytes().split(b'\0')
            if argv[:2]==[b'darlingserver',str(prefix).encode()]:found.append(proc)
        except (FileNotFoundError,ProcessLookupError):pass
    if len(found)!=1:raise RuntimeError('one authenticated candidate server required')
    proc=found[0]
    if sha(proc/'exe')!=sha(DATA/server_name/'build/server/darlingserver'):raise RuntimeError('candidate server mismatch')
    pid=proc.name
    (DATA/(label+'-direct-server-identity.json')).write_text(json.dumps(dict(pid=int(pid),stat=(proc/'stat').read_text(),sha256=sha(proc/'exe'),mountinfo=(proc/'mountinfo').read_text()),indent=2)+'\n')
    command=['nsenter','--target',pid,'--mount','--']
    runtime_mount=DATA/('runtime-'+label)
    record(label+'-direct-component-ns',command+direct_loader_command(DATA/'adapter-r5/identity-probe',None,prefix)+['/Volumes/SystemRoot'+str(runtime_mount)],30)
    runtime=runtime_mount/'root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
    # The preserved authored bridge imports the original runtime at this
    # historical path. Add only an owned alias in this server namespace.
    before=(proc/'mountinfo').read_text()
    if any(line.split()[4]=='/ios-mount' for line in before.splitlines()):
        raise RuntimeError('existing runtime mount is protected')
    if record(label+'-runtime-alias',command+['mount','--bind',str(runtime_mount),'/ios-mount']):
        raise RuntimeError('owned runtime alias failed')
    try:
        (DATA/(label+'-aliased-mountinfo.txt')).write_text((proc/'mountinfo').read_text())
        record(label+'-direct-original-ns',command+direct_loader_command(runtime/'usr/libexec/lsd',DATA/('overlay-'+label),prefix),30)
    finally:
        record(label+'-runtime-alias-reverse',command+['umount','-l','/ios-mount'])


def independent_restoration():
    from tools.build_filesystem_identity import BASE,sha
    system=Path('/usr/libexec/darling');overlay=DATA.parent/'ios26-sandbox-v54-r1-overlay'
    paths={'darlingserver':Path('/usr/bin/darlingserver'),'mldr':system/'usr/libexec/darling/mldr','dyld':system/'usr/lib/dyld','host-launchd':system/'sbin/launchd'}
    for name in ['libsystem_kernel.dylib','libsystem_pthread.dylib','libsystem_platform.dylib','libxsim_kernel.dylib']:paths[name]=system/'usr/lib/system'/name
    paths['libsystem_sim_kernel.dylib']=overlay/'usr/lib/system/libsystem_sim_kernel.dylib'
    paths['libxsim_kernel_sim.dylib']=overlay/'usr/lib/system/libxsim_kernel.dylib'
    before=json.loads((DATA/'run1/authenticated-baseline.json').read_text())
    providers={n:sha(p) for n,p in paths.items()}
    if providers!=before['providers']:raise RuntimeError('provider restoration mismatch')
    live=[];zombies=[]
    for p in Path('/proc').iterdir():
        if not p.name.isdigit():continue
        try:
            stat=(p/'stat').read_text();state=stat[stat.rfind(')')+2:].split()[0]
            comm=(p/'comm').read_text().strip()
            if comm in ['darlingserver','mldr','apfs-fuse','gdb']:
                (zombies if state in ['Z','X'] else live).append(dict(pid=int(p.name),comm=comm,stat=stat))
        except (FileNotFoundError,ProcessLookupError):pass
    if live:raise RuntimeError('owned lifetime remains live')
    mounts=Path('/proc/self/mountinfo').read_text()
    if any(' '+str(DATA)+'/' in line for line in mounts.splitlines()):raise RuntimeError('task mount remains')
    marker=(DATA.parent/'native-sandbox-v54-r1-prefix/.init.pid').read_text()
    if marker!=before['prefix_marker']:raise RuntimeError('accepted prefix marker changed')
    if (system/'usr/lib/system/libxsim_kernel_base.dylib').exists():raise RuntimeError('new installed dependency remains')
    result=dict(passed=True,providers=providers,accepted_prefix_marker_unchanged=True,live=live,zombies=zombies,mountinfo=mounts,metadata_limit='first attempt did not serialize initial timestamps; byte, mode, owner and final round timestamp restoration are independently distinguished')
    (DATA/'independent-restoration.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
