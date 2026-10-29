#!/usr/bin/env python3
"""Capture the auxiliary original parent without assuming its preserved argv."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from observer_mapped_image import checked_image_site
from observe_display_backboardd_hid import census

SUFFIX = '/RuntimeRoot/sbin/launchd_sim'
DIGEST = '8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3'

def arm_spawn(call, returned):
    """Bounded original spawn caller/return; never follow or stop the child."""
    import gdb
    import struct
    pending={};count=0
    def reg(name):return int(gdb.parse_and_eval('$'+name))
    def proof(address):
        pid=gdb.selected_inferior().pid
        return checked_image_site(pid,Path(f'/proc/{pid}/maps').read_text(),SUFFIX,address,DIGEST,
                                  lambda a,n:gdb.selected_inferior().read_memory(a,n))
    class Spawn(gdb.Breakpoint):
        def __init__(self,address,phase):
            self.phase=phase
            super().__init__('*'+hex(address),type=gdb.BP_HARDWARE_BREAKPOINT)
        def stop(self):
            nonlocal count
            tid=tuple(gdb.selected_thread().ptid)
            if self.phase=='call':
                if count>=4:return False
                if tid in pending:raise RuntimeError('overlapping spawn call')
                pid=gdb.selected_inferior().pid
                row=dict(monotonic=time.monotonic(),thread=tid,rsp=reg('rsp'),output=reg('rdi'),path_address=reg('rsi'),proof=proof(call),
                         birth=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19],namespace=os.readlink(f'/proc/{pid}/ns/pid'))
                row['path']=gdb.parse_and_eval('(char*)'+str(row['path_address'])).string().split('\0',1)[0]
                pending[tid]=row
                gdb.write('PARENT_SPAWN_CALL '+json.dumps(row)+'\n')
            elif tid in pending:
                row=pending.pop(tid)
                if reg('rsp')!=row['rsp']:raise RuntimeError('spawn return stack mismatch')
                result=reg('rax')&0xffffffff
                child=struct.unpack('<i',bytes(gdb.selected_inferior().read_memory(row['output'],4)))[0] if result==0 else None
                proc=Path('/proc')/str(child)
                identity=None
                if result==0:
                    try:
                        identity=dict(pid=child,stat=(proc/'stat').read_text(),status=(proc/'status').read_text(),
                                      namespace=os.readlink(proc/'ns/pid'),argv=(proc/'cmdline').read_bytes().decode().split('\0'),maps=(proc/'maps').read_text())
                    except OSError as ex:identity=dict(pid=child,error=str(ex))
                gdb.write('PARENT_SPAWN_RETURN '+json.dumps(dict(monotonic=time.monotonic(),entry=row,proof=proof(returned),result=result,child=child,identity=identity))+'\n')
                count+=1
            return False
    Spawn(call,'call');Spawn(returned,'return')

def parent_mapping(maps):
    return next((line for line in maps.splitlines() if line.endswith(SUFFIX) and 'x' in line.split()[1]), None)

def fault_snapshot():
    import gdb
    import re
    pid=gdb.selected_inferior().pid
    maps=(Path('/proc')/str(pid)/'maps').read_text()
    rip=int(gdb.parse_and_eval('$rip'))
    line=next(l for l in maps.splitlines() if int(l.split('-')[0],16)<=rip<int(l.split()[0].split('-')[1],16))
    path=Path('/proc')/str(pid)/'root'/line.split(maxsplit=5)[5].lstrip('/')
    import hashlib
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    proof=checked_image_site(pid,maps,line.split(maxsplit=5)[5],rip,digest,lambda a,n:gdb.selected_inferior().read_memory(a,n))
    gdb.write('FAULT_SITE '+json.dumps(proof)+'\n')
    operation_snapshot()
    try:
        data=bytes(gdb.selected_inferior().read_memory(int(gdb.parse_and_eval('$rsp')),8192))
        gdb.write('STACK_STRINGS '+json.dumps([x.decode('ascii') for x in re.findall(rb'[ -~]{8,}',data)])+'\n')
    except gdb.MemoryError as ex:gdb.write(str(ex)+'\n')

def operation_snapshot():
    import gdb
    pid=gdb.selected_inferior().pid
    operation=dict(syscall=int(gdb.parse_and_eval('$orig_rax')),registers={r:int(gdb.parse_and_eval('$'+r)) for r in ('rax','rdi','rsi','rdx','r10','r8','r9')})
    fd=operation['registers']['rdi']
    try:operation['fd_path']=os.readlink(f'/proc/{pid}/fd/{fd}')
    except OSError as ex:operation['fd_error']=str(ex)
    gdb.write('PARENT_OPERATION '+json.dumps(operation)+'\n')

def main_address(image, base):
    import struct
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from xsim.macho import MachO
    macho=MachO(Path(image).read_bytes())
    commands=[(offset,size) for kind,offset,size in macho.commands if kind==0x80000028]
    if len(commands)!=1 or commands[0][1]!=24:raise ValueError('unique LC_MAIN required')
    return base+struct.unpack_from('<Q',macho.data,commands[0][0]+8)[0]

def arm_main(address):
    import gdb
    class Main(gdb.Breakpoint):
        def stop(self):
            pid=gdb.selected_inferior().pid;maps=(Path('/proc')/str(pid)/'maps').read_text()
            proof=checked_image_site(pid,maps,SUFFIX,address,DIGEST,lambda a,n:gdb.selected_inferior().read_memory(a,n))
            gdb.write('PARENT_MAIN '+json.dumps(dict(pid=pid,proof=proof))+'\n')
            return False
    Main('*'+hex(address),type=gdb.BP_HARDWARE_BREAKPOINT)

def resume(parent_operation=None):
    """Keep hardware traps private; deliver stopped user traps explicitly."""
    import gdb
    finish=lambda:None
    if parent_operation is not None:
        from observe_display_backboardd_hid import arm_parent_read,PARENT_DYLD_SHA
        pid=gdb.selected_inferior().pid
        def proof(pc):
            return checked_image_site(pid,Path(f'/proc/{pid}/maps').read_text(),globals().get('READ_SUFFIX','/usr/lib/dyld'),pc,globals().get('READ_SHA',PARENT_DYLD_SHA),
                lambda a,n:gdb.selected_inferior().read_memory(a,n))
        def emit(kind,**row):
            gdb.write(kind+' '+json.dumps(dict(pid=pid,monotonic=time.monotonic(),**row))+'\n');gdb.flush()
        finish=arm_parent_read(parent_operation,proof,emit,
            lambda a,n:bytes(gdb.selected_inferior().read_memory(a,n)),lambda r:int(gdb.parse_and_eval('$'+r)))
    gdb.write('PARENT_ARMED '+json.dumps(dict(pid=gdb.selected_inferior().pid,monotonic=time.monotonic()))+'\n')
    stopped=[]
    def stop(event): stopped.append(event)
    gdb.events.stop.connect(stop)
    os.kill(gdb.selected_inferior().pid,signal.SIGCONT)
    action='continue'
    try:
        while True:
            stopped.clear();gdb.execute(action)
            if not stopped or not gdb.selected_inferior().pid: break
            if int(gdb.parse_and_eval('$_siginfo.si_signo'))!=5: break
            code=int(gdb.parse_and_eval('$_siginfo.si_code'))
            if code>0: raise RuntimeError('unexpected non-user SIGTRAP stop: '+str(code))
            gdb.write('PARENT_USER_TRAP '+json.dumps(dict(code=code))+'\n')
            action='signal SIGTRAP'
    finally:
        finish()
        gdb.events.stop.disconnect(stop)

def gdb_command(pid,entry=None):
    return ['gdb','-q','-nx','-batch','-iex','add-auto-load-safe-path /usr/lib/x86_64-linux-gnu/libthread_db.so.1','-p',str(pid),'-ex','set pagination off',
            '-ex','handle SIG35 nostop noprint pass','-ex','handle SIGTRAP stop print nopass',
            '-ex','handle SIGCONT nostop noprint pass','-ex','handle SIGSTOP nostop noprint nopass','-ex','catch syscall exit_group',
            *(['-ex',"python import sys;sys.path.insert(0,"+repr(str(Path(__file__).resolve().parent))+");import observe_display_hid_parent as p;p.arm_main("+repr(entry)+");p.arm_spawn("+repr(entry-0xffc3+0x17184)+","+repr(entry-0xffc3+0x17189)+")"] if entry is not None else []),'-ex',"python import sys;sys.path.insert(0,"+repr(str(Path(__file__).resolve().parent))+");import observe_display_hid_parent as p;p.resume()",'-ex','info registers','-ex','thread apply all bt 24',
            '-ex',"python import sys;sys.path.insert(0,"+repr(str(Path(__file__).resolve().parent))+");import observe_display_hid_parent as p;p.fault_snapshot()",'-ex','info proc mappings','-ex','detach']

def parent_operation_command(pid,base,syscall):
    command=gdb_command(pid,base+0xffc3)
    command=[x.replace('p.arm_main('+repr(base+0xffc3)+');','') for x in command]
    return [x.replace('p.resume()', 'p.resume(parent_operation='+repr(syscall)+')') for x in command]


def registration_guard(gate, attempt):
    """Re-read the current attempt's completed command; no daemon-birth prerequisite."""
    import hashlib
    gate=Path(gate)
    if gate.is_symlink() or gate.name!='registration-gate.json' or gate.parent.name!=attempt:
        raise RuntimeError('wrong registration gate path/attempt')
    row=json.loads(gate.read_text())
    receipt=gate.parent/'register-parent.json'
    raw=receipt.read_bytes(); command=json.loads(raw)
    if row['attempt']!=attempt or row['receipt_sha256']!=hashlib.sha256(raw).hexdigest():
        raise RuntimeError('stale registration receipt')
    if row['phase']!='post-registration' or row['completed_monotonic']>time.monotonic():
        raise RuntimeError('registration not completed')
    reservation=gate.parent/'original-reserved.json'
    if row['reservation_sha256']!=hashlib.sha256(reservation.read_bytes()).hexdigest():
        raise RuntimeError('stale registration reservation')
    if command['command']!=row['command'] or command['command'][-3:]!=['register-parent',row['client'],row['service']]:
        raise RuntimeError('wrong registration command')
    if not registration_success(command):raise RuntimeError('registration failed or missing verification')
    return row

