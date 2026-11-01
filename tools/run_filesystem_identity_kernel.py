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

DATA = Path('/mnt/DATA/xsim-linux-cache/filesystem-identity-recipient-route-20261029-r2')
LARGE = Path('/mnt/DATA/xsim-linux-cache')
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


# Container recreation retains the hostname and prefix, but changes Docker ID.
LEGACY_OWNER_ID='6d54d6626c43a7c7689f0f491e0a214c8baed2f09b110575746950097c7d7365'
OWNER_ID='e90e6e4e431782b1be41366487e7121afd99e141fc425989d43c176080c9dc0f'
OWNER_HOSTNAME='6d54d6626c43'
CACHE_SOURCE='/media/sal/Expansion/xsim-linux-cache'

def durable_json(path, value):
    """A receipt is durable before the action it authorizes can begin."""
    with path.open('x') as stream:
        json.dump(value,stream,indent=2);stream.write('\n');stream.flush();os.fsync(stream.fileno())
    fd=os.open(path.parent,os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def validate_owner(inspect, running=None, retained=False):
    # Legacy IDs are accepted only for stopped historical prefix receipts.
    legacy=retained and inspect['Id']==LEGACY_OWNER_ID
    expected_id=LEGACY_OWNER_ID if legacy else OWNER_ID
    if legacy and (running is not False or inspect['State']['Running']):raise RuntimeError('legacy owner must be stopped')
    if inspect['Id']!=expected_id or inspect['Name']!='/xsim-native':raise RuntimeError('wrong owner')
    if running is not None and inspect['State']['Running']!=running:raise RuntimeError('unexpected owner state')
    expected={'/workspace':('/home/sal/dev/xsim-linux',True),'/mnt/DATA/xsim-linux-cache':('/mnt/DATA/xsim-linux-cache' if legacy else CACHE_SOURCE,True)}
    mounts={m['Destination']:(m['Source'],m['RW']) for m in inspect['Mounts']}
    if any(mounts.get(k)!=v for k,v in expected.items()) or mounts.get('/runtime-image.dmg',(None,True))[1]:raise RuntimeError('owner mounts mismatch')
    if inspect['HostConfig']['PidMode'] or inspect['HostConfig']['Privileged']:raise RuntimeError('owner isolation mismatch')

def authenticate_inner(receipt):
    """Require controller-authenticated PID and mount namespaces, never dockerenv."""
    identity=json.loads(Path(receipt).read_text())
    if identity['container_id']!=OWNER_ID:raise RuntimeError('wrong owner receipt')
    for kind in ['pid','mnt']:
        if os.readlink('/proc/self/ns/'+kind)!=identity[kind]:raise RuntimeError('wrong owner namespace')
    if Path('/etc/hostname').read_text().strip()!=OWNER_HOSTNAME:raise RuntimeError('wrong owner hostname')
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
    system=Path('/usr/libexec/darling');overlay=LARGE/'ios26-sandbox-v54-r1-overlay'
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
    marker=(LARGE/'native-sandbox-v54-r1-prefix/.init.pid').read_text()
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
    system=Path('/usr/libexec/darling');overlay=LARGE/'ios26-sandbox-v54-r1-overlay'
    paths={'darlingserver':Path('/usr/bin/darlingserver'),'mldr':system/'usr/libexec/darling/mldr','dyld':system/'usr/lib/dyld','host-launchd':system/'sbin/launchd'}
    for name in ['libsystem_kernel.dylib','libsystem_pthread.dylib','libsystem_platform.dylib','libxsim_kernel.dylib']:paths[name]=system/'usr/lib/system'/name
    paths['libsystem_sim_kernel.dylib']=overlay/'usr/lib/system/libsystem_sim_kernel.dylib'
    paths['libxsim_kernel_sim.dylib']=overlay/'usr/lib/system/libxsim_kernel.dylib'
    before={name:sha(path) for name,path in paths.items()}
    if before!=json.loads((BASE/'snapshot.json').read_text())['production_sha256']:raise RuntimeError('baseline providers mismatch')
    marker=LARGE/'native-sandbox-v54-r1-prefix/.init.pid'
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
    removed_dependencies=[]
    backups=DATA/'backups/baseline.json'
    if backups.exists():
        for row in json.loads(backups.read_text()):
            if row['exists']:continue
            label='stopped-absent-'+Path(row['path']).name
            rc=record(label,['docker','cp',OWNER_ID+':'+row['path'],'-'])
            error=(DATA/label/'stderr').read_text()
            if rc!=1 or 'Could not find the file' not in error:raise RuntimeError('new dependency absence unverified')
            removed_dependencies.append(row['path'])
    account_baseline=DATA/'account-backups/baseline.json'
    if account_baseline.exists():
        account_rows=[]
        for row in json.loads(account_baseline.read_text()):
            label='stopped-account-'+Path(row['path']).name
            if record(label,['docker','cp',OWNER_ID+':'+row['path'],'-']):raise RuntimeError('account stopped readback failed')
            with tarfile.open(fileobj=io.BytesIO((DATA/label/'stdout').read_bytes())) as archive:
                members=archive.getmembers()
                if len(members)!=1 or not members[0].isfile():raise RuntimeError('account not regular')
                m=members[0];digest=hashlib.sha256(archive.extractfile(m).read()).hexdigest()
                if (digest,m.mode,m.uid,m.gid)!=(row['sha256'],row['mode']&0o7777,row['uid'],row['gid']):raise RuntimeError('account stopped mismatch')
                account_rows.append(dict(path=row['path'],sha256=digest,mode=m.mode,uid=m.uid,gid=m.gid))
        durable_json(DATA/'independent-account-stopped-verification.json',dict(passed=True,owner_stopped=True,rows=account_rows))
    durable_json(DATA/'independent-stopped-verification.json',dict(passed=True,providers=actual,removed_dependencies=removed_dependencies,owner_stopped=True,no_install_performed=not backups.exists(),timestamp_limit='Historical initial timestamp gap remains; stopped archive readback does not claim atime or ctime restoration.'))

PRECEDING=LARGE/'filesystem-identity-recipient-route-20261029-r1'
CANDIDATE=PRECEDING/'diagnostic-provider-r2'
RUN_PREFIX=None
REUSE_RECEIPT=None
PARENT_QUALIFICATION=None
DIRECT_ORIGINAL_QUALIFICATION=None
BOOTSTRAP_QUALIFICATION=None
ACCOUNT_PROFILE=None
ENUMERATION_QUALIFICATION=None
PROJECT_CACHE=True
NONEMPTY_DIRECTORY_FIXTURE=False
RUNTIME_DIRECTORY_PROJECTION=False
UNPROJECTED_CATALOG=False
MIGRATION_CATALOG=False
PENDING_MACH=False
CANDIDATE_PIN='cf63e8b0af21a7945a37ab355482ac7c7763b24c80e8e9e8991a15e21647ae40'

def replacement_paths(candidate=None):
    candidate=CANDIDATE if candidate is None else candidate
    system=Path('/usr/libexec/darling')
    paths={'darlingserver':Path('/usr/bin/darlingserver'),'dyld':system/'usr/lib/dyld',
           'mldr':system/'usr/libexec/darling/mldr','host-launchd':system/'sbin/launchd'}
    for name in ['libsystem_kernel.dylib','libsystem_pthread.dylib','libsystem_platform.dylib','libxsim_kernel.dylib','libxsim_kernel_base.dylib']:
        paths[name]=system/'usr/lib/system'/name
    return {p:candidate/n for n,p in paths.items()}

def backup_targets(replacements, directory):
    """Serialize every target and metadata before the first replacement."""
    import shutil
    directory.mkdir()
    rows=[]
    for i,path in enumerate(replacements):
        if path.is_symlink():raise RuntimeError('installed target is a symlink')
        row=dict(path=str(path),backup=str(directory/str(i)),exists=path.exists())
        if row['exists']:
            st=path.stat()
            row.update(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),mode=st.st_mode,uid=st.st_uid,gid=st.st_gid,atime_ns=st.st_atime_ns,mtime_ns=st.st_mtime_ns)
            shutil.copyfile(path,row['backup'])
            with open(row['backup'],'rb') as stream:os.fsync(stream.fileno())
        rows.append(row)
    durable_json(directory/'baseline.json',rows)
    return rows

