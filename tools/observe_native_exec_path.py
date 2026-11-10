#!/usr/bin/env python3
"""Bounded Linux open/read/exec observation of the existing parent descendants.

This observes Linux syscall boundaries only. It does not infer mldr_path RPC
output or a Darwin wrapper's internal operations from matching path strings.
"""
import hashlib
import copy
import json
import os
from pathlib import Path
import signal
import subprocess
import time


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def identity(pid):
    root=Path('/proc',str(pid))
    raw=(root/'stat').read_text();fields=raw[raw.rindex(')')+2:].split()
    return dict(pid=pid,birth=fields[19],namespace=os.readlink(root/'ns/pid'))


def mapped_provider_files(process_root, maps, host_paths):
    """Hash actual mapped paths through this process's root, including prefixes.

    A matching basename selects a witness; the recorded content hash, rather
    than that name, determines whether it matches an installed provider.
    """
    names={Path(path).name for path in host_paths.values()}
    files={}
    for line in maps.splitlines():
        fields=line.split(None,5)
        if len(fields)==6 and fields[5].startswith('/') and Path(fields[5]).name in names:
            files[fields[5]]=digest(Path(process_root)/fields[5].lstrip('/'))
    return files


def tasks_untraced(target):
    try:
        now=identity(target['pid'])
    except FileNotFoundError:return dict(target,absent=True)
    if now!=target:raise RuntimeError('trace target lifetime/namespace changed')
    states={}
    for task in Path('/proc',str(target['pid']),'task').iterdir():
        status=(task/'status').read_text()
        states[task.name]=next(int(l.split()[1]) for l in status.splitlines() if l.startswith('TracerPid:'))
    if any(states.values()):raise RuntimeError('trace task remains attached')
    return dict(target,tasks=states)


