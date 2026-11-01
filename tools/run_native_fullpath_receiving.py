#!/usr/bin/env python3
"""Owned fullpath receiving transaction with private read-only runtime exposure."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import signal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import observe_native_user_container as observer
DATA = Path('/mnt/DATA/xsim-linux-cache')
TOPIC = 'native-fullpath-private-runtime-20261030-r29'
PROVIDER = DATA / 'native-fullpath-complete-comparison-20261030-r27/provider'
PIN = '764cbe7135508d92b0fd6eb54af0c0685d944724b77f68204e29dbcffb42e06d'
OWNER = 'xsim-native-aux'
PYTHON = str(DATA / 'python/cpython-3.12.13-linux-x86_64-gnu/bin/python3')
RUNTIME = DATA / 'host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
ACCEPTED = DATA / 'native-getattrlist-common-20261026-r1/revision-2'
HOST_PATHS = {'darlingserver': '/usr/bin/darlingserver', 'dyld': '/usr/libexec/darling/usr/lib/dyld',
              'mldr': '/usr/libexec/darling/usr/libexec/darling/mldr', 'host-launchd': '/usr/libexec/darling/sbin/launchd',
              **{n: '/usr/libexec/darling/usr/lib/system/' + n for n in
                 ('libsystem_kernel.dylib', 'libsystem_pthread.dylib', 'libsystem_platform.dylib', 'libxsim_kernel.dylib')}}


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def verify_provider(provider=PROVIDER, pin=PIN):
    if pin != PIN:
        raise ValueError('wrong receiving provider pin')
    from tools.build_getattrlist_resource_identifier import verify
    manifest = verify(Path(provider), pin)
    if len(manifest['files']) != 846:
        raise ValueError('complete 846-file provider required')
    return manifest



def choose_prefix(root=DATA):
    for suffix in ['', *('-'+str(n) for n in range(1,1000))]:
        p=Path(root)/('fp28p'+suffix)
        if not p.exists() and not p.is_symlink():
            return p
    raise ValueError('no unused owned fp28p prefix')

def entry(path):
    p = Path(path)
    s = p.lstat()
    result = dict(mode=s.st_mode, uid=s.st_uid, gid=s.st_gid, mtime_ns=s.st_mtime_ns,
                  inode=s.st_ino, device=s.st_dev)
    if p.is_symlink():
        result['link'] = os.readlink(p)
    elif p.is_file():
        result['sha256'] = sha(p)
    return result


def state():
    """Read accepted state independently of the candidate rollback manifest."""
    providers = {n: entry(p) for n, p in HOST_PATHS.items()}
    trees = {}
    for p in [DATA / 'gc2p', *(ACCEPTED / n for n in ('overlay', 'device', 'configuration'))]:
        trees[str(p)] = {str(q.relative_to(p)): entry(q) for q in [p, *sorted(p.rglob('*'))]}
    traced = []
    active = []
    for p in Path('/proc').iterdir():
        if not p.name.isdigit():
            continue
        try:
            status = (p / 'status').read_text()
            tracer = next(int(l.split()[1]) for l in status.splitlines() if l.startswith('TracerPid:'))
            comm = (p / 'comm').read_text().strip()
            if tracer:
                traced.append(dict(pid=int(p.name), tracer=tracer))
            if comm in ('darlingserver', 'mldr', 'gdb'):
                active.append(dict(pid=int(p.name), comm=comm))
        except FileNotFoundError:
            pass
    return dict(providers=providers, trees=trees, mounts=Path('/proc/self/mountinfo').read_text(), traced=traced, active=active)


def process_census(proc=Path('/proc')):
    """Read every task in this PID namespace, preserving zombie and tracer facts."""
    namespace=os.readlink(proc/'self/ns/pid')
    rows=[]
    for directory in proc.iterdir():
        if not directory.name.isdigit():continue
        try:
            raw=(directory/'stat').read_text();fields=raw[raw.rindex(')')+2:].split()
            tasks=[]
            for task in (directory/'task').iterdir():
                status=(task/'status').read_text()
                tracer=next(int(l.split()[1]) for l in status.splitlines() if l.startswith('TracerPid:'))
                tasks.append(dict(tid=int(task.name),tracer=tracer))
            again=(directory/'stat').read_text();f=again[again.rindex(')')+2:].split()
            if fields[19]!=f[19]:raise RuntimeError('census lifetime changed')
            rows.append(dict(pid=int(directory.name),birth=fields[19],state=f[0],
                comm=(directory/'comm').read_text().strip(),tasks=tasks))
        except FileNotFoundError:continue
    return dict(namespace=namespace,rows=rows)


def quiet_barrier(output=None, expected_namespace=None):
    census=process_census()
    if expected_namespace is not None and census['namespace']!=expected_namespace:
        raise RuntimeError('owner PID namespace changed')
    census['zombies']=[r for r in census['rows'] if r['state']=='Z']
    census['live']=[r for r in census['rows'] if r['state']!='Z' and r['comm'] in ('darlingserver','mldr','gdb','strace')]
    census['traced']=[r for r in census['rows'] if any(t['tracer'] for t in r['tasks'])]
    if output is not None:write(output,census)
    if census['live'] or census['traced']:
        raise RuntimeError('owner not quiet/untraced; provider writes refused')
    return census


def restore_providers(before,bundle,barrier):
    for name,path in HOST_PATHS.items():
        barrier() # protects content AND metadata writes independently
        original=before['providers'][name]
        if sha(path)!=original['sha256']:
            Path(path).write_bytes((Path(bundle)/name).read_bytes())
        os.chmod(path,original['mode'])
        os.chown(path,original['uid'],original['gid'])
        os.utime(path,ns=(Path(path).stat().st_atime_ns,original['mtime_ns']))


def restoration_callback(controller,unwind,barrier):
    def before_restore():
        errors=[]
        for action in (lambda:observer.finish_capture(controller),
                       lambda:controller.EXEC_TRACE.finish() if hasattr(controller,'EXEC_TRACE') else None,
                       unwind):
            try:action()
            except BaseException as error:errors.append(error)
        barrier()
        if errors:raise RuntimeError('observer/unwind failure: '+repr(errors))
    return before_restore


def compatible(before, manifest):
    names = {'host-launchd': 'host-launchd'}
    differences = {n: dict(actual=v['sha256'], expected=manifest['files'][names.get(n, n)])
                   for n, v in before['providers'].items()
                   if n != 'libxsim_kernel.dylib' and v['sha256'] != manifest['files'][names.get(n, n)]}
    if differences:
        raise ValueError('unrelated installed provider differences: ' + json.dumps(differences, sort_keys=True))
    if before['active'] or before['traced']:
        raise ValueError('owner is not quiet/untraced')


def runtime_access(path=RUNTIME / 'usr/libexec/lsd'):
    try:
        with Path(path).open('rb') as f:
            f.read(1)
    except OSError as e:
        return dict(path=str(path), errno=e.errno, error=str(e), usable=False)
    return dict(path=str(path), errno=0, usable=True)



def decode_packed(data, capacity=1084):
    """Validate the measured request's returned attributes; type stays measured."""
    import struct
    if capacity!=1084 or len(data)!=capacity:
        raise ValueError('truncated or unexpected packed capacity')
    length,common,volume,directory,file,fork=struct.unpack_from('<6I',data)
    if not 40<=length<=capacity or length%4 or (common,volume,directory,file,fork)!=(0x88000008,0,0,0,0):
        raise ValueError('invalid packed length/returned mask')
    invalid,objtype,offset,size=struct.unpack_from('<IIiI',data,24)
    start=32+offset
    if invalid or start!=40 or size<2 or start+size>length:
        raise ValueError('invalid DEVID slot or fullpath reference')
    path=data[start:start+size]
    if path[-1:]!=b'\0' or b'\0' in path[:-1] or not path.startswith(b'/') or any(data[start+size:length]):
        raise ValueError('invalid fullpath NUL/padding')
    return dict(length=length,returned_attrs=common,devid_valid=False,invalid_slot=invalid,
                object_type=objtype,fullpath=path[:-1].decode('utf-8',errors='strict'))