def restore_targets(directory):
    import shutil
    for row in json.loads((directory/'baseline.json').read_text()):
        path=Path(row['path'])
        if not row['exists']:path.unlink(missing_ok=True);continue
        backup=Path(row['backup'])
        if hashlib.sha256(backup.read_bytes()).hexdigest()!=row['sha256']:raise RuntimeError('backup changed')
        shutil.copyfile(backup,path);os.chmod(path,row['mode']);os.chown(path,row['uid'],row['gid'])
        os.utime(path,ns=(row['atime_ns'],row['mtime_ns']))
        st=path.stat()
        if hashlib.sha256(path.read_bytes()).hexdigest()!=row['sha256'] or (st.st_mode,st.st_uid,st.st_gid,st.st_mtime_ns)!=(row['mode'],row['uid'],row['gid'],row['mtime_ns']):raise RuntimeError('restore mismatch')

def capture_server_log(source, target, limit=64*1024*1024):
    """Snapshot a finite tail while the producer continues writing."""
    with Path(source).open('rb') as src,Path(target).open('xb') as dst:
        size=os.fstat(src.fileno()).st_size;start=max(0,size-limit)
        src.seek(start);remaining=size-start
        while remaining:
            data=src.read(min(1024*1024,remaining))
            if not data:raise RuntimeError('server log shrank during capture')
            dst.write(data);remaining-=len(data)
    durable_json(Path(str(target)+'.extent.json'),dict(original_size=size,offset=start,length=size-start,complete=start==0))


def project_owned_cache():
    """Before starting Darling, project its cache nonrecursively and privately.

    Runtime and prefix mounts are created afterwards in this view. The outer
    owner stop destroys this projection before stopped-provider restoration.
    Never unmount or remount the inherited host-analysis FUSE source.
    """
    checked_reverse('projection-entry',['cat','/proc/self/mountinfo'])
    rows=[line.split(' - ')[0].split() for line in (DATA/'projection-entry/stdout').read_text().splitlines()]
    cache=[r for r in rows if r[4]==str(LARGE)]
    if len(cache)!=1 or any(x.startswith(('shared:','master:','propagate_from:')) for x in cache[0][6:]):
        raise RuntimeError('cache projection requires one private inherited mount')
    if any(r[4]=='/v' for r in rows):raise RuntimeError('cache projection must precede the prefix overlay')
    checked_reverse('projection-cache',['mount','--bind',str(LARGE),str(LARGE)])
    checked_reverse('projection-ready',['cat','/proc/self/mountinfo'])


ORIGINAL_IMAGE_SHA256='e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29'
ORIGINAL_IMAGE_BYTES=10597197700

class HeldRuntimeInput:
    """Hash the held input, refuse drift, and give APFS that same open object."""
    def __init__(self,path,receipt,expected_sha256=ORIGINAL_IMAGE_SHA256,expected_bytes=ORIGINAL_IMAGE_BYTES):
        import stat
        import _hashlib
        self.path=Path(path);self.fd=None;self.receipt=Path(receipt)
        self.result=dict(path=str(path),expected_sha256=expected_sha256,expected_bytes=expected_bytes,passed=False)
        try:
            self.fd=os.open(path,os.O_RDONLY|os.O_CLOEXEC|os.O_NOFOLLOW)
            self.identity=self.identity_now()
            if not stat.S_ISREG(self.identity['st_mode']):raise RuntimeError('input must be regular')
            self.mount=self.mount_now()
            self.result.update(identity=self.identity,mount=self.mount,fd_path=self.fd_path,
                pid=os.getpid(),namespace=os.readlink('/proc/self/ns/mnt'),
                dependencies={str(p):hashlib.sha256(Path(p).read_bytes()).hexdigest()
                    for p in [__file__,hashlib.__file__,_hashlib.__file__,os.path.realpath('/proc/self/exe')]})
            if 'ro' not in self.mount.split()[5].split(','):raise RuntimeError('input mount must be read-only')
            digest=hashlib.sha256();count=0
            while True:
                chunk=os.read(self.fd,min(1024*1024,max(1,expected_bytes-count+1)))
                if not chunk:break
                count+=len(chunk);digest.update(chunk)
                if count>expected_bytes:break
            self.result.update(hashed_bytes=count,sha256=digest.hexdigest())
            self.check()
            if count!=expected_bytes or self.identity['st_size']!=expected_bytes:raise RuntimeError('input length mismatch')
            if digest.hexdigest()!=expected_sha256:raise RuntimeError('input digest mismatch')
            self.result['passed']=True
        except BaseException as error:
            self.result['error']=str(error)
            self.close()
            raise
        finally:
            try:durable_json(self.receipt,self.result)
            except BaseException:
                self.close()
                raise

    @property
    def fd_path(self):return '/proc/'+str(os.getpid())+'/fd/'+str(self.fd)

    def apfs_path(self,directory):
        # APFS-FUSE selects its DMG decoder from the argument suffix, before
        # opening it. This authored alias still reopens the held object only.
        self.check()
        alias=Path(directory)/'held-input.dmg'
        alias.symlink_to(self.fd_path)
        st=alias.stat()
        if (st.st_dev,st.st_ino)!=(self.identity['st_dev'],self.identity['st_ino']):
            raise RuntimeError('held DMG alias identity mismatch')
        durable_json(Path(directory)/'held-input-alias.json',dict(path=str(alias),target=self.fd_path,device=st.st_dev,inode=st.st_ino))
        return str(alias)

    def identity_now(self):
        st=os.fstat(self.fd)
        return {k:getattr(st,k) for k in ['st_dev','st_ino','st_mode','st_uid','st_gid','st_size','st_mtime_ns','st_ctime_ns']}

    def mount_now(self):
        fields=dict(line.split(':',1) for line in Path('/proc/self/fdinfo',str(self.fd)).read_text().splitlines())
        mount_id=fields['mnt_id'].strip()
        rows=[line for line in Path('/proc/self/mountinfo').read_text().splitlines() if line.split()[0]==mount_id]
        if len(rows)!=1:raise RuntimeError('input mount identity missing')
        return rows[0]

    def check(self):
        if self.identity_now()!=self.identity or self.mount_now()!=self.mount:raise RuntimeError('held input changed')
        st=self.path.stat()
        if (st.st_dev,st.st_ino)!=(self.identity['st_dev'],self.identity['st_ino']):raise RuntimeError('input pathname changed')

    def close(self):
        if self.fd is not None:os.close(self.fd);self.fd=None

    def __enter__(self):return self
    def __exit__(self,*args):self.close()


def recipient_inner(action):
    authenticate_inner(DATA/(action+'-namespace.json'))
    if action=='restore':return _recipient_inner(action)
    with HeldRuntimeInput('/runtime-image.dmg',DATA/'actual-input-pin.json') as image:
        return _recipient_inner(action,image)