def registration_success(receipt):
    import re
    return receipt['exit_code']==0 and bool(re.search(
        r'^actual_managed_services_verified=1 original_endpoints_verified=1 mode=register-parent simulator_boot_verified=0$',
        receipt['stdout'],re.M))

def guarded_command(gate, attempt, pid, birth, command):
    registration_guard(gate,attempt)
    if Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19]!=birth:
        raise RuntimeError('parent lifetime changed')
    print('PARENT_ATTACH '+json.dumps(dict(monotonic=time.monotonic(),pid=pid,birth=birth)),flush=True)
    return subprocess.call(command)

def watch(ready, loader=False, parent_operation=False, registration_gate=None, attempt=None):
    if registration_gate:
        gate=registration_guard(registration_gate,attempt)
        from run_display_hid_aux import A,B,G,O
        expected=G+['env','XSIM_BOOTSTRAP_REGISTRAR_EUID=1000','/Volumes/SystemRoot'+str(B/'bootstrap-host-rendezvous-numeric-v53-v2/bootstrap-host-rendezvous'),'register-parent','/Volumes/SystemRoot'+str(O/'usr/lib/system/host/liblaunch_sim.dylib'),json.loads((A/'configuration/manifest.json').read_text())['parent_service']]
        if gate['command']!=expected or ready.parent!=Path(registration_gate).parent or ready.exists():raise RuntimeError('wrong owner command or reused readiness')
    ready.write_text('watching\n'+json.dumps(dict(monotonic=time.monotonic(),mode='parent-operation' if parent_operation else 'historical',pid=os.getpid()))+'\n')
    until=time.monotonic()+40
    while time.monotonic()<until:
        for row in census():
            line=parent_mapping(row['maps'])
            if not line:continue
            pid=row['pid'];p=Path('/proc')/str(pid)
            fd=os.pidfd_open(pid)
            try:
                assert (p/'stat').read_text().rsplit(')',1)[1].split()[19]==row['birth']
                if registration_gate:
                    registration_guard(registration_gate,attempt)
                    print('PARENT_GATE_VALIDATED '+json.dumps(dict(monotonic=time.monotonic(),pid=pid,birth=row['birth'])),flush=True)
                signal.pidfd_send_signal(fd,signal.SIGSTOP)
                print('PARENT_STOP '+json.dumps(dict(monotonic=time.monotonic(),pid=pid)),flush=True)
                end=time.monotonic()+3
                while (p/'stat').read_text().rsplit(')',1)[1].split()[0] not in ('T','t'):
                    if time.monotonic()>end:raise TimeoutError('parent stop')
                    time.sleep(.001)
                maps=(p/'maps').read_text();line=parent_mapping(maps)
                address=int(line.split('-')[0],16)
                if registration_gate:registration_guard(registration_gate,attempt)
                with (p/'mem').open('rb',buffering=0) as mem:
                    def read(addr,count):mem.seek(addr);return mem.read(count)
                    row['proof']=checked_image_site(pid,maps,SUFFIX,address,DIGEST,read)
                assert os.readlink(p/'ns/pid')==row['namespace']
                assert (p/'stat').read_text().rsplit(')',1)[1].split()[19]==row['birth']
                print(json.dumps(row),flush=True)
                entry=main_address(p/'root'/line.split(maxsplit=5)[5].lstrip('/'),address)
                print('PARENT_ENTRY '+json.dumps(dict(address=entry)),flush=True)
                if loader:
                    from observe_display_hid_loader import gdb_command as command
                else:command=gdb_command
                if parent_operation:
                    from observe_display_backboardd_hid import PARENT_DYLD_SHA
                    dl=next(l.split(maxsplit=5) for l in maps.splitlines() if l.endswith('/usr/lib/dyld') and 'x' in l.split()[1])
                    syscall=int(dl[0].split('-')[0],16)+960329-int(dl[2],16)
                    with (p/'mem').open('rb',buffering=0) as mem:
                        def read(a,n):mem.seek(a);return mem.read(n)
                        checked_image_site(pid,maps,'/usr/lib/dyld',syscall,PARENT_DYLD_SHA,read)
                        assert read(syscall,3)==bytes.fromhex('0f05c3')
                    return subprocess.call(parent_operation_command(pid,address,syscall))
                if registration_gate:return guarded_command(registration_gate,attempt,pid,row['birth'],command(pid,entry))
                return subprocess.call(command(pid,entry))
            finally:
                try:signal.pidfd_send_signal(fd,signal.SIGCONT)
                except ProcessLookupError:pass
                os.close(fd)
        time.sleep(.001)
    raise TimeoutError('original mapped launchd_sim not observed')