def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2) + '\n')


def compare_restoration(before, after):
    if before != after:
        raise RuntimeError('independent accepted-state comparison mismatch')


def owned_daemon(pid, birth, target, executable_pin):
    from tools.run_native_lsd_resource_identifier import processes
    rows = [row for row in processes() if row['pid'] == pid]
    if len(rows) != 1 or rows[0]['start'] != str(birth):
        raise ValueError('private daemon lifetime changed')
    argv = (Path('/proc') / str(pid) / 'cmdline').read_bytes().split(b'\0')
    if str(target).encode() not in argv or str(DATA/'runtime26-original-readonly.dmg').encode() not in argv:
        raise ValueError('foreign private daemon arguments')
    if sha(Path('/proc') / str(pid) / 'exe') != executable_pin:
        raise ValueError('private daemon executable differs')
    return dict(rows[0], session=os.getsid(pid), executable_sha256=executable_pin)


def guarded_run(run):
    def guarded(name, argv, timeout=120, check=True):
        if name in ('candidate-start','load-original','genuine-start','unload-original','shutdown-candidate'):
            if run('disk-floor-before-'+name,[PYTHON,str(ROOT/'tools/disk_floor.py')],30,False):
                raise RuntimeError('disk floor refused '+name)
        return run(name,argv,timeout,check)
    return guarded