def _recipient_inner(action,image=None):
    import shutil
    import plistlib
    from tools.build_filesystem_identity import sha,verify_snapshot
    authenticate_inner(DATA/(action+'-namespace.json'))
    if action=='restore':
        # Container restart destroys all candidate PID and mount namespaces.
        from tools.run_bootstrap_lsd_user_container import census
        if any(p['comm'] in ['darlingserver','mldr'] and p['state'] not in ['Z','X'] for p in census()):raise RuntimeError('live candidate during restoration')
        try:
            if (DATA/'account-backups/profile.json').exists():
                from tools.stage_filesystem_identity_guest_account import restore
                restore(DATA/'account-backups')
        finally:
            restore_targets(DATA/'backups')
        durable_json(DATA/'restored.json',dict(passed=True,mountinfo=Path('/proc/self/mountinfo').read_text()))
        return
    if sha(CANDIDATE/'snapshot.json')!=CANDIDATE_PIN:raise RuntimeError('candidate pin changed')
    verify_snapshot(CANDIDATE)
    # Authenticate all accepted bytes before touching any provider.
    import tools.run_filesystem_identity_kernel as self_module
    attachment_preflight(DATA)
    from tools.run_bootstrap_lsd_user_container import census
    if any(p["comm"] in ["darlingserver","mldr"] and p["state"] not in ["Z","X"] for p in census()):raise RuntimeError("entry contains live owner processes")
    if PROJECT_CACHE:project_owned_cache()
    validate_prefix_length(RUN_PREFIX or DATA/"prefix")
    replacements=replacement_paths()
    backup_targets(replacements,DATA/'backups')
    for target,source in replacements.items():
        shutil.copyfile(source,target)
        if target.name in ['darlingserver','mldr','dyld','launchd']:target.chmod(0o755)
    durable_json(DATA/'installed.json',{str(p):sha(p) for p in replacements})
    prefix=RUN_PREFIX or DATA/'prefix'
    prepare_run_prefix(prefix)
    account_sources={}
    for source in [prefix/'etc/passwd',prefix/'etc/master.passwd',prefix/'private/etc/passwd',prefix/'private/etc/master.passwd',Path('/etc/passwd'),Path('/etc/nsswitch.conf')]:
        try:
            raw=source.read_bytes();account_sources[str(source)]=dict(resolved=str(source.resolve()),sha256=hashlib.sha256(raw).hexdigest(),bytes_hex=raw.hex())
        except OSError as e:account_sources[str(source)]=dict(error=str(e))
    durable_json(DATA/'account-source-inventory.json',dict(prefix=str(prefix),installed=json.loads((DATA/'installed.json').read_text()),sources=account_sources,execution_proof=False))
    if ACCOUNT_PROFILE:
        from tools.stage_filesystem_identity_guest_account import profile,stage
        p=profile(Path('/etc/passwd').read_text(),Path('/etc/group').read_text(),ACCOUNT_PROFILE)
        stage(prefix,DATA/'account-backups',p)
    marker=prefix/'.init.pid'
    if marker.exists() and not REUSE_RECEIPT:marker.rename(prefix/'.init.pid.preceding')
    runtime=DATA/'runtime';runtime.mkdir()
    checked_reverse('runtime-mount',[str(LARGE/'apfs-fuse/build/apfs-fuse'),'-o','ro',image.apfs_path(DATA),str(runtime)])
    rt=runtime/'root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
    deadline=time.monotonic()+20
    while not (rt/'sbin/launchd_sim').exists():
        if time.monotonic()>deadline:raise RuntimeError('runtime mount not ready')
        time.sleep(.1)
    durable_json(DATA/'original-pins.json',dict(image_sha256=image.result['sha256'],image_bytes=image.result['hashed_bytes'],actual_input_pin=str(image.receipt),launchd_sim=sha(rt/'sbin/launchd_sim'),lsd=sha(rt/'usr/libexec/lsd'),provider_snapshot_sha256=sha(CANDIDATE/'snapshot.json')))
    from tools.prepare_native_overlay import prepare
    prepare(rt,DATA/'overlay',rt,CANDIDATE/'libxsim_kernel_sim.dylib',CANDIDATE/'libsystem_sim_kernel.dylib')
    shutil.copyfile(CANDIDATE/'libxsim_kernel_base_sim.dylib',DATA/'overlay/usr/lib/system/libxsim_kernel_base.dylib')
    prepared=LARGE/'bootstrap-volume-attributes-receiving-20261028-r1/prepared'
    # Only authored configuration and an empty owned device tree are cloned.
    old=str(prepared)
    def relocate(value):
        if isinstance(value,str):return value.replace(old,str(DATA)).replace('/ios-mount-root',str(runtime)).replace(str(LARGE/'bv1p'),str(prefix))
        if isinstance(value,list):return [relocate(v) for v in value]
        if isinstance(value,dict):return {k:relocate(v) for k,v in value.items()}
        return value
    configuration=DATA/'configuration';configuration.mkdir()
    hashes={}
    for source in (prepared/'configuration').rglob('*'):
        if not source.is_file():continue
        if source.suffix not in ['.plist','.json']:continue
        hashes[str(source)]=sha(source)
        dest=configuration/source.relative_to(prepared/'configuration');dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(plistlib.dumps(relocate(plistlib.loads(source.read_bytes())),sort_keys=False) if source.suffix=='.plist' else json.dumps(relocate(json.loads(source.read_text())),indent=2).encode())
    if MIGRATION_CATALOG:stage_migration_caller(configuration,rt,DATA/'overlay',DATA/'device/data')
    durable_json(DATA/'launch-inputs.json',hashes)
    for name in ['tmp','Library/Logs','var/run']:(DATA/'device/data'/name).mkdir(parents=True,exist_ok=True)
    prepare_launch_data(DATA,prefix,'org.xsim.device.cf147007-324f-4105-8197-3b6723d1e046.launchd_sim')
    if UNPROJECTED_CATALOG and (NONEMPTY_DIRECTORY_FIXTURE or RUNTIME_DIRECTORY_PROJECTION):raise ValueError('unprojected catalog excludes diagnostic inputs')
    if NONEMPTY_DIRECTORY_FIXTURE and RUNTIME_DIRECTORY_PROJECTION:raise ValueError('fixture and runtime projection are exclusive')
    if NONEMPTY_DIRECTORY_FIXTURE:stage_enumeration_fixture(DATA)
    projection=project_runtime_bundle(DATA,rt) if RUNTIME_DIRECTORY_PROJECTION else None
    validation=DATA/'validation';validation.mkdir()
    env=['env','DPREFIX='+str(prefix),'DSERVER_LOG_LEVEL=debug','XSIM_LSD_RUNTIME_ROOT='+str(rt),'XSIM_LSD_VALIDATION_DIRECTORY='+str(validation)]
    image.check()
    checked_reverse('disk-floor-candidate',['python3','/workspace/tools/disk_floor.py'])
    record('candidate-start',env+['timeout','--kill-after=3','30','darling','shell','/usr/bin/id'],40)
    from tools.run_bootstrap_lsd_user_container import census
    servers=[p for p in census() if p['comm']=='darlingserver' and p['state'] not in ['Z','X']]
    if len(servers)!=1 or servers[0]['argv'][1]!=str(prefix):raise RuntimeError('candidate server identity absent')
    proc=Path('/proc')/str(servers[0]['pid'])
    if sha(proc/'exe')!=sha(CANDIDATE/'darlingserver'):raise RuntimeError('server executable mismatch')
    durable_json(DATA/'server-identity.json',dict(process=servers[0],sha256=sha(proc/'exe'),mountinfo=(proc/'mountinfo').read_text()))
    if RUNTIME_DIRECTORY_PROJECTION or UNPROJECTED_CATALOG:
        raw=marker.read_bytes()
        if raw!=str(servers[0]['pid']).encode():raise RuntimeError('new owned server marker mismatch')
        durable_json(DATA/'current-owner-marker.json',dict(bytes_hex=raw.hex(),sha256=hashlib.sha256(raw).hexdigest(),process=servers[0],owner_namespace=json.loads((DATA/'owner-namespace.json').read_text())))
    ns=['nsenter','--target',proc.name,'--mount','--']
    before=(proc/'mountinfo').read_text()
    if any(line.split()[4]=='/ios-mount' for line in before.splitlines()):raise RuntimeError('protected runtime alias')
    durable_json(DATA/'server-before-alias.json',dict(mountinfo=before))
    checked_reverse('server-runtime-alias',ns+['mount','--bind',str(runtime),'/ios-mount'])
    early_pool=None
    pending_pool=None
    try:
        record('visible-namespace',ns+['python3','-c','import sys,json;sys.path.insert(0,"/workspace");from tools.inspect_runtime_mount_identity import visible_namespace;print(json.dumps(visible_namespace()))'],60)
        if DIRECT_ORIGINAL_QUALIFICATION:
            direct_spec=relocate(json.loads((prepared/'run-spec.json').read_text())['exact_command'])
            environment=direct_spec[direct_spec.index('--')+1:]
            image.check()
            measure_direct_original(rt,prefix,ns,environment)
            return
        if BOOTSTRAP_QUALIFICATION:
            import concurrent.futures
            early_pool=concurrent.futures.ThreadPoolExecutor(max_workers=1)
            early_receiver=early_pool.submit(observe_bootstrap_receiver)
            wait_observer_ready(DATA/'receiver/armed',early_receiver,15)
        durable_json(DATA/'enumeration-not-run.json',dict(fresh_result=False,retained_result=-13,omitted_rows=False,reason='No per-run authored probe staged; retain predecessor enumeration only.'))
        caller=env+['timeout','--kill-after=3','60','darling','shell','/bin/launchctl']
        image.check()
        checked_reverse('disk-floor-parent',['python3','/workspace/tools/disk_floor.py'])
        if PENDING_MACH:
            import concurrent.futures
            from tools.observe_filesystem_enumeration import capture
            pending_pool=concurrent.futures.ThreadPoolExecutor(max_workers=1)
            pending_observation=pending_pool.submit(capture,DATA,CANDIDATE,ENUMERATION_QUALIFICATION)
        record('load-original-parent',caller+['load','/Volumes/SystemRoot'+str(configuration/'parent-job.plist')],75)
        image.check()
        checked_reverse('disk-floor-parent-list',['python3','/workspace/tools/disk_floor.py'])
        record('parent-list',caller+['list'],75)
        spec=json.loads((prepared/'run-spec.json').read_text())
        if sha(spec['helper'])!=spec['helper_sha256'] or sha(spec['numeric_wrapper'])!=spec['numeric_wrapper_sha256']:raise RuntimeError('helper pin changed')
        image.check()
        command=relocate(spec['exact_command'])
        if MIGRATION_CATALOG:
            separator=command.index('--')
            if command[separator-2:separator]!=['start','com.apple.lsd']:raise ValueError('ordinary launchctl start shape changed')
            command[separator-1]='com.apple.SpringBoard'
        command=[v.replace(str(LARGE/'bootstrap-container-manager-startup-20261027-r1/capture/caller'),str(DATA/'caller')) for v in command]
        (DATA/'caller').mkdir()
        if BOOTSTRAP_QUALIFICATION:
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
                import threading
                stop=threading.Event()
                births=pool.submit(capture_bootstrap_births,stop)
                observer=pool.submit(observe_bootstrap_parent)
                try:wait_observer_ready(DATA/'bootstrap/armed',observer,25)
                except BaseException:
                    stop.set();births.result();raise
                durable_json(DATA/'request-staging-boundary.json',dict(unix=time.time(),observer_armed=True,command=command))
                request=pool.submit(launch_bootstrap_helper,spec,command,prefix,ns,rt)
                try:
                    request.result()
                    observer.result()
                finally:
                    stop.set();births.result()
        elif PENDING_MACH:
            record('original-request',command,150)
            pending_observation.result()
        elif ENUMERATION_QUALIFICATION:
            import concurrent.futures
            receipt=json.loads(Path(ENUMERATION_QUALIFICATION).read_text())
            if any(Path(p).name=='observe_system_container_identity.py' for p in receipt['inputs']['observers']):
                from tools.observe_system_container_identity import capture
            else:
                from tools.observe_filesystem_enumeration import capture
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                observation=pool.submit(capture,DATA,CANDIDATE,ENUMERATION_QUALIFICATION)
                record('original-request',command,150)
                observation.result()
        elif PARENT_QUALIFICATION:
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                request=pool.submit(record,'original-request',command,150)
                time.sleep(12)
                observe_pending_parent()
                request.result()
        else:
            record('original-request',command,150)
        # Record current original process identity and each thread's syscall,
        # without ptrace or a signal-changing observer.
        samples=[]
        for _ in range(12):
            originals=[]
            for p in census():
                try:
                    maps=Path('/proc',str(p['pid']),'maps').read_text()
                    if '/RuntimeRoot/' not in maps:continue
                    threads={}
                    for t in Path('/proc',str(p['pid']),'task').iterdir():
                        threads[t.name]={n:(t/n).read_text() for n in ['syscall','wchan']}
                    originals.append(dict(process=p,maps=maps,threads=threads))
                except (FileNotFoundError,ProcessLookupError):continue
            samples.append(dict(unix=time.time(),originals=originals));time.sleep(1)
        durable_json(DATA/'original-samples.json',samples)
        checked_reverse('disk-floor-unload',['python3','/workspace/tools/disk_floor.py'])
        record('unload-original-parent',caller+['unload','/Volumes/SystemRoot'+str(configuration/'parent-job.plist')],75)
    finally:
        if pending_pool:pending_pool.shutdown(wait=True)
        if early_pool:
            early_pool.shutdown(wait=True)
            early_receiver.result()
        checked_reverse('server-alias-reverse',ns+['umount','/ios-mount'])
        if (proc/'mountinfo').read_text()!=before:raise RuntimeError('server alias reversal mismatch')
        durable_json(DATA/'server-namespace-restored.json',dict(passed=True))
        if projection:reverse_runtime_bundle(projection,ns,before,proc)
        log=prefix/'private/var/log/dserver.log'
        if log.exists():
            capture_server_log(log,DATA/'dserver.log')
            if ENUMERATION_QUALIFICATION:
                # Preserve early committed-image/identity joins omitted by tail.
                with log.open('rb') as source,(DATA/'identity-server.log').open('xb') as target:
                    for line in source:
                        if b'XSIM_' in line or b'dserver_callnum_csops_status' in line:target.write(line)
        record('candidate-shutdown',env+['timeout','--kill-after=3','30','darling','shutdown'],40)


