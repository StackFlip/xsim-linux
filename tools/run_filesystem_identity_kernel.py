#!/usr/bin/env python3
"""Evidence runner restricted to the kernel owner's container.

Records exact commands, streams, exits and timing. No implicit provider install,
restart, mount or observer attachment. Lifecycle operations must be explicit.
"""
import os
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

DATA = Path('/mnt/DATA/xsim-linux-cache/filesystem-identity-recipient-route-20261029-r1')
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


OWNER_ID='6d54d6626c43a7c7689f0f491e0a214c8baed2f09b110575746950097c7d7365'

def durable_json(path, value):
    """A receipt is durable before the action it authorizes can begin."""
    with path.open('x') as stream:
        json.dump(value,stream,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())
    fd=os.open(path.parent,os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def validate_owner(inspect, running=None):
    if inspect['Id']!=OWNER_ID or inspect['Name']!='/xsim-native':raise RuntimeError('wrong owner')
    if running is not None and inspect['State']['Running']!=running:raise RuntimeError('unexpected owner state')
    expected={'/workspace':('/home/sal/dev/xsim-linux',True),'/mnt/DATA/xsim-linux-cache':('/mnt/DATA/xsim-linux-cache',True)}
    mounts={m['Destination']:(m['Source'],m['RW']) for m in inspect['Mounts']}
    if any(mounts.get(k)!=v for k,v in expected.items()) or mounts.get('/runtime-image.dmg',(None,True))[1]:raise RuntimeError('owner mounts mismatch')
    if inspect['HostConfig']['PidMode'] or inspect['HostConfig']['Privileged']:raise RuntimeError('owner isolation mismatch')

def authenticate_inner(receipt):
    """Require controller-authenticated PID and mount namespaces, never dockerenv."""
    identity=json.loads(Path(receipt).read_text())
    if identity['container_id']!=OWNER_ID:raise RuntimeError('wrong owner receipt')
    for kind in ['pid','mnt']:
        if os.readlink('/proc/self/ns/'+kind)!=identity[kind]:raise RuntimeError('wrong owner namespace')
    if Path('/etc/hostname').read_text().strip()!=OWNER_ID[:12]:raise RuntimeError('wrong owner hostname')
    return identity

def checked_reverse(name, command, timeout=120):
    if record(name,command,timeout):raise RuntimeError('owned reversal failed: '+name)

def inner_measure(*args, **kwargs):
    raise RuntimeError('historical v54 installer retired; recipient installation requires complete routing and restoration qualification')


def restore_failed_measurement(*args, **kwargs):
    raise RuntimeError('historical recovery is not a recipient installer; use its retained evidence without replaying mutations')


def direct_loader_command(program,overlay,prefix):
    """Loader's documented argv[1]/__mldr_sockpath boundary, no shellspawn."""
    return ['env','__mldr_sockpath='+str(prefix/'.darlingserver.sock'),
            '__mldr_DYLD_ROOT_PATH=/usr/libexec/darling',
            'timeout','--kill-after=3','20','/usr/libexec/darling/usr/libexec/darling/mldr',
            '/usr/libexec/darling/usr/libexec/darling/vchroot',str(prefix),'/usr/bin/env',
            *(['DYLD_ROOT_PATH=/Volumes/SystemRoot'+str(overlay)] if overlay else []),
            '/Volumes/SystemRoot'+str(program)]


def direct_in_server_namespace(label="run5",server_name="server-r3"):
    authenticate_inner(os.environ["XSIM_OWNER_RECEIPT"])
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
        checked_reverse(label+'-runtime-alias-reverse',command+['umount','/ios-mount'])
        if (proc/'mountinfo').read_text()!=before:raise RuntimeError('server namespace reversal mismatch')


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


def owner_preflight():
    """Measure attachment reachability without changing providers or prefixes."""
    def inspect():
        return json.loads(subprocess.check_output(['docker','inspect',CONTAINER]))[0]
    entry=inspect();validate_owner(entry,False)
    durable_json(DATA/'controller-entry.json',entry)
    try:
        if record('owner-start',['docker','start',CONTAINER]):raise RuntimeError('start failed')
        current=inspect();validate_owner(current,True)
        # Docker's namespace paths refer to host PIDs. Obtain namespace identity
        # through an exact-ID exec, then require it inside every later run.
        command=['docker','exec','--user','root',OWNER_ID,'python3','-c',
                 'import os,json;print(json.dumps({k:os.readlink("/proc/self/ns/"+k) for k in ["pid","mnt"]}))']
        namespaces=json.loads(subprocess.check_output(command))
        durable_json(DATA/'owner-namespace.json',dict(container_id=OWNER_ID,**namespaces))
        result=record('owner-preflight',['docker','exec','--user','root','-w','/workspace',OWNER_ID,'python3','-c',
            'from tools.run_filesystem_identity_kernel import attachment_preflight;attachment_preflight('+repr(str(DATA))+')'])
        if result:raise RuntimeError('preflight failed')
    finally:
        checked_reverse('owner-stop',['docker','stop','--time','15',OWNER_ID],30)
        final=inspect();validate_owner(final,False)
        durable_json(DATA/'controller-final.json',final)
        if final['Mounts']!=entry['Mounts'] or final['Image']!=entry['Image']:raise RuntimeError('entry composition changed')


def attachment_preflight(directory):
    """Read every represented attachment; record, never omit covered rows."""
    import ctypes
    import re
    global DATA
    DATA=Path(directory)
    authenticate_inner(DATA/'owner-namespace.json')
    from tools.build_filesystem_identity import BASE,sha,verify_snapshot
    verify_snapshot(BASE)
    system=Path('/usr/libexec/darling');overlay=DATA.parent/'ios26-sandbox-v54-r1-overlay'
    paths={'darlingserver':Path('/usr/bin/darlingserver'),'mldr':system/'usr/libexec/darling/mldr','dyld':system/'usr/lib/dyld','host-launchd':system/'sbin/launchd'}
    for name in ['libsystem_kernel.dylib','libsystem_pthread.dylib','libsystem_platform.dylib','libxsim_kernel.dylib']:paths[name]=system/'usr/lib/system'/name
    paths['libsystem_sim_kernel.dylib']=overlay/'usr/lib/system/libsystem_sim_kernel.dylib'
    paths['libxsim_kernel_sim.dylib']=overlay/'usr/lib/system/libxsim_kernel.dylib'
    before={name:sha(path) for name,path in paths.items()}
    if before!=json.loads((BASE/'snapshot.json').read_text())['production_sha256']:raise RuntimeError('baseline providers mismatch')
    marker=DATA.parent/'native-sandbox-v54-r1-prefix/.init.pid'
    prefix=marker.read_bytes()
    def metadata():
        return {name:dict(sha256=sha(path),mode=path.stat().st_mode,uid=path.stat().st_uid,gid=path.stat().st_gid,mtime_ns=path.stat().st_mtime_ns) for name,path in paths.items()}
    initial=metadata()
    table=Path('/proc/self/mountinfo').read_text()
    durable_json(DATA/'owner-baseline.json',dict(providers=initial,prefix_marker_sha256=hashlib.sha256(prefix).hexdigest(),mountinfo=table,kernel=Path('/proc/version').read_text()))
    libc=ctypes.CDLL(None,use_errno=True)
    rows=[]
    for line in table.splitlines():
        fields=line.split();dash=fields.index('-');path=re.sub(r'\\([0-7]{3})',lambda m:chr(int(m[1],8)),fields[4])
        row=dict(id=int(fields[0]),path=path,type=fields[dash+1],source=fields[dash+2])
        try:
            fd=os.open(path,os.O_PATH|os.O_CLOEXEC)
            try:
                info=Path('/proc/self/fdinfo/'+str(fd)).read_text()
                actual=int(re.search(r'mnt_id:\s*(\d+)',info)[1])
                st=os.fstat(fd);buf=ctypes.create_string_buffer(120)
                rc=libc.fstatfs(fd,buf)
                row.update(actual_id=actual,attachment_equal=actual==row['id'],device=st.st_dev,inode=st.st_ino,statfs_rc=rc,statfs_hex=buf.raw.hex(),lower_errno=ctypes.get_errno() if rc else 0)
            finally:os.close(fd)
        except OSError as error:row['open_errno']=error.errno
        rows.append(row)
    unchanged=Path('/proc/self/mountinfo').read_text()==table
    durable_json(DATA/'attachments.json',dict(rows=rows,count=len(rows),unchanged=unchanged,complete=unchanged and all(r.get('attachment_equal') and r.get('statfs_rc')==0 for r in rows)))
    if metadata()!=initial or marker.read_bytes()!=prefix:raise RuntimeError('read-only preflight changed baseline')
    durable_json(DATA/'owner-independent-final.json',dict(providers_equal=True,prefix_marker_equal=True,mountinfo_equal=unchanged,no_install=True))
    print(json.dumps(dict(count=len(rows),covered=[r for r in rows if not r.get('attachment_equal')],types=sorted(set(r['type'] for r in rows)))))


def qualify_owner_components(label="qualification-r2"):
    """Retained registry/attachment controls on the sole live owner, no install."""
    def inspect():return json.loads(subprocess.check_output(['docker','inspect',CONTAINER]))[0]
    entry=inspect();validate_owner(entry,False)
    target=DATA/label;target.mkdir()
    durable_json(target/'qualification-controller-entry.json',entry)
    try:
        if record(label+'-owner-start',['docker','start',OWNER_ID]):raise RuntimeError('start failed')
        validate_owner(inspect(),True)
        # Reauthenticate after restart. Namespace numbers from preflight are stale.
        namespaces=json.loads(subprocess.check_output(['docker','exec','--user','root',OWNER_ID,'python3','-c','import os,json;print(json.dumps({k:os.readlink("/proc/self/ns/"+k) for k in ["pid","mnt"]}))']))
        durable_json(target/'qualification-namespace.json',dict(container_id=OWNER_ID,**namespaces))
        command=['docker','exec','--user','root','-w','/workspace','-e','XSIM_FILESYSTEM_LIFECYCLE=1',OWNER_ID,'python3','-c',
            'import unittest;from tools.run_filesystem_identity_kernel import authenticate_inner;authenticate_inner('+repr(str(target/'qualification-namespace.json'))+');s=unittest.defaultTestLoader.loadTestsFromNames(["tests.test_filesystem_identity","tests.test_filesystem_identity_lifecycle"]);r=unittest.TextTestRunner(verbosity=2).run(s);raise SystemExit(not r.wasSuccessful())']
        result=record(label+'-owner-tests',command,120)
        if result:raise RuntimeError('owner qualification failed')
    finally:
        # Check unmounts in tests; preserve mount namespace before teardown too.
        record(label+'-closing-mounts',['docker','exec','--user','root',OWNER_ID,'cat','/proc/self/mountinfo'])
        checked_reverse(label+'-owner-stop',['docker','stop','--time','15',OWNER_ID],30)
        final=inspect();validate_owner(final,False)
        durable_json(target/'qualification-controller-final.json',final)


def verify_stopped_owner():
    """Independent readback through Docker's stopped filesystem, no live prefix."""
    import io
    import tarfile
    entry=json.loads(subprocess.check_output(['docker','inspect',OWNER_ID]))[0]
    validate_owner(entry,False)
    baseline=json.loads((DATA/'owner-baseline.json').read_text())
    system='/usr/libexec/darling'
    paths={'darlingserver':'/usr/bin/darlingserver','mldr':system+'/usr/libexec/darling/mldr','dyld':system+'/usr/lib/dyld','host-launchd':system+'/sbin/launchd'}
    for name in ['libsystem_kernel.dylib','libsystem_pthread.dylib','libsystem_platform.dylib','libxsim_kernel.dylib']:paths[name]=system+'/usr/lib/system/'+name
    for name,filename in [('libsystem_sim_kernel.dylib','libsystem_sim_kernel.dylib'),('libxsim_kernel_sim.dylib','libxsim_kernel.dylib')]:paths[name]='/mnt/DATA/xsim-linux-cache/ios26-sandbox-v54-r1-overlay/usr/lib/system/'+filename
    paths['prefix-marker']='/mnt/DATA/xsim-linux-cache/native-sandbox-v54-r1-prefix/.init.pid'
    actual={}
    for name,path in paths.items():
        label='stopped-readback-'+name
        if record(label,['docker','cp',OWNER_ID+':'+path,'-']):raise RuntimeError('stopped readback failed')
        with tarfile.open(fileobj=io.BytesIO((DATA/label/'stdout').read_bytes())) as archive:
            files=[m for m in archive.getmembers() if m.isfile()]
            if len(files)!=1:raise RuntimeError('ambiguous stopped archive')
            member=files[0];payload=archive.extractfile(member).read()
            actual[name]=dict(sha256=hashlib.sha256(payload).hexdigest(),mode=member.mode,uid=member.uid,gid=member.gid)
        if name=='prefix-marker':
            if actual[name]['sha256']!=baseline['prefix_marker_sha256']:raise RuntimeError('prefix marker changed')
        else:
            expected=baseline['providers'][name]
            if actual[name]['sha256']!=expected['sha256'] or actual[name]['mode']!=expected['mode']&0o7777 or any(actual[name][k]!=expected[k] for k in ['uid','gid']):raise RuntimeError('stopped provider mismatch: '+name)
    durable_json(DATA/'independent-stopped-verification.json',dict(passed=True,providers=actual,owner_stopped=True,no_install_performed=True,timestamp_limit='Historical initial timestamp gap remains; stopped archive readback does not claim atime or ctime restoration.'))