def consume_child_selection(trace,contract):
    """Retain each validation attempt before acknowledging a held child."""
    import tempfile
    attempt=dict(contract=contract,validation=[],monotonic=time.monotonic(),
                 trace_directory=str(trace.out),tracer=getattr(trace,'tracer',None))
    def retain():
        attempt['acknowledged']=(trace.out/'selection-consumed').exists()
        with tempfile.NamedTemporaryFile(mode='w',prefix='consumer-attempt-',suffix='.json',
                                         dir=trace.out,delete=False) as stream:
            json.dump(attempt,stream,indent=2);stream.write('\n')
    try:
        selection=_consume_child_selection(trace,contract,attempt)
        attempt['outcome']='validated-before-ack';retain()
        if time.monotonic()>=contract['deadline']:
            raise RuntimeError('selection inherited deadline exhausted during receipt publication')
        (trace.out/'selection-consumed').touch()
        return selection
    except BaseException as error:
        attempt.update(outcome='rejected',error=str(error),error_class=type(error).__name__)
        retain()
        raise


def _consume_child_selection(trace,contract,attempt):
    """Consume only a flushed, exact production observer selection record."""
    if not (trace.out/'selection-ready').exists():raise RuntimeError('selection not ready')
    from tools.observe_native_exec_path import require_material_backing
    require_material_backing(contract.get('mapped_files'))
    raw=(trace.out/'events.json').read_text();attempt['events_raw']=raw
    attempt['events_sha256']=hashlib.sha256(raw.encode()).hexdigest()
    events=json.loads(raw)
    selection=next(e for e in reversed(events) if e['kind']=='selection')
    attempt['selection']=selection
    if selection['parent']!=contract['parent'] or selection['path_hex']!=contract['path_hex']:
        raise RuntimeError('selection parent/path mismatch')
    if selection['deadline']!=contract['deadline'] or time.monotonic()>=selection['deadline']:
        raise RuntimeError('selection inherited deadline exhausted or changed')
    chain=selection['fork_chain']
    if chain!=[contract['parent']['pid'],selection['intermediate']['tid'],selection['child']['tid']]:
        raise RuntimeError('selection child chain mismatch')
    kinds=[e['kind'] for e in events]
    first=next((i for i,e in enumerate(events) if e['kind']=='descendant' and e['tid']==chain[0] and e['child']==selection['intermediate']['identity']),None)
    middle=next((i for i,e in enumerate(events) if e['kind']=='exec' and e['witness']==selection['intermediate']),None)
    last=next((i for i,e in enumerate(events) if e['kind']=='descendant' and e['tid']==chain[1] and e['child']==selection['child']['identity']),None)
    if None in (first,middle,last) or not first<middle<last<kinds.index('selection')<kinds.index('selection-ready'):
        raise RuntimeError('selection lifecycle ordering mismatch')
    from tools.observe_native_exec_path import child_identity, held_child_backing, identity
    if child_identity(selection['child']['tid'])!=selection['child']:
        raise RuntimeError('selection child lifetime/namespace/mapping changed')
    status=Path('/proc',str(selection['child']['tid']),'status').read_text()
    if not any(l.startswith('TracerPid:') and int(l.split()[1])==trace.child.pid for l in status.splitlines()):
        raise RuntimeError('selection observer ownership changed')
    if not any(l.startswith('State:') and l.split()[1]=='t' for l in status.splitlines()):
        raise RuntimeError('selection child is not held')
    if identity(trace.child.pid)!=trace.tracer:
        raise RuntimeError('selection tracer lifetime changed')
    validation=attempt['validation']
    mapped=held_child_backing(selection['child']['tid'],contract['mapped_files'],
                              lambda kind,**row:validation.append(dict(kind=kind,**row)))
    for path,backing in mapped.items():
        previous=selection['mapped_files'][path]
        if any(backing[key]!=previous[key] for key in ('sha256','rows')) or backing['descriptor']['before']!=previous['descriptor']['before']:
            raise RuntimeError('selection mapped backing changed')
    if time.monotonic()>=contract['deadline']:
        raise RuntimeError('selection inherited deadline exhausted during backing validation')
    (trace.out/'consumer-backing.json').write_text(json.dumps(validation,indent=2)+'\n')
    return selection