def recipient_round():
    def inspect():return json.loads(subprocess.check_output(['docker','inspect',OWNER_ID]))[0]
    entry=inspect();validate_owner(entry,False)
    if entry['Config']['Cmd']!=['sleep','infinity']:raise RuntimeError('unexpected container entry')
    durable_json(DATA/'controller-entry.json',entry)
    def inner_code(action):
        return 'from pathlib import Path;from tools import run_filesystem_identity_kernel as r;r.DATA=Path('+repr(str(DATA))+');r.CANDIDATE=Path('+repr(str(CANDIDATE))+');r.CANDIDATE_PIN='+repr(CANDIDATE_PIN)+';r.RUN_PREFIX='+('Path('+repr(str(RUN_PREFIX))+')' if RUN_PREFIX else 'None')+';r.REUSE_RECEIPT='+repr(str(REUSE_RECEIPT) if REUSE_RECEIPT else None)+';r.PARENT_QUALIFICATION='+repr(str(PARENT_QUALIFICATION) if PARENT_QUALIFICATION else None)+';r.DIRECT_ORIGINAL_QUALIFICATION='+repr(str(DIRECT_ORIGINAL_QUALIFICATION) if DIRECT_ORIGINAL_QUALIFICATION else None)+';r.BOOTSTRAP_QUALIFICATION='+repr(str(BOOTSTRAP_QUALIFICATION) if BOOTSTRAP_QUALIFICATION else None)+';r.ENUMERATION_QUALIFICATION='+repr(str(ENUMERATION_QUALIFICATION) if ENUMERATION_QUALIFICATION else None)+';r.ACCOUNT_PROFILE='+repr(ACCOUNT_PROFILE)+';r.PROJECT_CACHE='+repr(PROJECT_CACHE)+';r.NONEMPTY_DIRECTORY_FIXTURE='+repr(NONEMPTY_DIRECTORY_FIXTURE)+';r.RUNTIME_DIRECTORY_PROJECTION='+repr(RUNTIME_DIRECTORY_PROJECTION)+';r.MIGRATION_CATALOG='+repr(MIGRATION_CATALOG)+';r.PENDING_MACH='+repr(PENDING_MACH)+';r.UNPROJECTED_CATALOG='+repr(UNPROJECTED_CATALOG)+';r.recipient_inner('+repr(action)+')'
    def start(action):
        checked_reverse(action+'-start',['docker','start',OWNER_ID])
        validate_owner(inspect(),True)
        ns=json.loads(subprocess.check_output(['docker','exec','--user','root',OWNER_ID,'python3','-c','import os,json;print(json.dumps({k:os.readlink("/proc/self/ns/"+k) for k in ["pid","mnt"]}))']))
        durable_json(DATA/(action+'-namespace.json'),dict(container_id=OWNER_ID,**ns))
        if action=='measure':durable_json(DATA/'owner-namespace.json',dict(container_id=OWNER_ID,**ns))
    try:
        start('measure')
        record('recipient-measure',['docker','exec','--user','root','-w','/workspace',OWNER_ID,'python3','-c',inner_code('measure')],900)
    finally:
        checked_reverse('measure-stop',['docker','stop','--time','15',OWNER_ID],35)
        validate_owner(inspect(),False)
        if (DATA/'backups/baseline.json').exists():
            try:
                start('restore')
                checked_reverse('recipient-restore',['docker','exec','--user','root','-w','/workspace',OWNER_ID,'python3','-c',inner_code('restore')])
            finally:checked_reverse('restore-stop',['docker','stop','--time','15',OWNER_ID],35)
        verify_stopped_owner()
        durable_json(DATA/'controller-final.json',inspect())