class Trace:
    def __init__(self,targets,out,executable='/usr/bin/strace',pin=None):
        self.targets=[identity(pid) for pid in targets]
        if not self.targets:raise ValueError('no authenticated parent trace targets')
        self.out=Path(out);self.out.mkdir(parents=True,exist_ok=False)
        self.executable=executable;actual=digest(executable)
        if pin is not None and actual!=pin:raise ValueError('strace executable differs from qualification')
        self.pin=actual;self.finished=False
        self.command=[executable,'-f','-ttt','-s','2048','-yy','-e',
            'trace=open,openat,read,execve,execveat,clone,clone3,fork,vfork,exit,exit_group',
            '-o',str(self.out/'syscalls.log')]
        for target in self.targets:
            tasks_untraced(target)
            self.command+=['-p',str(target['pid'])]
        self.started=time.monotonic()
        self.err=(self.out/'strace.stderr').open('xb')
        self.child=subprocess.Popen(self.command,stdout=subprocess.DEVNULL,stderr=self.err)
        self.tracer=identity(self.child.pid)
        deadline=time.monotonic()+5
        try:
            while time.monotonic()<deadline:
                if self.child.poll() is not None:raise RuntimeError('strace exited before attachment')
                statuses=[Path('/proc',str(t['pid']),'status').read_text() for t in self.targets]
                if all(any(l.startswith('TracerPid:') and int(l.split()[1])==self.child.pid for l in s.splitlines()) for s in statuses):break
                time.sleep(.01)
            else:raise RuntimeError('strace attachment readiness deadline')
        except BaseException:
            self.finish();raise

    def finish(self):
        if self.finished:return
        attached=[]
        for directory in Path('/proc').iterdir():
            if not directory.name.isdigit():continue
            try:
                status=(directory/'status').read_text()
                if any(l.startswith('TracerPid:') and int(l.split()[1])==self.child.pid for l in status.splitlines()):
                    attached.append(identity(int(directory.name)))
            except FileNotFoundError:continue
        if self.child.poll() is None:
            if identity(self.child.pid)!=self.tracer:raise RuntimeError('strace lifetime changed')
            self.child.send_signal(signal.SIGINT)
        try:code=self.child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            raise RuntimeError('strace detach/reap deadline; restoration refused')
        finally:self.err.close()
        detached=[tasks_untraced(t) for t in {t['pid']:t for t in self.targets+attached}.values()]
        receipt=dict(command=self.command,exit_code=code,elapsed_seconds=time.monotonic()-self.started,
            executable_sha256=self.pin,targets=self.targets,detached=detached,reaped=True,
            stdout='DEVNULL',stderr_sha256=digest(self.out/'strace.stderr'),
            trace_sha256=digest(self.out/'syscalls.log') if (self.out/'syscalls.log').exists() else None)
        (self.out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        self.finished=True


def start_capture(r,host_paths):
    """Called after candidate-start, before load-original; explicit route only."""
    import plistlib
    out=r.OUT
    installed={n:digest(p) for n,p in host_paths.items()}
    r.save('exec-installed-host',installed)
    plist=r.PREPARED/'configuration/parent-job.plist'
    r.save('exec-parent-input',dict(path=str(plist),sha256=digest(plist),plist=plistlib.loads(plist.read_bytes())))
    images={n:dict(path=str(r.RT/n),sha256=digest(r.RT/n),uid=os.geteuid(),namespace=os.readlink('/proc/self/ns/mnt'))
        for n in ('sbin/launchd_sim_trampoline','sbin/launchd_sim')}
    if images['sbin/launchd_sim_trampoline']['sha256']!='793d78bfdb8897256fc6161227af4d1de2e194a431082fa96d7eba0192b7e5c3':
        raise ValueError('original trampoline differs')
    r.save('exec-live-access',images)
    targets=[];mapped=[]
    for row in r.processes():
        if row['comm'] not in ('mldr','darlingserver'):continue
        maps=Path('/proc',str(row['pid']),'maps').read_text()
        files=mapped_provider_files(Path('/proc',str(row['pid']),'root'),maps,host_paths)
        mapped.append(dict(identity=identity(row['pid']),maps=maps,files=files))
        targets.append(row['pid'])
    r.save('exec-mapped-parents',mapped)
    direct=os.environ.get('XSIM_EXEC_SELECTED_OPEN')=='1'
    if direct and os.environ.get('XSIM_EXEC_STRACE_SHA256'):
        raise ValueError('incompatible dual tracing requested')
    if direct:
        if hasattr(r,'USER_WATCH_THREAD'):raise ValueError('incompatible debugger watcher')
        trace_out=r.OUT/'selected-open'
        r.EXEC_TRACE=DirectTrace(targets,trace_out,os.fsencode(images['sbin/launchd_sim_trampoline']['path']))
        r.save('exec-trace-ready',dict(targets=r.EXEC_TRACE.targets,command=r.EXEC_TRACE.command))
        return
    pin=os.environ.get('XSIM_EXEC_STRACE_SHA256')
    if not pin:raise RuntimeError('qualified strace pin required')
    trace_out=r.DATA/'native-parent-exec-path-20261030-r30'/r.OUT.name/'exec-trace'
    r.EXEC_TRACE=Trace(targets,trace_out,pin=pin)
    if (r.OUT/'exec-trace').resolve()!=trace_out.resolve():
        (r.OUT/'exec-trace').symlink_to(trace_out)
    r.save('exec-trace-ready',dict(targets=r.EXEC_TRACE.targets,command=r.EXEC_TRACE.command))

# Opt-in direct selected-open control. The default Trace above stays strace.
import ctypes
import errno
import struct
import sys

_LIBC=ctypes.CDLL(None,use_errno=True)
_LIBC.ptrace.restype=ctypes.c_long
_LIBC.ptrace.argtypes=(ctypes.c_uint,ctypes.c_int,ctypes.c_void_p,ctypes.c_void_p)


def _ptrace(request,pid,address=0,data=0):
    ctypes.set_errno(0)
    result=_LIBC.ptrace(request,pid,address,data)
    error=ctypes.get_errno()
    if result==-1 and error:raise OSError(error,os.strerror(error))
    return result


def decode_syscall_info(raw,size):
    """Linux x86_64 ptrace_syscall_info; validate returned union extent first."""
    if not 24<=size<=len(raw):raise RuntimeError('short or unsupported syscall info extent')
    op=raw[0];required={1:80,2:33}.get(op)
    if required is None:raise RuntimeError('syscall info unavailable op%d'%op)
    if size<required:raise RuntimeError('short syscall info extent for op%d'%op)
    arch=struct.unpack_from('<I',raw,4)[0]
    if arch!=0xc000003e:raise RuntimeError('non-x86_64 syscall')
    ip,sp=struct.unpack_from('<QQ',raw,8)
    row=dict(op=op,arch=arch,ip=ip,sp=sp,returned_size=size,buffer_size=len(raw),raw_hex=bytes(raw[:size]).hex())
    if op==1:
        number,*args=struct.unpack_from('<7Q',raw,24);row.update(number=number,args=args)
    else:
        if raw[32] not in (0,1):raise RuntimeError('invalid syscall error flag')
        row.update(result=struct.unpack_from('<q',raw,24)[0],is_error=raw[32])
    return row


def bounded_pathname(read,address,limit=4096):
    """A short read is a complete path only if its NUL was actually observed."""
    if address<=0 or not 0<limit<=4096:raise RuntimeError('invalid pathname pointer or bound')
    raw=read(address,limit)
    if len(raw)>limit:raise RuntimeError('pathname read exceeds bound')
    end=raw.find(b'\0')
    if end<0:raise RuntimeError('unterminated or short pathname read')
    return dict(pointer=address,path_hex=raw[:end].hex(),raw_hex=raw[:end+1].hex(),
                nul_observed=True,read_bytes=len(raw),limit=limit)


def component_visibility(pid,path):
    """Resolve bounded components from a held process root using observer creds.

    O_PATH descriptors keep traversal under that root, including absolute links.
    This is observer access, never an impersonation of the child's fs credentials.
    """
    if not path.startswith(b'/') or b'\0' in path:raise ValueError('absolute path required')
    root=os.open('/proc/%d/root'%pid,os.O_PATH|os.O_DIRECTORY)
    stack=[root];pending=path.split(b'/');rows=[];links=0
    try:
        while pending:
            part=pending.pop(0)
            if part in (b'',b'.'):continue
            if part==b'..':
                if len(stack)>1:os.close(stack.pop())
                continue
            row=dict(component_hex=part.hex(),depth=len(stack)-1)
            rows.append(row)
            if len(rows)>256:raise RuntimeError('component bound')
            try:
                fd=os.open(part,os.O_PATH|os.O_NOFOLLOW,dir_fd=stack[-1])
                s=os.fstat(fd)
                row.update(mode=s.st_mode,uid=s.st_uid,gid=s.st_gid,device=s.st_dev,inode=s.st_ino,
                    fdinfo=Path('/proc/self/fdinfo',str(fd)).read_text())
                import stat
                if stat.S_ISLNK(s.st_mode):
                    target=os.readlink(part,dir_fd=stack[-1]);row['symlink_hex']=target.hex()
                    os.close(fd);links+=1
                    if links>40:raise RuntimeError('symlink bound')
                    if target.startswith(b'/'):
                        while len(stack)>1:os.close(stack.pop())
                    pending=target.split(b'/')+pending
                else:stack.append(fd)
            except OSError as error:
                row.update(errno=error.errno,error=str(error));break
        return rows
    finally:
        for fd in reversed(stack):os.close(fd)


def stopped_context(tid,path,ip):
    before=identity(tid);p=Path('/proc',str(tid))
    status=(p/'status').read_text();maps=(p/'maps').read_text()
    result=dict(identity=before,tid=tid,status=status,maps=maps,mountinfo=(p/'mountinfo').read_text(),
        namespaces={n:os.readlink(p/'ns'/n) for n in ('mnt','pid','user')},
        root=os.readlink(p/'root'),cwd=os.readlink(p/'cwd'),
        observer_status=Path('/proc/self/status').read_text(),
        observation='O_PATH metadata through held child root using observer credentials; not child access checks; unheld mount and worker races remain possible',
        components=component_visibility(tid,path),ip=ip,unix_ns=time.time_ns(),monotonic_ns=time.monotonic_ns())
    result['exe']=dict(link=os.readlink(p/'exe'),sha256=digest(p/'exe'))
    try:
        with (p/'mem').open('rb',buffering=0) as memory:
            result['issuing_instruction']=dict(address=ip-2,bytes_hex=os.pread(memory.fileno(),18,ip-2).hex())
    except OSError as error:result['issuing_instruction']=dict(unavailable_errno=error.errno)
    for line in maps.splitlines():
        fields=line.split(None,5);low,high=[int(x,16) for x in fields[0].split('-')]
        if low<=ip<high:
            witness=dict(raw=line)
            try:witness['sha256']=digest(p/'map_files'/fields[0]);witness['route']='map_files'
            except OSError as error:
                witness['map_files_errno']=error.errno
                if len(fields)==6 and fields[5].startswith('/'):
                    try:
                        backing=p/'root'/fields[5].lstrip('/');s=backing.stat()
                        if s.st_ino!=int(fields[4]) or '%02x:%02x'%(os.major(s.st_dev),os.minor(s.st_dev))!=fields[3]:
                            raise RuntimeError('mapped backing inode/device differs')
                        witness.update(sha256=digest(backing),route='process-root inode/device verified')
                    except OSError as other:witness['unavailable']=str(other)
            result['issuing_mapping']=witness;break
    if identity(tid)!=before:raise RuntimeError('boundary lifetime changed')
    return result


class SelectedOpenStop:
    """One bounded selected open, fork descendants only; no instruction writes."""
    def __init__(self,targets,out,path,seconds=30):
        if sys.platform!='linux' or os.uname().machine!='x86_64':raise ValueError('Linux x86_64 required')
        if not 0<seconds<=60:raise ValueError('deadline must be within 60 seconds')
        if not path.startswith(b'/'):raise ValueError('absolute selected path required')
        self.targets=targets;self.out=Path(out);self.path=path;self.deadline=time.monotonic()+seconds
        self.live={};self.stopped=set();self.pending={};self.calls={};self.events=[];self.stop=False
        self.out.mkdir(parents=True,exist_ok=False)

    def emit(self,kind,**data):
        self.events.append(copy.deepcopy(dict(kind=kind,unix_ns=time.time_ns(),monotonic_ns=time.monotonic_ns(),**data)))
        # Readers rendezvous through this snapshot while the observer is live.
        # A truncate/rewrite exposes empty or partial JSON under I/O pressure.
        pending=self.out/'events.json.tmp'
        pending.write_text(json.dumps(self.events,indent=2)+'\n')
        pending.replace(self.out/'events.json')

    def wait(self,deadline):
        while time.monotonic()<deadline:
            for tid in list(self.live):
                try:got,status=os.waitpid(tid,os.WNOHANG|0x40000000)
                except ChildProcessError:continue
                if got:return got,status
            time.sleep(.001)
        raise TimeoutError('direct selected-open stop deadline')

    def attach(self):
        for target in self.targets:
            if identity(target['pid'])!=target:raise RuntimeError('attach lifetime changed')
            tasks_untraced(target)
            status=Path('/proc',str(target['pid']),'status').read_text()
            if any(line.startswith('State:') and line.split()[1] in ('T','t') for line in status.splitlines()):
                raise RuntimeError('attach-time target already stopped')
            for task in Path('/proc',str(target['pid']),'task').iterdir():
                tid=int(task.name);expected=identity(tid)
                _ptrace(0x4206,tid,data=1|2|4|8|16)
                self.live[tid]=expected;_ptrace(0x4207,tid)
        while set(self.live)!=self.stopped:
            tid,status=self.wait(min(self.deadline,time.monotonic()+3))
            if not os.WIFSTOPPED(status) or status>>16!=128:raise RuntimeError('unexpected attach-time stop')
            if identity(tid)!=self.live[tid]:raise RuntimeError('attach birth changed')
            self.stopped.add(tid)
        self.emit('ready',targets=self.targets,tasks=self.live)
        (self.out/'ready').touch()
        for tid in list(self.stopped):self.resume(tid)

    def resume(self,tid,signo=0):
        _ptrace(24,tid,data=signo);self.stopped.discard(tid);self.pending.pop(tid,None)

    def syscall(self,tid):
        value=ctypes.create_string_buffer(128)
        size=_ptrace(0x420e,tid,128,ctypes.addressof(value))
        info=decode_syscall_info(value.raw,size);op=info['op'];ip=info['ip']
        if op==1:
            number=info['number'];args=info['args']
            if number not in (2,257):return
            address=args[0] if number==2 else args[1]
            with open('/proc/%d/mem'%tid,'rb',buffering=0) as mem:
                pathname=bounded_pathname(lambda pointer,count:os.pread(mem.fileno(),count,pointer),address)
            path=bytes.fromhex(pathname['path_hex'])
            if path!=self.path:return
            if tid in self.calls:raise RuntimeError('selected entry order violation')
            self.calls[tid]=dict(number=number,args=args,path_pointer=address,pathname=pathname,syscall_info=info,
                path_hex=path.hex(),dirfd=None if number==2 else ctypes.c_int(args[0]).value,
                flags=args[1] if number==2 else args[2],entry=stopped_context(tid,path,ip))
            self.emit('selected-entry',tid=tid,**self.calls[tid])
        elif op==2 and tid in self.calls:
            call=self.calls.pop(tid);result=info['result']
            self.emit('selected-return',tid=tid,call=call,result=result,syscall_info=info,errno=-result if -4095<=result<0 else 0,
                context=stopped_context(tid,self.path,ip));self.stop=True
        elif op not in (1,2):raise RuntimeError('syscall info unavailable size%d op%d'%(size,op))

    def run(self):
        try:
            self.attach()
            while not self.stop and self.live:
                tid,status=self.wait(self.deadline)
                if os.WIFEXITED(status) or os.WIFSIGNALED(status):
                    self.emit('terminal',tid=tid,status=status);self.live.pop(tid);continue
                self.stopped.add(tid);sig=os.WSTOPSIG(status);event=status>>16
                if event in (1,2,3):
                    child=ctypes.c_ulonglong();_ptrace(0x4201,tid,data=ctypes.addressof(child))
                    self.live[child.value]=identity(child.value);self.discovered_child(tid,child.value);self.emit('descendant',tid=tid,child=self.live[child.value])
                elif event==4:self.emit('exec',tid=tid,identity=identity(tid))
                elif event==128:
                    if sig!=signal.SIGTRAP:raise RuntimeError('group stop requires separate qualification')
                elif sig==signal.SIGTRAP|0x80:self.syscall(tid)
                else:
                    self.pending[tid]=sig;self.emit('signal',tid=tid,signal=sig)
                if not self.stop:self.resume(tid,self.pending.get(tid,0))
        finally:self.finish()

    def finish(self):
        deadline=time.monotonic()+3
        for tid in set(self.live)-self.stopped:
            try:_ptrace(0x4207,tid)
            except ProcessLookupError:pass
        while set(self.live)-self.stopped:
            tid,status=self.wait(deadline)
            if os.WIFSTOPPED(status):
                self.stopped.add(tid)
                if status>>16 in (1,2,3):
                    child=ctypes.c_ulonglong();_ptrace(0x4201,tid,data=ctypes.addressof(child))
                    self.live[child.value]=identity(child.value)
                    self.discovered_child(tid,child.value)
                sig=os.WSTOPSIG(status)
                if not status>>16 and sig!=(signal.SIGTRAP|0x80):self.pending[tid]=sig
            else:self.live.pop(tid)
        detached=[]
        for tid in list(self.live):
            if identity(tid)!=self.live[tid]:raise RuntimeError('detach lifetime changed')
            self.prepare_detach(tid)
            _ptrace(17,tid,data=self.pending.get(tid,0))
        # Every task must detach before an independent whole-process census.
        detached=[tasks_untraced(target) for target in self.live.values()]
        self.emit('detached',tasks=detached)
        self.live.clear();self.stopped.clear()

    def prepare_detach(self,tid):
        """Subclass cleanup while the same-birth task is still stopped."""

    def discovered_child(self,parent,child):
        """Subclass bookkeeping for inherited observer state before detach."""


def child_identity(tid):
    p=Path('/proc',str(tid))
    status=(p/'status').read_text()
    return dict(identity=identity(tid),tid=tid,
        nspid=next(l.split()[1:] for l in status.splitlines() if l.startswith('NSpid:')),
        mount_namespace=os.readlink(p/'ns/mnt'),
        exe_sha256=digest(p/'exe'),cmdline_hex=(p/'cmdline').read_bytes().hex())


def require_material_backing(expected):
    if not isinstance(expected,dict) or not expected:
        raise ValueError('nonempty material backing contract required')


def held_child_backing(tid, expected, emit):
    """Hash the same open inode we validate, while the authenticated child is held."""
    require_material_backing(expected)
    before=child_identity(tid);root=Path('/proc',str(tid))
    maps=(root/'maps').read_text();result={}
    context=dict(child=before,links={},mountinfo={})
    for name in ('root','cwd','ns/pid','ns/mnt','ns/user'):
        try:context['links'][name]=os.readlink(root/name)
        except OSError as error:context['links'][name]=dict(error=str(error))
    for view in ('self',str(tid)):
        context['mountinfo'][view]=Path('/proc',view,'mountinfo').read_text()
    emit('backing-context',**context)
    for path,pin in expected.items():
        rows=[line for line in maps.splitlines() if len(line.split(None,5))==6 and line.split(None,5)[5]==path]
        if not rows:raise RuntimeError('expected child mapping absent')
        attempts=[];verified=None
        for candidate in (root/'map_files'/rows[0].split()[0],root/'root'/path.lstrip('/')):
            receipt=dict(candidate=str(candidate),rows=rows,expected_sha256=pin)
            try:
                with candidate.open('rb') as stream:
                    fd=stream.fileno();stat=os.fstat(fd)
                    def fields(st):
                        return dict(device=st.st_dev,inode=st.st_ino,mode=st.st_mode,size=st.st_size,
                                    mtime_ns=st.st_mtime_ns,ctime_ns=st.st_ctime_ns)
                    receipt.update(fd_target=os.readlink('/proc/self/fd/%d'%fd),before=fields(stat),
                        fdinfo=Path('/proc/self/fdinfo/%d'%fd).read_text())
                    h=hashlib.sha256()
                    for block in iter(lambda:stream.read(1024*1024),b''):h.update(block)
                    receipt['sha256']=h.hexdigest();receipt['after']=fields(os.fstat(fd))
                    receipt['child_after']=child_identity(tid)
                    if receipt['before']!=receipt['after'] or before!=receipt['child_after']:
                        raise RuntimeError('child backing lifetime changed')
                    if h.hexdigest()!=pin:raise RuntimeError('expected child mapping hash mismatch')
                    if any(int(row.split()[4])!=stat.st_ino for row in rows):
                        raise RuntimeError('child mapping backing inode mismatch')
                    device=(os.major(stat.st_dev),os.minor(stat.st_dev))
                    map_devices={tuple(int(v,16) for v in row.split()[3].split(':')) for row in rows}
                    if map_devices!={device}:
                        mount_id=next((line.split()[1] for line in receipt['fdinfo'].splitlines() if line.startswith('mnt_id:')),None)
                        joined={view:[line for line in raw.splitlines() if line.split()[0]==mount_id]
                                for view,raw in context['mountinfo'].items()}
                        receipt['mount_translation']=joined
                        if any(len(lines)!=1 for lines in joined.values()):
                            raise RuntimeError('backing mount translation absent or ambiguous')
                        devices={tuple(map(int,lines[0].split()[2].split(':'))) for lines in joined.values()}
                        if devices!=map_devices or len(devices)!=1:
                            raise RuntimeError('backing mount device inconsistent')
                        for lines in joined.values():
                            mountpoint=lines[0].split()[4]
                            if not Path(path).is_relative_to(mountpoint):
                                raise RuntimeError('backing path outside descriptor mount')
                    verified=dict(sha256=h.hexdigest(),rows=rows,descriptor=receipt)
            except (OSError,RuntimeError) as error:
                receipt['error']=str(error)
            attempts.append(receipt);emit('backing-descriptor',path=path,**receipt)
            if verified:break
        if verified is None:raise RuntimeError('no verified child backing: '+repr(attempts))
        result[path]=verified
    if child_identity(tid)!=before or (root/'maps').read_text()!=maps:
        raise RuntimeError('child backing mapping changed')
    return result


class BackingHold(SelectedOpenStop):
    """Diagnostic all-task hold; never resumes into a semantic site."""
    def resume(self, tid, signo=0):
        pass


def read_bounded_proc(directory, name, deadline, limit=16*1024*1024):
    """Read proc seq_files to EOF, with a shared deadline and byte ceiling."""
    fd=os.open(name,os.O_RDONLY,dir_fd=directory)
    try:
        chunks=[];size=0
        while True:
            if time.monotonic()>=deadline:raise TimeoutError('proc read deadline: '+name)
            block=os.read(fd,min(65536,limit-size+1))
            if not block:return b''.join(chunks).decode()
            size+=len(block)
            if size>limit:raise RuntimeError('proc read bound exceeded: '+name)
            chunks.append(block)
    finally:os.close(fd)


def consume_exact_vma_backing(pid, row, pin, producer_fd, producer_metadata,
                              expected_context, deadline, emit):
    """Independent held-descriptor consumer candidate; no pathname fallback.

    This checks a kernel map_files relation, never a generic device alias.
    Qualification of the target-only branch is deliberately separate: callers
    must not use this candidate as production authentication yet.
    """
    root=Path('/proc',str(pid));record=dict(authenticated=False,acknowledged=False,
        qualified=False,row=row,expected_sha256=pin,deadline=deadline)
    def check_deadline():
        if time.monotonic()>=deadline:raise TimeoutError('consumer inherited deadline exhausted')
    def capture():
        check_deadline()
        procfd=os.open(root,os.O_RDONLY|os.O_DIRECTORY)
        try:
            return dict(target=child_identity(pid),maps=read_bounded_proc(procfd,'maps',deadline),
                mountinfo=read_bounded_proc(procfd,'mountinfo',deadline),
                links={n:os.readlink(root/n) for n in ('ns/pid','ns/user','ns/mnt','root','cwd')},
                tasks={p.name:(p/'status').read_text() for p in (root/'task').iterdir()})
        finally:os.close(procfd)
    def descriptor(fd):
        st=os.fstat(fd)
        info=Path('/proc/self/fdinfo',str(fd)).read_text()
        mids=[l.split()[1] for l in info.splitlines() if l.startswith('mnt_id:')]
        if len(mids)!=1:raise RuntimeError('consumer descriptor mount absent/ambiguous')
        return dict(device=st.st_dev,inode=st.st_ino,size=st.st_size,mode=st.st_mode,
            mtime_ns=st.st_mtime_ns,ctime_ns=st.st_ctime_ns,mount_id=mids[0])
    def hash_fd(fd):
        h=hashlib.sha256();offset=0
        while True:
            check_deadline();block=os.pread(fd,1024*1024,offset)
            if not block:return h.hexdigest()
            offset+=len(block);h.update(block)
    try:
        record['before']=capture()
        current=record['before']
        if current!=expected_context:raise RuntimeError('consumer held lifetime/mapping/context changed')
        if not current['tasks'] or any('TracerPid:\t'+str(os.getpid())+'\n' not in raw
                or 'State:\tt (tracing stop)' not in raw for raw in current['tasks'].values()):
            raise RuntimeError('consumer all-task stopped tracer ownership absent')
        if current['maps'].splitlines().count(row)!=1:raise RuntimeError('consumer exact VMA absent/ambiguous')
        fields=row.split(None,5)
        if len(fields)!=6 or 'x' not in fields[1] or len(pin)!=64:
            raise RuntimeError('consumer executable VMA/full pin required')
        record['producer_now']=descriptor(producer_fd)
        comparable={n:producer_metadata[n] for n in record['producer_now'] if n!='mount_id'}
        if any(record['producer_now'][n]!=v for n,v in comparable.items()):
            raise RuntimeError('consumer producer descriptor changed')
        origin=root/'map_files'/fields[0];record['origin']=str(origin)
        # The exact live kernel entry, never a root/path/hash fallback.
        fd=os.open(origin,os.O_RDONLY)
        try:
            record['reopened']=descriptor(fd)
            record['producer_sha256']=hash_fd(producer_fd)
            record['reopened_sha256']=hash_fd(fd)
            if record['producer_now']!=record['reopened']:
                raise RuntimeError('consumer distinct backing object or mount')
            if record['producer_sha256']!=pin or record['reopened_sha256']!=pin:
                raise RuntimeError('consumer full-image digest mismatch')
            if record['reopened']['inode']!=int(fields[4]):raise RuntimeError('consumer VMA inode mismatch')
            mid=record['reopened']['mount_id']
            record['target_mount_rows']=[l for l in current['mountinfo'].splitlines() if l.split()[0]==mid]
            if len(record['target_mount_rows'])!=1:
                raise RuntimeError('consumer target mount absent/ambiguous')
            device=tuple(int(n,16) for n in fields[3].split(':'))
            mount_device=tuple(map(int,record['target_mount_rows'][0].split()[2].split(':')))
            if device!=mount_device:raise RuntimeError('consumer target mount/VMA device mismatch')
            record['reopened_after']=descriptor(fd)
            record['producer_after']=descriptor(producer_fd)
            record['after']=capture()
            if record['after']!=current or record['producer_after']!=record['producer_now'] or record['reopened_after']!=record['reopened']:
                raise RuntimeError('consumer end lifetime/mapping/descriptor changed')
            check_deadline()
            record['relation_validated']=True
            record['refusal']='target-only acceptance controls incomplete; no production branch enabled'
        finally:
            os.close(fd);record['reopened_closed']=True
    except (OSError,RuntimeError,TimeoutError,ValueError) as error:
        record.update(relation_validated=False,error=repr(error),errno=getattr(error,'errno',None))
    finally:emit('independent-backing-consumer',receipt=record)
    return record


def measure_exact_vma_backing(pid, path, pin, out, seconds=15, vma=None):
    """Retain an exact kernel map_files experiment, never grant identity.

    The legacy held_child_backing contract remains unchanged. Successful opens
    alone do not qualify a target-only overlay alias or an executed ABI.
    """
    from contextlib import ExitStack
    if not path.startswith('/') or len(pin)!=64:
        raise ValueError('absolute image and full digest required')
    hold=BackingHold([identity(pid)],out,b'/unused-backing-diagnostic',seconds)
    root=Path('/proc',str(pid));receipt=dict(authenticated=False,acknowledged=False,
        executed_abi=False,deadline=hold.deadline,descriptors=[],interfaces=[])
    def context():
        result={}
        for view in ('self',str(pid)):
            base=Path('/proc',view)
            result[view]=dict(maps=(base/'maps').read_text(),mountinfo=(base/'mountinfo').read_text(),
                status=(base/'status').read_text(),links={n:os.readlink(base/n) for n in
                    ('ns/pid','ns/user','ns/mnt','root','cwd')})
        result['ptrace_scope']=Path('/proc/sys/kernel/yama/ptrace_scope').read_text()
        result['target']=child_identity(pid)
        result['tasks']={p.name:(p/'status').read_text() for p in (root/'task').iterdir()}
        return result
    def metadata(fd):
        st=os.fstat(fd)
        return dict(device=st.st_dev,inode=st.st_ino,size=st.st_size,mode=st.st_mode,
            mtime_ns=st.st_mtime_ns,ctime_ns=st.st_ctime_ns,
            fdinfo=Path('/proc/self/fdinfo',str(fd)).read_text(),
            link=os.readlink('/proc/self/fd/'+str(fd)))
    try:
        hold.attach()
        receipt['before']=context()
        tasks=receipt['before']['tasks']
        if set(map(int,tasks))!=hold.stopped:raise RuntimeError('task inventory changed')
        if any('TracerPid:\t'+str(os.getpid())+'\n' not in raw for raw in tasks.values()):
            raise RuntimeError('all-task tracer ownership absent')
        rows=[line for line in receipt['before'][str(pid)]['maps'].splitlines()
              if len(line.split(None,5))==6 and line.split(None,5)[5]==path and 'x' in line.split()[1]]
        if vma is not None:rows=[line for line in rows if line.split()[0]==vma]
        receipt.update(path=path,expected_sha256=pin,rows=rows,selected_vma=vma)
        if len(rows)!=1:raise RuntimeError('exact executable VMA absent/ambiguous')
        row=rows[0].split(None,5);entry=root/'map_files'/row[0]
        with ExitStack() as stack:
            held_descriptors=[]
            for role in ('producer','independent-reopen'):
                item=dict(role=role,operation='open exact map_files',path=str(entry))
                receipt['descriptors'].append(item)
                try:stream=stack.enter_context(entry.open('rb'))
                except OSError as error:
                    item.update(errno=error.errno,error=str(error));raise
                fd=stream.fileno();held_descriptors.append(fd);item['before']=metadata(fd)
                h=hashlib.sha256()
                for block in iter(lambda:stream.read(1024*1024),b''):
                    if time.monotonic()>=hold.deadline:raise TimeoutError('backing deadline')
                    h.update(block)
                item.update(sha256=h.hexdigest(),after=metadata(fd))
                if any(item['before'][n]!=item['after'][n] for n in
                       ('device','inode','size','mode','mtime_ns','ctime_ns','link')):
                    raise RuntimeError('descriptor changed')
                if h.hexdigest()!=pin or item['before']['inode']!=int(row[4]):
                    raise RuntimeError('image digest/inode mismatch')
                mount_id=next(l.split()[1] for l in item['before']['fdinfo'].splitlines() if l.startswith('mnt_id:'))
                item['mount_rows']={view:[l for l in receipt['before'][view]['mountinfo'].splitlines()
                    if l.split()[0]==mount_id] for view in ('self',str(pid))}
            # A child probes setns without changing the controller's namespace/root.
            # Namespace and root descriptors stay held until the child is reaped.
            targetproc=os.open(root,os.O_RDONLY|os.O_DIRECTORY);stack.callback(os.close,targetproc)
            ns=stack.enter_context((root/'ns/mnt').open('rb'))
            receipt['namespace_handle']=dict(device=os.fstat(ns.fileno()).st_dev,inode=os.fstat(ns.fileno()).st_ino)
            rootfd=os.open(root/'root',os.O_RDONLY|os.O_DIRECTORY);stack.callback(os.close,rootfd)
            helper_context=hold.out/'target-view-context.json'
            contextfd=os.open(helper_context,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            stack.callback(os.close,contextfd)
            readfd,writefd=os.pipe();child=os.fork()
            if child==0:
                os.close(readfd)
                try:
                    import ctypes
                    ownproc=os.open('/proc/self',os.O_RDONLY|os.O_DIRECTORY)
                    def read_proc(directory, name):
                        # proc seq_files may return short reads before EOF.
                        return read_bounded_proc(directory,name,hold.deadline)
                    libc=ctypes.CDLL(None,use_errno=True)
                    result=libc.setns(ns.fileno(),0x20000);err=ctypes.get_errno() if result else 0
                    probe=dict(operation='setns',namespace_path=str(root/'ns/mnt'),result=result,errno=err,
                        caller_namespace=os.readlink('/proc/self/ns/mnt'),root_adopted=False)
                    if result==0:
                        full=dict(before_root_mountinfo=read_proc(ownproc,'mountinfo'),
                            before_root_link=os.readlink('root',dir_fd=ownproc))
                        os.fchdir(rootfd);os.chroot('.');os.chdir('/')
                        probe['root_adopted']=True
                        with os.fdopen(os.open('map_files/'+row[0],os.O_RDONLY,dir_fd=targetproc),'rb') as targetstream:
                            fd=targetstream.fileno();st=os.fstat(fd)
                            probe['target_descriptor']=dict(device=st.st_dev,inode=st.st_ino,size=st.st_size,
                                sha256=hashlib.sha256(targetstream.read(16*1024*1024+1)).hexdigest(),
                                origin='held target proc dirfd/map_files/'+row[0],
                                fdinfo=read_proc(ownproc,'fdinfo/'+str(fd)))
                            end=os.fstat(fd)
                            probe['descriptor_stable']=all(getattr(st,n)==getattr(end,n) for n in
                                ('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns'))
                            # Read only the descriptor's joined mount row to bound pipe output.
                            raw=read_proc(ownproc,'mountinfo')
                            full.update(after_root_mountinfo=raw,
                                after_root_link=os.readlink('root',dir_fd=ownproc),
                                target_maps=read_proc(targetproc,'maps'),
                                target_mountinfo=read_proc(targetproc,'mountinfo'))
                            encoded=json.dumps(full,indent=2).encode()
                            while encoded:
                                count=os.write(contextfd,encoded);encoded=encoded[count:]
                            mid=next(l.split()[1] for l in probe['target_descriptor']['fdinfo'].splitlines() if l.startswith('mnt_id:'))
                            probe['target_mount_rows']=[l for l in raw.splitlines() if l.split()[0]==mid]
                    os.write(writefd,json.dumps(probe).encode())
                except BaseException as error:
                    os.write(writefd,json.dumps(dict(operation='target-view probe',error=repr(error),
                        errno=getattr(error,'errno',None))).encode())
                finally:os._exit(0)
            os.close(writefd)
            try:
                while True:
                    got,status=os.waitpid(child,os.WNOHANG)
                    if got:break
                    if time.monotonic()>=hold.deadline:
                        os.kill(child,signal.SIGKILL);os.waitpid(child,0)
                        raise TimeoutError('target-view child deadline')
                    time.sleep(.001)
                receipt['interfaces'].append(json.loads(os.read(readfd,65536)))
                receipt['helper_wait_status']=status
                receipt['target_view_context_path']=str(helper_context)
            finally:os.close(readfd)
            receipt['after']=context()
            for name in ('target',):
                if receipt['before'][name]!=receipt['after'][name]:raise RuntimeError('held lifetime changed')
            for name in ('maps','mountinfo','links'):
                if receipt['before'][str(pid)][name]!=receipt['after'][str(pid)][name]:
                    raise RuntimeError('held mapping/context changed')
            if receipt['before']['self']['links']!=receipt['after']['self']['links']:
                raise RuntimeError('observer namespace/root changed')
            if set(receipt['after']['tasks'])!=set(tasks):raise RuntimeError('task inventory changed')
            if time.monotonic()>=hold.deadline:raise TimeoutError('backing deadline')
            receipt['result']='diagnostic only: target-only exact VMA descriptor relation measured; acceptance controls incomplete'
            probe=receipt['interfaces'][-1]
            if probe.get('result')!=0 or 'target_descriptor' not in probe:
                receipt['result']='unavailable target-view interface: see exact operation/errno'
            else:
                descriptor=probe['target_descriptor']
                if descriptor['sha256']!=pin or descriptor['inode']!=int(row[4]) or not probe['descriptor_stable']:
                    raise RuntimeError('target-view descriptor pins differ')
                if len(probe['target_mount_rows'])!=1:
                    raise RuntimeError('target-view descriptor mount absent/ambiguous')
                receipt['target_view_descriptor_pins_match']=True
            expected=dict(target=receipt['before']['target'],
                maps=receipt['before'][str(pid)]['maps'],
                mountinfo=receipt['before'][str(pid)]['mountinfo'],
                links=receipt['before'][str(pid)]['links'],tasks=receipt['before']['tasks'])
            receipt['consumer']=consume_exact_vma_backing(pid,rows[0],pin,held_descriptors[0],
                receipt['descriptors'][0]['before'],expected,hold.deadline,hold.emit)
            receipt['exact_map_files_reopened']=True
            # Kept open through both reads and all after-context checks.
            receipt['held_through_validation']=True
    except (OSError,RuntimeError,TimeoutError,ValueError) as error:
        receipt.update(result='refused',error=repr(error),errno=getattr(error,'errno',None))
        try:receipt['failed_context']=context()
        except OSError as failure:receipt['context_error']=repr(failure)
    finally:
        receipt['descriptors_closed']=True
        try:hold.finish()
        finally:
            hold.emit('exact-vma-diagnostic',receipt=receipt)
    return receipt


class ChildOnlyOpenStop(SelectedOpenStop):
    """Opt-in fork/exec/fork boundary contract; never scan parent syscalls.

    The caller must supply the exact intermediate exec identity and a launch
    contract saying its next fork is the pre-open child. No such production
    contract currently exists for the original loader; this route is qualified
    on authored processes only.
    """
    def __init__(self,targets,out,path,contract,deadline):
        remaining=deadline-time.monotonic()
        if not 0<remaining<=60:raise ValueError('exhausted or invalid inherited deadline')
        super().__init__(targets,out,path,remaining)
        self.deadline=deadline
        self.contract=contract;self.selected=None;self.parents={};self.execs={};self.fork_events={}
        if len(targets)!=1 or contract['parent']!=targets[0]:raise ValueError('handoff parent mismatch')
        if contract['path_hex']!=path.hex():raise ValueError('handoff path mismatch')
        if contract['deadline']!=deadline:raise ValueError('handoff deadline mismatch')
        require_material_backing(contract.get('mapped_files'))
        self.emit('contract',contract=contract,deadline=deadline)

    def resume(self,tid,signo=0):
        request=24 if tid==self.selected else 7 # SYSCALL only selected; CONT others
        _ptrace(request,tid,data=signo)
        self.stopped.discard(tid);self.pending.pop(tid,None)

    def transfer(self,tid):
        if self.fork_events.get(tid)!=1:return False
        parent=self.parents.get(tid)
        if parent not in self.execs:return False
        if self.parents.get(parent)!=self.targets[0]['pid']:return False
        witness=child_identity(tid)
        expected=self.contract
        for key in ('exe_sha256','cmdline_hex','nspid','mount_namespace'):
            # NSpid is supplied by the authenticated stopped fork event rather
            # than guessed before the kernel has allocated the child PID.
            if key=='nspid':continue
            if witness[key]!=expected[key]:raise RuntimeError('child handoff '+key+' mismatch')
        if witness['identity']!=self.live[tid]:raise RuntimeError('child handoff birth mismatch')
        if witness['identity']['namespace']!=expected['parent']['namespace']:
            raise RuntimeError('child handoff PID namespace mismatch')
        if self.execs[parent]['exe_sha256']!=expected['exe_sha256'] or self.execs[parent]['cmdline_hex']!=expected['cmdline_hex']:
            raise RuntimeError('intermediate exec mismatch')
        self.selected=tid
        mapped=held_child_backing(tid,expected['mapped_files'],self.emit)
        self.emit('selection',parent=self.targets[0],intermediate=self.execs[parent],mapped_files=mapped,
            child=witness,path_hex=self.path.hex(),deadline=self.deadline,
            fork_chain=[self.targets[0]['pid'],parent,tid])
        # Keep the selected child held. Detach all unselected tasks before
        # publishing the controller rendezvous; finish() detaches before census.
        selected=self.live.pop(tid);self.stopped.remove(tid)
        try:super().finish()
        finally:self.live[tid]=selected;self.stopped.add(tid)
        self.emit('selection-ready',child=witness,deadline=self.deadline,path_hex=self.path.hex())
        (self.out/'selection-ready').touch()
        while not (self.out/'selection-consumed').exists():
            if time.monotonic()>=self.deadline:raise TimeoutError('child selection handshake deadline')
            time.sleep(.001)
        self.emit('selection-consumed',tid=tid)
        return True

    def run(self):
        try:
            self.attach()
            while not self.stop and self.live:
                tid,status=self.wait(self.deadline)
                if os.WIFEXITED(status) or os.WIFSIGNALED(status):
                    self.emit('terminal',tid=tid,status=status);self.live.pop(tid)
                    if tid==self.selected:raise RuntimeError('selected child exited before open return')
                    continue
                self.stopped.add(tid);sig=os.WSTOPSIG(status);event=status>>16
                if event in (1,2,3):
                    child=ctypes.c_ulonglong();_ptrace(0x4201,tid,data=ctypes.addressof(child))
                    self.live[child.value]=identity(child.value);self.parents[child.value]=tid;self.fork_events[child.value]=event
                    self.emit('descendant',tid=tid,child=self.live[child.value],event=event)
                elif event==4:
                    old=ctypes.c_ulonglong();_ptrace(0x4201,tid,data=ctypes.addressof(old))
                    if old.value!=tid:
                        previous=self.live.pop(old.value,None)
                        self.stopped.discard(old.value);self.pending.pop(old.value,None)
                        self.live[tid]=identity(tid)
                        self.emit('exec-migration-refused',old_tid=old.value,previous=previous,survivor=self.live[tid])
                        raise RuntimeError('exec TID migration requires separate qualification')
                    self.execs[tid]=child_identity(tid);self.emit('exec',tid=tid,witness=self.execs[tid])
                elif event==128:
                    if sig!=signal.SIGTRAP:raise RuntimeError('group stop refused')
                    if self.selected is None:self.transfer(tid)
                elif sig==signal.SIGTRAP|0x80:
                    if tid!=self.selected:raise RuntimeError('unselected syscall stop')
                    self.syscall(tid)
                    if tid in self.calls and self.contract.get('hold_entry'):
                        self.emit('entry-held',tid=tid)
                        (self.out/'entry-held').touch()
                        while not (self.out/'entry-consumed').exists():
                            if time.monotonic()>=self.deadline:raise TimeoutError('selected entry handshake deadline')
                            time.sleep(.001)
                else:
                    self.pending[tid]=sig;self.emit('signal',tid=tid,signal=sig)
                if not self.stop:self.resume(tid,self.pending.get(tid,0))
            if not self.stop:raise RuntimeError('no selected child open return')
        finally:self.finish()


class DirectTrace:
    def __init__(self,targets,out,path,seconds=30,*,contract=None,deadline=None):
        self.targets=[identity(pid) for pid in targets]
        if not self.targets:raise ValueError('no authenticated parent trace targets')
        self.out=Path(out);self.finished=False
        for target in self.targets:tasks_untraced(target)
        self.command=[sys.executable,'-B',str(Path(__file__).resolve()),'--selected-open',
            json.dumps(self.targets),str(out),os.fsdecode(path),str(seconds)]
        if contract is not None:
            if deadline is None:raise ValueError('inherited absolute deadline required')
            self.command += [json.dumps(contract),repr(deadline)]
        self.err=Path(str(out)+'.stderr').open('xb')
        self.child=subprocess.Popen(self.command,stdout=subprocess.DEVNULL,stderr=self.err)
        self.tracer=identity(self.child.pid)
        deadline=min(deadline,time.monotonic()+5) if deadline is not None else time.monotonic()+5
        try:
            while not (self.out/'ready').exists():
                if self.child.poll() is not None:raise RuntimeError('direct observer exited before readiness')
                if time.monotonic()>deadline:raise TimeoutError('direct readiness deadline')
                time.sleep(.01)
        except BaseException:self.finish();raise

    def finish(self):
        if self.finished:return
        if self.child.poll() is None:
            if identity(self.child.pid)!=self.tracer:raise RuntimeError('direct tracer lifetime changed')
            self.child.send_signal(signal.SIGINT)
        try:code=self.child.wait(timeout=5)
        except subprocess.TimeoutExpired:raise RuntimeError('direct detach/reap deadline; restoration refused')
        finally:self.err.close()
        detached=[tasks_untraced(t) for t in self.targets]
        events=json.loads((self.out/'events.json').read_text()) if (self.out/'events.json').exists() else []
        if not events or events[-1]['kind']!='detached':raise RuntimeError('direct descendant detach receipt missing')
        (self.out/'receipt.json').write_text(json.dumps(dict(command=self.command,exit_code=code,
            targets=self.targets,detached=detached,reaped=True,events_sha256=digest(self.out/'events.json')),indent=2)+'\n')
        self.finished=True
        if code:raise RuntimeError('direct observer failed; inspect retained events/stderr')


if __name__=='__main__':
    if len(sys.argv) not in (6,8) or sys.argv[1]!='--selected-open':raise SystemExit('explicit selected-open arguments required')
    control=(ChildOnlyOpenStop(json.loads(sys.argv[2]),sys.argv[3],os.fsencode(sys.argv[4]),json.loads(sys.argv[6]),float(sys.argv[7]))
        if len(sys.argv)==8 else SelectedOpenStop(json.loads(sys.argv[2]),sys.argv[3],os.fsencode(sys.argv[4]),float(sys.argv[5])))
    def interrupted(*args):
        raise InterruptedError('controller requested detach')
    signal.signal(signal.SIGINT,interrupted)
    try:control.run()
    except InterruptedError:pass