def require_original_child_interface():
    raise RuntimeError('missing production pre-open handoff: no authenticated load-request to fork/exec/fork child contract; original selected-open startup refused')


def selected_open_run(run,trace):
    def bounded(name,argv,timeout=120,check=True):
        result=run(name,argv,timeout,check)
        if name=='load-original':
            observer=trace()
            observer.child.wait(timeout=35)
            observer.finish()
            raise RuntimeError('selected-open attempt closed after parent load; receiving held')
        return result
    return bounded


def relocate_runtime_links(overlay, runtime):
    old=DATA/'native-credentials-runtime-mount'/('root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot')
    changes=[]
    for p in Path(overlay).rglob('*'):
        if not p.is_symlink():continue
        target=Path(os.path.normpath(str(p.parent/os.readlink(p))))
        if target.is_relative_to(old):
            replacement=Path(runtime)/target.relative_to(old)
            before=os.readlink(p);p.unlink();p.symlink_to(os.path.relpath(replacement,p.parent))
            changes.append(dict(path=str(p),before=before,after=os.readlink(p)))
    if not changes:raise ValueError('no private runtime links relocated')
    return changes


def authenticate_image(path,expected):
    measured=sha(path)
    if measured!=expected:raise ValueError('wrong runtime DMG')
    return measured


class RuntimePaths:
    """Explicitly configure the historical runner's runtime mount path only."""
    def __init__(self,root,runtime_mount):
        self.root=Path(root);self.runtime_mount=Path(runtime_mount)
    def __truediv__(self,name):
        return self.runtime_mount if name=='native-credentials-runtime-mount' else self.root/name


def daemon_stopped(pid,birth):
    try:raw=Path('/proc',str(pid),'stat').read_text()
    except FileNotFoundError:return True
    fields=raw[raw.rindex(')')+2:].split()
    if fields[19]!=str(birth):raise ValueError('private daemon lifetime changed')
    return fields[0]=='Z'


def receiving_layout(out):
    config=DATA/TOPIC/'receiving-layout.json'
    if config.exists():
        value=json.loads(config.read_text())
        prefix=Path(value['prefix']);work=Path(value['work'])
        if value['provider_pin']!=PIN or value['owner']!=OWNER or prefix.parent!=DATA or not prefix.name.startswith('fp28p') or work.parent!=DATA/TOPIC:
            raise ValueError('foreign receiving layout')
        return prefix,work
    prefix=choose_prefix(DATA);work=DATA/TOPIC/Path(out).name
    write(config,dict(owner=OWNER,prefix=str(prefix),work=str(work),provider_pin=PIN))
    return prefix,work