RUNTIME_BUNDLE_RELATIVE='System/Library/CoreServices/SystemIntents.app'

def runtime_bundle_plan(root,runtime):
    """One genuine read-only app directory, never copied or populated."""
    import stat
    root=Path(root);runtime=Path(runtime);source=runtime/RUNTIME_BUNDLE_RELATIVE
    if root.is_symlink() or not root.is_dir():raise ValueError('projection root absent or redirected')
    if not source.is_dir() or source.is_symlink() or not source.resolve().is_relative_to(runtime.resolve()):raise ValueError('runtime source absent or redirected')
    if not os.statvfs(source).f_flag&os.ST_RDONLY:raise ValueError('runtime source is not read-only')
    target=root
    for component in ['device','data','var','db','lsd']:
        target=target/component
        if target.is_symlink() or (target.exists() and not target.is_dir()):raise ValueError('projection target redirected')
    if target.exists() and any(target.iterdir()):raise ValueError('projection target occupied')
    rows={}
    for path in [source,*sorted(source.rglob('*'))]:
        st=path.lstat()
        if stat.S_ISLNK(st.st_mode) or not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):raise ValueError('unsupported runtime source object')
        rows[str(path.relative_to(source))]=dict(device=st.st_dev,inode=st.st_ino,mode=st.st_mode,uid=st.st_uid,gid=st.st_gid,size=st.st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest() if stat.S_ISREG(st.st_mode) else None)
    if not 1<=len(list(source.iterdir()))<=8:raise ValueError('runtime source exceeds focused directory bound')
    return dict(source=str(source),target=str(target),relative=RUNTIME_BUNDLE_RELATIVE,rows=rows,authored=False,runtime_content=True,diagnostic_projection=True)

def runtime_projection_facts(path):
    fd=os.open(path,os.O_PATH|os.O_CLOEXEC)
    try:
        st=os.fstat(fd)
        return dict(device=st.st_dev,inode=st.st_ino,mode=st.st_mode,fdinfo=Path('/proc/self/fdinfo/'+str(fd)).read_text())
    finally:os.close(fd)

def project_runtime_bundle(root,runtime):
    plan=runtime_bundle_plan(root,runtime);target=Path(plan['target']);target.mkdir(parents=True,exist_ok=True)
    plan['parent_mountinfo']=Path('/proc/self/mountinfo').read_text()
    durable_json(Path(root)/'runtime-projection-plan.json',plan)
    checked_reverse('runtime-projection-bind',['mount','--bind',plan['source'],plan['target']])
    try:checked_reverse('runtime-projection-readonly',['mount','-o','remount,bind,ro',plan['target']])
    except BaseException:
        checked_reverse('runtime-projection-rollback',['umount',plan['target']]);raise
    a=Path(plan['source']).stat();b=target.stat()
    if (a.st_dev,a.st_ino)!=(b.st_dev,b.st_ino) or not os.statvfs(target).f_flag&os.ST_RDONLY:raise RuntimeError('runtime projection identity/read-only mismatch')
    plan['source_descriptor']=runtime_projection_facts(plan['source'])
    plan['target_descriptor']=runtime_projection_facts(plan['target'])
    plan['parent_projected_mountinfo']=Path('/proc/self/mountinfo').read_text()
    durable_json(Path(root)/'runtime-projection-ready.json',dict(plan,source_target_device_inode_equal=True,readonly=True))
    return plan

def reverse_runtime_bundle(plan,ns,before,proc):
    target=plan['target'];rows=before.splitlines();matches=[r for r in rows if r.split()[4]==target]
    if len(matches)!=1 or any(r.split()[4].startswith(target+'/') for r in rows):raise RuntimeError('unexpected runtime projection mounts')
    checked_reverse('runtime-projection-server-reverse',ns+['umount',target])
    expected=''.join(r+'\n' for r in rows if r not in matches)
    if (proc/'mountinfo').read_text()!=expected:raise RuntimeError('server projection reversal mismatch')
    checked_reverse('runtime-projection-parent-reverse',['umount',target])
    if Path('/proc/self/mountinfo').read_text()!=plan['parent_mountinfo']:raise RuntimeError('parent projection reversal mismatch')
    durable_json(DATA/'runtime-projection-restored.json',dict(passed=True,server_mountinfo_equal_without_projection=True,parent_mountinfo_equal=True,source_unmodified=True))


def stage_enumeration_fixture(root):
    """Real named files for the ordinary owned lsd directory-contents call.

    These are declared authored fixtures, never runtime/CSStore replacements.
    Refuse links or existing entries before creating any fixture contents.
    """
    root=Path(root)
    if root.is_symlink() or not root.is_dir():raise ValueError('fixture root redirected or absent')
    directory=root
    for component in ['device','data','var','db','lsd']:
        directory=directory/component
        if directory.is_symlink():raise ValueError('fixture directory redirected')
        if directory.exists() and not directory.is_dir():raise ValueError('fixture ancestor is not a directory')
    names=['xsim-r55-observed-file.txt','xsim-r55-observed-directory']
    if directory.exists() and any(directory.iterdir()):raise ValueError('fixture requires a fresh owned directory')
    directory.mkdir(parents=True,exist_ok=True)
    file=directory/names[0]
    with file.open('xb') as stream:stream.write(b'Authored R55 real directory enumeration fixture. Not a LaunchServices store.\n')
    (directory/names[1]).mkdir()
    rows={}
    for path in [directory,file,directory/names[1]]:
        st=path.lstat();rows[str(path)]=dict(mode=st.st_mode,uid=st.st_uid,gid=st.st_gid,device=st.st_dev,inode=st.st_ino,size=st.st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None)
    durable_json(root/'enumeration-fixture.json',dict(directory=str(directory),authored=True,runtime_content=False,names=names,rows=rows,scope='Real files outside Apple content; no kernel records or original memory are injected.'))
    return directory


def prepare_launch_data(root,prefix,label):
    """Create the standard device and parent log paths in this candidate only."""
    if '/' in label or label in ['', '.', '..']:raise ValueError('invalid parent label')
    reuse=root/'prefix-reuse.json'
    reused=False
    if reuse.exists():
        proof=json.loads(reuse.read_text())
        reused=(proof.get('prefix')==str(prefix) and proof.get('snapshot')==CANDIDATE_PIN and proof.get('new_prefix') is False)
    if not prefix.resolve().is_relative_to(root.resolve()) and prefix not in [LARGE/'fir4p',LARGE/'fir5p'] and not reused:raise ValueError('prefix outside owned run')
    from tools.prepare_simulator_bootstrap import prepare_device_data
    warning=prepare_device_data(root/'device/data')
    parent=prefix/'private/var/tmp'/label
    parent.mkdir(parents=True,mode=0o700,exist_ok=True)
    return warning,parent


def validate_prefix_length(prefix):
    for suffix in ['.darlingserver.sock','var/run/shellspawn.sock']:
        if len(os.fsencode(prefix/suffix))>=108:raise ValueError('owned prefix exceeds Unix socket pathname limit')