def proxy_command(pid, loader=None, post_read=False):
    command=gdb_command(pid)
    command[1:1]=['-ex','handle SIGSEGV stop print pass','-ex','catch signal SIGSEGV']
    idx=command.index('catch syscall exit_group')
    command[idx:idx]=['catch syscall execve execveat','-ex','catch exec','-ex',"python import sys;sys.path.insert(0,"+repr(str(Path(__file__).resolve().parent))+");import observe_display_hid_parent as p;p.EXEC_CATCH=gdb.breakpoints()[-1].number",'-ex']
    return [x.replace('p.resume()', 'p.proxy_resume('+repr(loader)+', post_read='+repr(post_read)+')') for x in command]


def proxy_resume(loader=None, post_read=False):
    """Bounded exec syscall pairs; ordinary RT/trap delivery stays explicit."""
    import gdb
    import hashlib
    import struct
    from observe_display_backboardd_hid import arm_loader
    pid=gdb.selected_inferior().pid
    def reg(name):return int(gdb.parse_and_eval('$'+name))
    def read(a,n):return bytes(gdb.selected_inferior().read_memory(a,n))
    def proof(pc):
        maps=Path(f'/proc/{pid}/maps').read_text()
        line=next(l.split(maxsplit=5) for l in maps.splitlines() if int(l.split('-')[0],16)<=pc<int(l.split()[0].split('-')[1],16))
        path=Path(f'/proc/{pid}/root')/line[5].lstrip('/')
        return checked_image_site(pid,maps,line[5],pc,hashlib.sha256(path.read_bytes()).hexdigest(),read)
    def emit(kind,**row):
        gdb.write(kind+' '+json.dumps(dict(pid=pid,monotonic=time.monotonic(),**row))+'\n');gdb.flush()
    finish=arm_loader(gdb,loader,proof,emit,read,reg,post_read) if loader is not None else lambda:None
    events=[];pending={};completed=0
    def stop(event):events.append(event)
    gdb.events.stop.connect(stop)
    os.kill(pid,signal.SIGCONT);action='continue'
    emit('PROXY_ARMED',loader=loader)
    try:
        while gdb.selected_inferior().pid:
            events.clear();gdb.execute(action);action='continue'
            if not gdb.selected_inferior().pid:break
            if not events:break
            event=events[-1]
            signo=int(gdb.parse_and_eval('$_siginfo.si_signo'))
            code=int(gdb.parse_and_eval('$_siginfo.si_code'))
            emit('PROXY_STOP',event=type(event).__name__,signal=signo,code=code,details=getattr(event,'details',{}))
            if signo==5 and code<=0:
                emit('PROXY_USER_TRAP',code=code);action='signal SIGTRAP';continue
            if signo!=5:break
            if any(b.number==globals().get('EXEC_CATCH') for b in getattr(event,'breakpoints',())) or getattr(event,'details',{}).get('reason')=='exec':
                emit('PROXY_EXEC_SUCCESS',pending=list(pending.values()),maps=Path(f'/proc/{pid}/maps').read_text(),exe=os.readlink(f'/proc/{pid}/exe'));break
            syscall=reg('orig_rax');tid=tuple(gdb.selected_thread().ptid)
            if syscall not in (59,322):
                emit('PROXY_BOUNDARY',syscall=syscall,proof=proof(reg('rip')));break
            if reg('rax')==-38 and tid not in pending:
                if completed>=2:raise RuntimeError('two exec pair bound reached')
                path=reg('rdi' if syscall==59 else 'rsi');argv=reg('rsi' if syscall==59 else 'rdx')
                def string(a):
                    data=bytearray()
                    for i in range(4096):
                        b=read(a+i,1)
                        if b==b'\0':return data.decode('utf-8','backslashreplace')
                        data.extend(b)
                    raise ValueError('exec string exceeds bound')
                arguments=[]
                for i in range(16):
                    ptr=struct.unpack('<Q',read(argv+8*i,8))[0]
                    if not ptr:break
                    arguments.append(string(ptr))
                row=dict(thread=tid,rsp=reg('rsp'),syscall=syscall,path=string(path),argv=arguments,
                         registers={r:reg(r) for r in ('rax','rdi','rsi','rdx','r10','r8','r9')},proof=proof(reg('rip')-2))
                pending[tid]=row;emit('PROXY_EXEC_ENTRY',**row)
            elif tid in pending:
                row=pending.pop(tid);completed+=1
                if reg('rsp')!=row['rsp']:raise RuntimeError('exec return stack mismatch')
                emit('PROXY_EXEC_RETURN',entry=row,result=reg('rax'),proof=proof(reg('rip')))
            else:
                emit('PROXY_EXEC_UNPAIRED',syscall=syscall,result=reg('rax'),proof=proof(reg('rip')));break
    finally:
        finish()
        if pending:emit('PROXY_EXEC_INTERRUPTED',pending=list(pending.values()))
        gdb.events.stop.disconnect(stop)


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--ready',type=Path,required=True);a.add_argument('--parent-operation',action='store_true');a.add_argument('--loader',action='store_true');a.add_argument('--registration-gate',type=Path);a.add_argument('--attempt');args=a.parse_args()
    raise SystemExit(watch(args.ready,args.loader,args.parent_operation,args.registration_gate,args.attempt))