def selected_open_mode(exec_path):
    selected=os.environ.get('XSIM_EXEC_SELECTED_OPEN')
    if selected not in (None,'1'):raise ValueError('invalid selected-open mode')
    if selected and (not exec_path or os.environ.get('XSIM_EXEC_STRACE_SHA256')):
        raise ValueError('incompatible dual tracing or missing explicit exec route')
    return selected=='1'


def inner(out, exec_path=False):
    if selected_open_mode(exec_path):require_original_child_interface()
    from tools import run_native_lsd_resource_identifier as r
    from tools import run_native_lsd_volume_attributes as v
    out=Path(out)
    manifest=verify_provider()
    namespace=quiet_barrier(out/'initial-quiet.json')['namespace']
    before=state();write(out/'accepted-before.json',before)
    compatible(before,manifest)
    bundle=DATA/('native-parent-exec-path-20261030-r30' if exec_path else TOPIC)/'rollback-capture'/out.name
    bundle.mkdir(parents=True)
    for name,path in HOST_PATHS.items():shutil.copy2(path,bundle/name)
    write(bundle/'accepted-metadata.json',before)
    prefix,work=receiving_layout(out)
    write(out/'prefix-choice.json',dict(prefix=str(prefix),created=False,provider_pin=PIN))
    work.mkdir(parents=True,exist_ok=True)
    build=work/'frozen-input';build.mkdir(exist_ok=True)
    if not (build/'provider').exists():(build/'provider').symlink_to(PROVIDER)
    rollback=DATA/'native-fullpath-historical-basename-20261030-r25/build-attempt2/rollback'
    if not (build/'rollback').exists():(build/'rollback').symlink_to(rollback)
    r.OUT=out;r.PREFIX=prefix;r.PREPARED=work/'prepared';r.FROZEN=build
    r.PREPARED_PROVIDER_PIN=PIN;r.PIN=sha(rollback/'snapshot.json')
    r.OLD=ACCEPTED;r.BOUNDARY=True;r.BOUNDARY_GRACE=180;r.USER_CONTAINER=True
    v.OUT=work;v.STAGE=r.PREPARED;v.PREFIX=prefix;v.BUILD=build
    v.TARGET=prefix/'mnt/DATA/xsim-linux-cache/host-runtime-mount'
    r.RT=v.TARGET/v.RUNTIME_ROOT
    r.DATA=RuntimePaths(DATA,v.TARGET)
    r.retained=lambda: state()
    r.CAPTURE=v.boundary_capture
    daemon=None
    apfs_pin=sha(v.APFS)
    prior=json.loads((v.PREVIOUS/'attempt2/original-pins.json').read_text())
    # Fresh full DMG authentication, independent of provider rollback metadata.
    r.DMG_PIN=authenticate_image(v.DMG,prior['dmg_sha256'])
    write(out/'exposure-inputs.json',dict(dmg_sha256=r.DMG_PIN,apfs_sha256=apfs_pin,prior=prior))
    raw_run=r.run
    r.run=guarded_run(raw_run)
    if selected_open_mode(exec_path):r.run=selected_open_run(r.run,lambda:r.EXEC_TRACE)
    def qualified_daemons():
        if daemon is None:return []
        if daemon_stopped(daemon['pid'],daemon['start']):
            write(out/'private-daemon-stopped.json',dict(pid=daemon['pid'],birth=daemon['start'],stopped=True))
            return []
        owned_daemon(daemon['pid'],daemon['start'],v.TARGET,apfs_pin)
        return [daemon['pid']]
    v.daemon_pids=qualified_daemons
    def prepare_observer():
        if not selected_open_mode(exec_path):
            observer.prepare_capture(r,candidate_pin=manifest['files']['libxsim_kernel_sim.dylib'])
            observer.start_capture(r)
        if exec_path:
            from tools.observe_native_exec_path import start_capture
            start_capture(r,HOST_PATHS)
    r.AFTER_START=prepare_observer
    r.AFTER_MOUNT=None
    barrier_count=0
    def barrier():
        nonlocal barrier_count
        path=out/('restore-quiet-%d.json'%barrier_count);barrier_count+=1
        return quiet_barrier(path,namespace)
    r.AFTER_MOUNT=barrier
    r.BEFORE_RESTORE=restoration_callback(r,v.unwind_layers,barrier)
    try:
        if not r.PREPARED.exists():
            v.prepare()
            write(out/'private-runtime-links.json',relocate_runtime_links(r.PREPARED/'overlay',r.RT))
        else:
            if sha(r.PREPARED/'overlay/usr/lib/system/libxsim_kernel.dylib')!=manifest['files']['libxsim_kernel_sim.dylib']:
                raise ValueError('prepared simulator provider differs')
            if (r.PREPARED/'overlay/sbin').resolve()!=r.RT/'sbin':
                raise ValueError('prepared private runtime link differs')
        # The historical helper first retains EACCES from the original bind,
        # unwinds it, and creates only the explicitly authorized private FUSE.
        try:v.expose_selected_mount()
        finally:
            matches=[row for row in r.processes() if str(v.TARGET) in row['argv'] and 'apfs-fuse' in row['argv']]
            if len(matches)>1:raise RuntimeError('ambiguous private daemon ownership')
            if matches:
                row=matches[0];daemon=owned_daemon(row['pid'],row['start'],v.TARGET,apfs_pin)
                write(out/'owned-private-daemon.json',daemon)
        exposure=json.loads((out/'selected-exposure.json').read_text())
        if exposure.get('layer')=='fuse' and daemon is None:raise RuntimeError('untracked private daemon')
        write(out/'private-mountinfo.json',dict(raw=Path('/proc/self/mountinfo').read_text(),target=str(v.TARGET)))
        r.inner()
        return 0
    finally:
        callback_error=None
        try:r.BEFORE_RESTORE()
        except BaseException as error:callback_error=error
        # Independent recovery has its own refusal barrier and reports state
        # even when the observer or historical inner runner failed.
        restore_providers(before,bundle,barrier)
        after=state();write(out/'accepted-after.json',after)
        write(out/'independent-restoration.json',dict(equal=before==after,
              timestamp_limits='atime excluded; ctime cannot be reversed; mtime compared'))
        verify_provider()
        compare_restoration(before,after)
        r.run=raw_run
        if callback_error is not None:raise callback_error