def prepare_run_prefix(prefix):
    """Reuse only the recorded identical composition; never clone into an old tree."""
    if REUSE_RECEIPT:
        prior=Path(REUSE_RECEIPT)
        pins=json.loads((prior/'original-pins.json').read_text())
        entry=json.loads((prior/'server-identity.json').read_text())
        if pins['provider_snapshot_sha256']!=CANDIDATE_PIN or entry['process']['argv'][1]!=str(prefix):
            raise RuntimeError('reuse composition mismatch')
        if prefix.is_symlink() or not prefix.is_dir():raise RuntimeError('reuse prefix absent or redirected')
        marker_receipt=None
        if RUNTIME_DIRECTORY_PROJECTION or UNPROJECTED_CATALOG:
            retained_owner=json.loads((prior/'controller-final.json').read_text())
            validate_owner(retained_owner,False,retained=True)
            if json.loads((prior/'owner-namespace.json').read_text())['container_id']!=retained_owner['Id']:raise RuntimeError('reuse marker owner mismatch')
            marker=prefix/'.init.pid'
            if marker.is_symlink() or not marker.is_file():raise RuntimeError('reuse marker redirected or absent')
            raw=marker.read_bytes();st=marker.lstat();owner=prefix.stat()
            if (st.st_uid,st.st_gid)!=(owner.st_uid,owner.st_gid) or raw!=str(entry['process']['pid']).encode():raise RuntimeError('reuse marker does not match retained owned server')
            archive=prefix/('.init.pid.before-'+DATA.name)
            if archive.exists():raise RuntimeError('reuse marker archive occupied')
            marker_receipt=dict(bytes_hex=raw.hex(),sha256=hashlib.sha256(raw).hexdigest(),mode=st.st_mode,uid=st.st_uid,gid=st.st_gid,retained_pid=entry['process']['pid'],retained_birth=entry['process']['start'],archive=str(archive),limit='Marker has no birth field; no current PID is signalled or inferred from it.')
            durable_json(DATA/'reuse-marker-authenticated.json',marker_receipt)
            marker.rename(archive)
        durable_json(DATA/'prefix-reuse.json',dict(prefix=str(prefix),predecessor=str(prior),snapshot=CANDIDATE_PIN,new_prefix=False,marker=marker_receipt))
    else:
        if prefix.exists():raise RuntimeError('existing prefix requires authenticated reuse')
        checked_reverse('clone-prefix',['cp','-a','--reflink=always',str(LARGE/'native-sandbox-v54-r1-prefix'),str(prefix)])


def observe_pending_parent():
    """Authenticated current parent only, after the real request has been issued."""
    from tools.build_filesystem_identity import sha
    receipt=json.loads(Path(PARENT_QUALIFICATION).read_text())
    observer=Path('/workspace/tools/observe_filesystem_identity_parent.py')
    if not receipt['successful'] or sha(observer) not in receipt['inputs']['observers'].values():raise RuntimeError('observer qualification mismatch')
    targets=[]
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():continue
        try:
            maps=(proc/'maps').read_text()
            paths={f[5] for l in maps.splitlines() if len(f:=l.split(maxsplit=5))==6 and 'x' in f[1] and f[5].endswith('/sbin/launchd_sim')}
            if paths:targets.append((proc,paths))
        except (FileNotFoundError,ProcessLookupError):continue
    if len(targets)!=1:raise RuntimeError('one mapped original parent required')
    proc,paths=targets[0]
    if len(paths)!=1:raise RuntimeError('ambiguous parent image')
    raw=(proc/'stat').read_text()
    config=dict(starttime=raw[raw.rindex(')')+2:].split()[19],image=paths.pop(),sha256=json.loads((DATA/'original-pins.json').read_text())['launchd_sim'],seconds=0)
    durable_json(DATA/'parent-observation-boundary.json',dict(config=config,stat=raw,maps=(proc/'maps').read_text(),request_issued=True,unix=time.time()))
    record('parent-current-operation',['env','XSIM_PARENT_CONFIG='+json.dumps(config),'gdb','-q','-nx','-batch','-p',proc.name,'-x',str(observer)],30)


def measure_direct_original(runtime,prefix,namespace,environment):
    """Reuse the direct loader and qualified current-operation observer for lsd."""
    import concurrent.futures
    from tools.build_filesystem_identity import sha
    from tools.run_bootstrap_lsd_user_container import census
    observer=Path(__file__).with_name('observe_filesystem_identity_parent.py')
    receipt=json.loads(Path(DIRECT_ORIGINAL_QUALIFICATION).read_text())
    if not receipt['successful'] or sha(observer) not in receipt['inputs']['observers'].values():
        raise RuntimeError('direct original observer qualification mismatch')
    image=runtime/'usr/libexec/lsd'
    expected=sha(image)
    command=direct_loader_command(image,DATA/'overlay',prefix)
    command[1:1]=['DPREFIX='+str(prefix)]
    command[-1:-1]=environment
    checked_reverse('disk-floor-direct-original',['python3','/workspace/tools/disk_floor.py'])
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        original=pool.submit(record,'direct-original',namespace+command,30)
        deadline=time.monotonic()+10
        while time.monotonic()<deadline and not original.done():
            targets=[]
            for process in census():
                if process['comm']!='mldr':continue
                proc=Path('/proc')/str(process['pid'])
                try:
                    maps=(proc/'maps').read_text()
                    paths={p[5] for l in maps.splitlines() if len(p:=l.split(maxsplit=5))==6
                           and 'x' in p[1] and p[5].endswith('/RuntimeRoot/usr/libexec/lsd')}
                    if paths:targets.append((process,proc,maps,paths))
                except (FileNotFoundError,ProcessLookupError):continue
            if len(targets)>1:raise RuntimeError('ambiguous direct original lsd')
            if targets:
                process,proc,maps,paths=targets[0]
                if len(paths)!=1:raise RuntimeError('ambiguous direct original image')
                config=dict(starttime=process['start'],image=paths.pop(),sha256=expected,seconds=4)
                durable_json(DATA/'direct-original-selected.json',dict(process=process,maps=maps,config=config))
                record('direct-original-observer',['env','XSIM_PARENT_CONFIG='+json.dumps(config),
                    'gdb','-q','-nx','-batch','-p',proc.name,'-x',str(observer)],10)
                record('direct-original-after-observer',['cat',str(proc/'stat'),str(proc/'status')])
                break
            time.sleep(.05)
        else:
            durable_json(DATA/'direct-original-unselected.json',dict(original_done=original.done(),
                reason='No executable lsd mapping selected within existing direct launch window'))
        original.result()


def wait_observer_ready(path,future,seconds):
    deadline=time.monotonic()+seconds
    while not path.exists():
        if future.done():
            future.result()
            raise RuntimeError('observer exited before arming')
        if time.monotonic()>deadline:raise RuntimeError('observer arming deadline')
        time.sleep(.02)


def observe_bootstrap_parent():
    from tools.build_filesystem_identity import sha
    from tools.observe_filesystem_identity_bootstrap import configure
    observer=Path('/workspace/tools/observe_filesystem_identity_bootstrap.py')
    receipt=json.loads(Path(BOOTSTRAP_QUALIFICATION).read_text())
    if not receipt['successful'] or sha(observer) not in receipt['inputs']['observers'].values():raise RuntimeError('bootstrap qualification mismatch')
    deadline=time.monotonic()+20
    while True:
        targets=[]
        for proc in Path('/proc').iterdir():
            if not proc.name.isdigit():continue
            try:
                maps=(proc/'maps').read_text()
                if bootstrap_maps_ready(maps):targets.append(proc)
            except (FileNotFoundError,ProcessLookupError):continue
        if len(targets)>1:raise RuntimeError('ambiguous original parent')
        if targets:break
        if time.monotonic()>deadline:raise RuntimeError('original parent staging deadline')
        time.sleep(.05)
    directory=DATA/'bootstrap';directory.mkdir()
    config=configure(int(targets[0].name),directory)
    config.update(demand=False,select_705=True,retained_schema=str(DATA/'receiver/retained-schema.json'))
    pin=json.loads((DATA/'original-pins.json').read_text())['launchd_sim']
    if not any(v['sha256']==pin for v in config['images'].values()):raise RuntimeError('parent pin mismatch')
    durable_json(directory/'config.json',config)
    return record('bootstrap-observer',['env','XSIM_BOOTSTRAP_CONFIG='+json.dumps(config),'gdb','-q','-nx','-batch','-p',targets[0].name,'-x',str(observer)],160)