def request_mapping_probe(out, backing_only=False):
    """Bounded owned startup and live installed ABI-map qualification only.

    A missing live mapping is a measured producer interface failure. This never
    opens the separately held original-release guard or submits an original job.
    """
    from tools import observe_native_launchctl_request as request
    from tools import run_native_lsd_resource_identifier as commands
    out=Path(out);out.mkdir(exist_ok=False)
    commands.OUT=out
    run=guarded_run(commands.run)
    namespace=quiet_barrier(out/'quiet-before.json')['namespace']
    before=state();write(out/'accepted-before.json',before)
    manifest=verify_provider();compatible(before,manifest)
    prefix=DATA/'fp28p'
    if not prefix.is_dir():raise ValueError('existing fp28p absent')
    write(out/'installed-sites.json',request.semantic_request_preflight())
    target=Path(HOST_PATHS['libxsim_kernel.dylib'])
    original=target.read_bytes()
    rollback=DATA/'native-request-mapping-r39-rollback'/out.name
    rollback.mkdir(parents=True,exist_ok=False)
    (rollback/'libxsim_kernel.dylib').write_bytes(original)
    write(out/'rollback-location.json',dict(path=str(rollback/'libxsim_kernel.dylib'),sha256=sha(target)))
    installed=False
    try:
        if sha(target)!=manifest['files']['libxsim_kernel.dylib']:
            quiet_barrier(expected_namespace=namespace)
            target.write_bytes((PROVIDER/'libxsim_kernel.dylib').read_bytes());installed=True
        run('candidate-start',['env','DPREFIX='+str(prefix),'timeout','--kill-after=3','60','darling','shell','/usr/bin/id'],75)
        candidates=[]
        for proc in Path('/proc').iterdir():
            if not proc.name.isdigit():continue
            try:
                maps=(proc/'maps').read_text()
                if any(line.endswith('/sbin/launchd') and 'r-x' in line for line in maps.splitlines()):
                    candidates.append(int(proc.name))
            except FileNotFoundError:continue
        write(out/'daemon-candidates.json',candidates)
        if len(candidates)!=1:raise ValueError('unique mapped receiving launchd absent: '+repr(candidates))
        pid=candidates[0]
        write(out/'daemon-identity.json',request.capture(pid))
        if backing_only:
            from tools.observe_native_exec_path import measure_exact_vma_backing
            maps=Path('/proc',str(pid),'maps').read_text()
            paths={line.split(None,5)[5] for line in maps.splitlines()
                if len(line.split(None,5))==6 and line.endswith('/sbin/launchd') and 'x' in line.split()[1]}
            if len(paths)!=1:raise ValueError('unique daemon executable path required')
            result=measure_exact_vma_backing(pid,paths.pop(),
                request.INSTALLED_REQUEST_IMAGES['sbin/launchd'][0],out/'exact-vma-hold')
            write(out/'exact-vma-result.json',result)
            return result
        for relative in ('sbin/launchd','usr/lib/system/liblaunch.dylib'):
            row=request.authenticate_mapped_request(pid,relative)
            write(out/('mapped-'+Path(relative).name+'.json'),row)
        return dict(mapped=True,pid=pid)
    except Exception as error:
        write(out/'measured-interface.json',dict(error=repr(error),original_guard='unconditionally closed',
              controlled_authored_loads=0,semantic_attaches=0,original_loads=0))
        raise
    finally:
        run('shutdown-candidate',['env','DPREFIX='+str(prefix),'timeout','--kill-after=3','40','darling','shutdown'],55,False)
        quiet_barrier(out/'quiet-after.json',namespace)
        if installed:
            target.write_bytes(original)
            metadata=before['providers']['libxsim_kernel.dylib']
            os.chmod(target,metadata['mode']);os.chown(target,metadata['uid'],metadata['gid'])
            os.utime(target,ns=(target.stat().st_atime_ns,metadata['mtime_ns']))
        after=state();write(out/'accepted-after.json',after)
        write(out/'independent-comparison.json',{name:before[name]==after[name] for name in before})
        compare_restoration(before,after)


def recover_request_mapping(out, backup):
    """Restore only the hash-pinned adapter after an independently quiet restart."""
    out=Path(out);backup=Path(backup)
    before=json.loads((out/'accepted-before.json').read_text())
    metadata=before['providers']['libxsim_kernel.dylib']
    if sha(backup)!=metadata['sha256']:raise ValueError('recovery backup hash differs')
    quiet_barrier(out/'recovery-quiet.json')
    target=Path(HOST_PATHS['libxsim_kernel.dylib'])
    target.write_bytes(backup.read_bytes())
    os.chmod(target,metadata['mode']);os.chown(target,metadata['uid'],metadata['gid'])
    os.utime(target,ns=(target.stat().st_atime_ns,metadata['mtime_ns']))
    after=state();write(out/'recovered-state.json',after)
    comparison={name:before[name]==after[name] for name in before}
    write(out/'recovery-comparison.json',comparison)
    if not comparison['providers'] or not comparison['trees']:
        raise RuntimeError('recovery provider/tree differs')


def recovery_staging(prior):
    prior=Path(prior)
    pending=prior/'live-staging.json'
    return json.loads((pending if pending.exists() else prior/'selected-exposure.json').read_text())


def recovery(out,prior):
    out=Path(out);prior=Path(prior)
    verify_provider()
    before=json.loads((prior/'accepted-before.json').read_text())
    after=state()
    def canonical(value):
        result=dict(value)
        result['mounts']=sorted(' '.join(line.split()[2:]) for line in value['mounts'].splitlines())
        return result
    compare_restoration(canonical(before),canonical(after))
    staging=recovery_staging(prior)
    target=Path(staging['target'])
    prefix=Path(json.loads((prior/'prefix-choice.json').read_text())['prefix'])
    if prefix.parent!=DATA or not prefix.name.startswith('fp28p') or target!=prefix/'mnt/DATA/xsim-linux-cache/host-runtime-mount':raise ValueError('foreign recovery target')
    if any(line.split()[4]==str(target) for line in after['mounts'].splitlines()):raise RuntimeError('private exposure remains mounted')
    for directory in staging['created_directories']:
        path=Path(directory)
        if not path.is_relative_to(prefix):raise ValueError('foreign recovery directory')
        if path.exists():path.rmdir()
    write(out/'recovery-restoration.json',dict(equal=True,before=before,after=after,
        mount_comparison='all device/root/target/options/source fields; namespace mount/parent IDs excluded across container restart',
        daemon='previous container stopped; old namespace PIDs never signalled',
        providers_written=False,original_launches=0,
        timestamp_limits='atime excluded; ctime cannot be reversed; meaningful mtime compared'))
    verify_provider()
    return 0