def capture_process_identity(proc):
    """Independent live birth/namespace and mapped bytes; races remain errors."""
    from tools.build_filesystem_identity import sha
    before=(proc/'stat').read_text()
    result=dict(stat=before,status=(proc/'status').read_text(),pid_namespace=os.readlink(proc/'ns/pid'),exe=os.readlink(proc/'exe'),exe_sha256=sha(proc/'exe'),mapped_samples=[])
    for line in (proc/'maps').read_text().splitlines():
        row=line.split(maxsplit=5)
        if len(row)!=6 or 'x' not in row[1] or not row[5].startswith('/'):continue
        address=int(row[0].split('-')[0],16);offset=int(row[2],16)
        try:
            backing=proc/'root'/row[5].lstrip('/')
            with backing.open('rb') as f:f.seek(offset);expected=f.read(32)
            with (proc/'mem').open('rb',buffering=0) as f:f.seek(address);actual=f.read(32)
            result['mapped_samples'].append(dict(path=row[5],address=address,offset=offset,sha256=sha(backing),expected=expected.hex(),actual=actual.hex(),equal=actual==expected))
        except OSError as e:result['mapped_samples'].append(dict(path=row[5],error=str(e)))
    after=(proc/'stat').read_text()
    if before[before.rindex(')')+2:].split()[19]!=after[after.rindex(')')+2:].split()[19]:raise ProcessLookupError('birth changed')
    return result


def capture_bootstrap_births(stop):
    from tools.run_bootstrap_lsd_user_container import census
    seen=set()
    with (DATA/'bootstrap-births.jsonl').open('x') as stream:
        while not stop.is_set():
            for p in census():
                try:
                    proc=Path('/proc',str(p['pid']))
                    maps=(proc/'maps').read_text()
                    tasks={t.name:(t/'stat').read_text() for t in (proc/'task').iterdir()}
                    key=(p['pid'],p['start'],tuple(tasks),hashlib.sha256(maps.encode()).hexdigest())
                    if key in seen:continue
                    seen.add(key)
                    stream.write(json.dumps(dict(unix=time.time(),process=p,maps=maps,tasks=tasks,identity=capture_process_identity(proc)))+'\n');stream.flush()
                except (FileNotFoundError,ProcessLookupError):continue
            stop.wait(.1)


def bootstrap_maps_ready(maps):
    required=['/RuntimeRoot/sbin/launchd_sim','/RuntimeRoot/usr/lib/system/libxpc.dylib','/usr/lib/system/libsystem_kernel.dylib']
    return all(any(l.endswith(suffix) and 'x' in l.split()[1] for l in maps.splitlines()) for suffix in required)


def launch_bootstrap_helper(spec,command,prefix,namespace,runtime):
    """Trace from Linux loader entry; never poll an already running helper."""
    from tools.build_filesystem_identity import sha
    observer=Path('/workspace/tools/observe_filesystem_identity_helper.py')
    receipt=json.loads(Path(BOOTSTRAP_QUALIFICATION).read_text())
    if not receipt['successful'] or sha(observer) not in receipt['inputs']['observers'].values():raise RuntimeError('helper launch qualification mismatch')
    checked_reverse('disk-floor-helper',['python3','/workspace/tools/disk_floor.py'])
    directory=DATA/'bootstrap-helper';directory.mkdir()
    from tools.run_bootstrap_lsd_user_container import census
    targets=[p for p in census() if p['argv'] and p['argv'][0]=='/usr/libexec/shellspawn' and p['state'] not in ['Z','X']]
    if len(targets)!=1:raise RuntimeError('one owned shellspawn required')
    proc=Path('/proc',str(targets[0]['pid']))
    config=dict(helper=spec['helper'],sha256=spec['helper_sha256'],directory=str(directory),mapped_suffix='/bootstrap-runtime-launch',library_paths=[str(runtime/'usr/lib/system/host/liblaunch_sim.dylib')],attach=True)
    durable_json(directory/'launch-config.json',config)
    durable_json(directory/'shellspawn-boundary.json',dict(process=targets[0],stat=(proc/'stat').read_text(),maps=(proc/'maps').read_text()))
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        receiver=None
        if not (DATA/'receiver/armed').exists():
            receiver=pool.submit(observe_bootstrap_receiver)
            wait_observer_ready(DATA/'receiver/armed',receiver,15)
        observation=pool.submit(record,'helper-launch-observer',['env','XSIM_HELPER_LAUNCH='+json.dumps(config),'gdb','-q','-nx','-batch','-p',proc.name,'-x',str(observer)],175)
        wait_observer_ready(directory/'launch-ready',observation,10)
        import threading
        receive_stop=threading.Event()
        started=time.monotonic()-(time.time()-(DATA/'bootstrap/armed').stat().st_mtime)
        receiving=pool.submit(observe_selected_processes,receive_stop)
        lookup=pool.submit(observe_lookup_owner,receive_stop,started)
        try:result=record('original-request',command,150)
        finally:
            receive_stop.set();receiving.result();lookup.result()
        observation.result()
        if receiver:receiver.result()
        return result


def observe_bootstrap_receiver():
    """Same owned, hash-authenticated server; arm before unchanged helper launch."""
    from tools.build_filesystem_identity import sha
    observer=Path('/workspace/tools/observe_filesystem_identity_receiver.py')
    receipt=json.loads(Path(BOOTSTRAP_QUALIFICATION).read_text())
    if not receipt['successful'] or sha(observer) not in receipt['inputs']['observers'].values():raise RuntimeError('receiver qualification mismatch')
    identity=json.loads((DATA/'server-identity.json').read_text())
    proc=Path('/proc',str(identity['process']['pid']))
    stat=(proc/'stat').read_text()
    if sha(proc/'exe')!=sha(CANDIDATE/'darlingserver'):raise RuntimeError('receiver server image mismatch')
    directory=DATA/'receiver';directory.mkdir()
    config=dict(directory=str(directory),starttime=stat[stat.rindex(')')+2:].split()[19],sha256=sha(proc/'exe'),seconds=180,minimal_rpc=True,right_history=False,retained_schema=str(directory/'retained-schema.json'))
    durable_json(directory/'config.json',config)
    return record('receiver-observer',['env','XSIM_RECEIVER_CONFIG='+json.dumps(config),'gdb','-q','-nx','-batch','-p',proc.name,'-x',str(observer)],215)


def observe_host_launchd():
    """Authenticate host launchd and observe public event and message returns."""
    from tools.observe_filesystem_identity_bootstrap import configure
    from tools.build_filesystem_identity import sha
    observer=Path('/workspace/tools/observe_filesystem_identity_bootstrap.py')
    receipt=json.loads(Path(BOOTSTRAP_QUALIFICATION).read_text())
    if not receipt['successful'] or sha(observer) not in receipt['inputs']['observers'].values():raise RuntimeError('host observer qualification mismatch')
    targets=[]
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():continue
        try:
            if (proc/'cmdline').read_bytes().split(b'\0')[0]==b'/sbin/launchd':targets.append(proc)
        except (FileNotFoundError,ProcessLookupError):continue
    if len(targets)!=1:raise RuntimeError('one host launchd required')
    directory=DATA/'host-launchd';directory.mkdir()
    config=configure(int(targets[0].name),directory,host=True);config['seconds']=140;config['demand']=True;config['compact_own_syscalls']=True
    config['sites']=[s for s in config['sites'] if s['name'] not in ('event32','event64','event72','attrs','handler')]
    if not any(v['sha256']==sha(CANDIDATE/'host-launchd') for v in config['images'].values()):raise RuntimeError('host image mismatch')
    durable_json(directory/'config.json',config)
    return record('host-launchd-observer',['env','XSIM_BOOTSTRAP_CONFIG='+json.dumps(config),'gdb','-q','-nx','-batch','-p',targets[0].name,'-x',str(observer)],175)