def command(out, name, argv, timeout=120):
    start = time.monotonic()
    try:
        result = subprocess.run(argv, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        result = subprocess.CompletedProcess(argv,124,error.stdout or b'',error.stderr or b'')
    (out / (name + '.stdout')).write_bytes(result.stdout)
    (out / (name + '.stderr')).write_bytes(result.stderr)
    write(out / (name + '.json'), dict(command=argv, exit_code=result.returncode,
          elapsed_seconds=time.monotonic() - start, stdout_sha256=sha(out / (name + '.stdout')),
          stderr_sha256=sha(out / (name + '.stderr')), original_image_sha256=None, provider_snapshot_sha256=PIN))
    return result


def preflight(out, owner=OWNER, recover_from=None, exec_path=False):
    if owner != OWNER:
        raise ValueError('foreign owner refused')
    if selected_open_mode(exec_path) and recover_from is None:require_original_child_interface()
    verify_provider()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    initial = command(out, 'initial-state', ['docker', 'inspect', '-f', '{{json .State}}', OWNER])
    if initial.returncode or json.loads(initial.stdout)['Running']:
        raise ValueError('owned container must initially be stopped')
    started = False
    try:
        r = command(out, 'container-start', ['docker', 'start', OWNER])
        if r.returncode:
            raise RuntimeError('container start failed')
        started = True
        return command(out, 'accepted-preflight', ['docker', 'exec', '--user', 'root', *(['-e','XSIM_EXEC_SELECTED_OPEN=1'] if selected_open_mode(exec_path) else ['-e','XSIM_EXEC_STRACE_SHA256='+os.environ['XSIM_EXEC_STRACE_SHA256']] if exec_path else []), OWNER, PYTHON, '-B',
                        '/workspace/tools/run_native_fullpath_receiving.py', '--inner', '--output', str(Path('/workspace')/out.resolve().relative_to(ROOT)) if out.resolve().is_relative_to(ROOT) else str(out), *(['--recover-from',str(recover_from)] if recover_from else []), *(['--exec-path'] if exec_path else [])], 800).returncode
    finally:
        if started:
            command(out, 'container-stop', ['docker', 'stop', OWNER])
        r = command(out, 'final-state', ['docker', 'inspect', '-f', '{{json .State}}', OWNER])
        if r.returncode or json.loads(r.stdout)['Running']:
            raise RuntimeError('owned container did not stop')
        verify_provider()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inner', action='store_true')
    p.add_argument('--exec-path', action='store_true',help='explicit qualified parent syscall observation')
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--owner', default=OWNER)
    p.add_argument('--recover-from',type=Path)
    args = p.parse_args()
    if args.owner != OWNER:
        raise ValueError('foreign owner refused')
    if args.inner:return recovery(args.output,args.recover_from) if args.recover_from else inner(args.output,args.exec_path)
    return preflight(args.output,args.owner,args.recover_from,args.exec_path)


if __name__ == '__main__':
    sys.exit(main())