def observe_selected_processes(stop):
    """Fresh receiver sends and mapped launchctl children, never historical PIDs."""
    import concurrent.futures
    from tools.build_filesystem_identity import sha
    observer=Path('/workspace/tools/observe_filesystem_identity_demand.py')
    receipt=json.loads(Path(BOOTSTRAP_QUALIFICATION).read_text())
    if not receipt['successful'] or sha(observer) not in receipt['inputs']['observers'].values():raise RuntimeError('receive qualification mismatch')
    from tools.observe_filesystem_identity_demand import selected_trampoline
    seen=set();jobs=[];event_offset=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        while not stop.is_set():
            candidates={}
            events=DATA/'receiver/events.jsonl'
            lines=[]
            if events.exists():
                with events.open() as stream:
                    stream.seek(event_offset);lines=stream.readlines();event_offset=stream.tell()
            for line in lines:
                try:
                    row=json.loads(line)
                    if row['kind']=='send':
                        target=row['entry']['receiver'];pid=target['linux_pid']
                        if selected_trampoline(bytes.fromhex(target['process'].get('cmdline',''))):
                            stat=target['process']['stat'];candidates[pid]=('selected-trampoline',stat[stat.rindex(')')+2:].split()[19],row['unix'])
                except (ValueError,KeyError):continue
            for proc in Path('/proc').iterdir():
                if not proc.name.isdigit():continue
                try:
                    if selected_trampoline((proc/'cmdline').read_bytes()):candidates[int(proc.name)]=('trampoline-birth',None,time.time())
                except (OSError,ProcessLookupError):continue
            for pid,(reason,selected_birth,selected_unix) in candidates.items():
                try:
                    proc=Path('/proc',str(pid));raw=(proc/'stat').read_text();birth=raw[raw.rindex(')')+2:].split()[19]
                    if selected_birth is not None and birth!=selected_birth:continue
                    key=(pid,birth)
                    if key in seen:continue
                    if int(next(l.split()[1] for l in (proc/'status').read_text().splitlines() if l.startswith('TracerPid:'))):continue
                    directory=DATA/('receive-'+str(pid)+'-'+birth);directory.mkdir()
                    config=dict(directory=str(directory),starttime=birth,sha256=sha(proc/'exe'),seconds=135,compact_own_syscalls=True,own_syscalls=['recvmsg','sendmsg'],selected_unix=selected_unix)
                    durable_json(directory/'config.json',dict(**config,reason=reason,maps=(proc/'maps').read_text(),stat=raw,pid_namespace=os.readlink(proc/'ns/pid')))
                    seen.add(key)
                    jobs.append(pool.submit(record,directory.name+'-observer',['env','XSIM_RECEIVE_CONFIG='+json.dumps(config),'gdb','-q','-nx','-batch','-p',str(pid),'-x',str(observer)],155))
                except (OSError,ProcessLookupError):continue
            stop.wait(.1)
        for job in jobs:job.result()


def lookup_owner(row):
    """Only an actual helper404 send selects an owner; never a template PID."""
    if row.get('kind')!='send':return None
    e=row['entry'];sender=e.get('copyin',{}).get('task',{})
    if e['id']!=404 or not bytes.fromhex(sender.get('process',{}).get('cmdline','')).split(b'\0')[0].endswith(b'/bootstrap-runtime-launch'):return None
    target=e['receiver'];p=target['process'];raw=p['stat']
    return dict(pid=target['linux_pid'],birth=raw[raw.rindex(')')+2:].split()[19],namespace=p['pid_namespace'],selection=row)


def validate_lookup_owner(selected,proc):
    raw=(proc/'stat').read_text()
    if int(proc.name)!=selected['pid'] or raw[raw.rindex(')')+2:].split()[19]!=selected['birth'] or os.readlink(proc/'ns/pid')!=selected['namespace']:raise RuntimeError('lookup owner identity mismatch')
    if int(next(l.split()[1] for l in (proc/'status').read_text().splitlines() if l.startswith('TracerPid:'))):raise RuntimeError('lookup owner already traced')


def observe_lookup_owner(stop,started):
    """One selected owner, existing transport ABI, within parent window."""
    from tools.observe_filesystem_identity_bootstrap import configure
    from tools.build_filesystem_identity import sha
    directory=DATA/'lookup-owner';directory.mkdir()
    path=DATA/'receiver/events.jsonl';offset=0
    while not stop.is_set() and time.monotonic()-started<130:
        lines=[]
        if path.exists():
            with path.open() as stream:
                stream.seek(offset)
                while True:
                    line=stream.readline()
                    if not line:break
                    if not line.endswith('\n'):break
                    lines.append(line);offset=stream.tell()
        for line in lines:
            selected=lookup_owner(json.loads(line))
            if selected is None:continue
            durable_json(directory/'selection.json',selected)
            proc=Path('/proc',str(selected['pid']))
            validate_lookup_owner(selected,proc)
            # The existing host transport config is usable only for this exact owner.
            if (proc/'cmdline').read_bytes().split(b'\0')[0]!=b'/sbin/launchd':
                durable_json(directory/'missing.json',dict(reason='selected owner is outside existing host transport config'));return
            config=configure(selected['pid'],directory,host=True)
            if not any(v['sha256']==sha(CANDIDATE/'host-launchd') for v in config['images'].values()):raise RuntimeError('selected host image mismatch')
            config['sites']=[s for s in config['sites'] if s['name']=='transport']
            config['seconds']=max(1,min(140,135-(time.monotonic()-started)))
            observer=Path('/workspace/tools/observe_filesystem_identity_bootstrap.py')
            receipt=json.loads(Path(BOOTSTRAP_QUALIFICATION).read_text())
            if not receipt['successful'] or sha(observer) not in receipt['inputs']['observers'].values():raise RuntimeError('lookup observer qualification mismatch')
            durable_json(directory/'config.json',config)
            validate_lookup_owner(selected,proc)
            return record('lookup-owner-observer',['env','XSIM_BOOTSTRAP_CONFIG='+json.dumps(config),'gdb','-q','-nx','-batch','-p',proc.name,'-x',str(observer)],160)
        stop.wait(.05)
    durable_json(directory/'missing.json',dict(reason='no selected helper404 owner before stop/deadline'))


def stage_migration_caller(configuration,runtime,overlay,data):
    """Authored launch configuration preserves the shipped SpringBoard job policy.

    Ordinary SpringBoard startup owns the recovery/migration decision. No API
    injection, migration-disable override, entitlement or DB changes are made.
    """
    import plistlib
    source=runtime/'System/Library/LaunchDaemons/com.apple.SpringBoard.plist'
    raw=source.read_bytes();job=plistlib.loads(raw)
    if job['Label']!='com.apple.SpringBoard' or job['ProgramArguments']!=['/System/Library/CoreServices/SpringBoard.app/SpringBoard']:
        raise ValueError('shipped SpringBoard launch shape changed')
    bootstrap=plistlib.loads((configuration/'launchd_bootstrap.plist').read_bytes())
    job['ProgramArguments']=['/Volumes/SystemRoot'+str(overlay)+job['ProgramArguments'][0]]
    job['RootedSimulatorPath']=True
    job['EnvironmentVariables']={**job.get('EnvironmentVariables',{}),**bootstrap['Bootstrap']['Child']}
    for key,suffix in [('StandardOutPath','stdout'),('StandardErrorPath','stderr')]:
        job[key]='/Volumes/SystemRoot'+str(data/'Library/Logs'/('SpringBoard.'+suffix))
    dest=configuration/'jobs/com.apple.SpringBoard.plist'
    dest.write_bytes(plistlib.dumps(job,sort_keys=False))
    durable_json(configuration/'migration-caller-staging.json',dict(source=str(source),source_sha256=hashlib.sha256(raw).hexdigest(),output_sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),ordinary_trigger='Original SpringBoard startup; SBDataRecoveryController chooses whether to call DMPerformMigration.',policy_preserved=True,forced_predicate=False))
