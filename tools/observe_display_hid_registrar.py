#!/usr/bin/env python3
"""Read registrar transport buffers and authenticate executed stack sites."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import signal
import struct
import subprocess
import time


def iovecs(read, address):
    header = read(address, 56)
    pointer, count = struct.unpack_from('<QQ', header, 16)
    if count > 64:
        raise ValueError('unbounded iovec')
    return [struct.unpack('<QQ', read(pointer + i * 16, 16)) for i in range(count)]


def envelope(read, data):
    if len(data) != 56 or struct.unpack_from('<I', data)[0] != 38:
        return None
    pointer, options, send, receive, name, timeout, priority, reply = struct.unpack_from('<QIIIIIIQ', data, 16)
    if send > 65536 or receive > 65536:
        raise ValueError('unbounded Mach buffer')
    payload = read(pointer, send)
    return dict(pointer=pointer, options=options, send_size=send, receive_size=receive,
                receive_name=name, timeout=timeout, priority=priority, reply_pointer=reply,
                payload_hex=payload.hex(), payload_sha256=hashlib.sha256(payload).hexdigest(),
                mach_header=list(struct.unpack_from('<IIIIII', payload)) if len(payload)>=24 else None)


def reply_buffers(read, vectors, result):
    if result <= 0:
        return []
    output=[]
    remaining=result
    for address,length in vectors:
        count=min(remaining,length,65536)
        if count:
            output.append(read(address,count).hex())
            remaining-=count
        if remaining<=0:break
    return output


def frame_chain(read, pointer, limit=40):
    rows=[]
    for _ in range(limit):
        try:
            raw=read(pointer,16)
            next_pointer,pc=struct.unpack('<QQ',raw)
        except (ValueError,RuntimeError):break
        rows.append(dict(pointer=pointer,next_pointer=next_pointer,return_address=pc,bytes_hex=raw.hex()))
        if next_pointer<=pointer or next_pointer-pointer>1048576:break
        pointer=next_pointer
    return rows


def trace():
    import gdb
    from observer_mapped_image import checked_image_site
    pid = gdb.selected_inferior().pid
    read = lambda a,n: bytes(gdb.selected_inferior().read_memory(a,n))
    pending = {}
    signals = []
    def emit(kind, **row):
        gdb.write(kind+' '+json.dumps(dict(unix=time.time(), monotonic=time.monotonic(), **row))+'\n');gdb.flush()
    def stopped(event):
        if isinstance(event, gdb.SignalEvent):signals.append(event.stop_signal)
    gdb.events.stop.connect(stopped)
    emit('REGISTRAR_ARMED', pid=pid)
    gdb.execute('signal SIGCONT')
    while gdb.selected_inferior().pid:
        if signals:
            emit('REGISTRAR_SIGNAL', signals=list(signals));signals.clear()
            gdb.execute('info registers');gdb.execute('bt 32')
            # Continue redelivers the pending ordinary signal unchanged.
            gdb.execute('continue');continue
        try:
            syscall=int(gdb.parse_and_eval('$orig_rax'));result=int(gdb.parse_and_eval('$rax'))
            tid=gdb.selected_thread().ptid[1]
            if result == -38 and tid not in pending:
                row=dict(syscall=syscall, fd=int(gdb.parse_and_eval('$rdi')), address=int(gdb.parse_and_eval('$rsi')))
                pending[tid]=row
                if syscall in (46,47):
                    row['iovecs']=iovecs(read,row['address'])
                if syscall==46:
                    data=b''.join(read(a,min(n,65536)) for a,n in row['iovecs'])
                    row['envelope_hex']=data.hex()
                    mach=envelope(read,data)
                    if mach:
                        row['mach']=mach
                        row['stack']=gdb.execute('bt 40',to_string=True)
                        row['rsp']=int(gdb.parse_and_eval('$rsp'));row['rbp']=int(gdb.parse_and_eval('$rbp'))
                        row['frame_chain']=frame_chain(read,row['rbp'])
                        row['raw_stack_hex']=read(int(gdb.parse_and_eval('$rsp')),2048).hex()
                        maps=Path(f'/proc/{pid}/maps').read_text();row['maps']=maps
                        sites=[];frame=gdb.newest_frame()
                        for _ in range(40):
                            if frame is None:break
                            pc=int(frame.pc())
                            line=next((l for l in maps.splitlines() if int(l.split('-')[0],16)<=pc<int(l.split()[0].split('-')[1],16)),None)
                            if line and len(line.split())>=6 and line.split(maxsplit=5)[5].startswith('/'):
                                path=line.split(maxsplit=5)[5]
                                digest=hashlib.sha256((Path(f'/proc/{pid}/root')/path.lstrip('/')).read_bytes()).hexdigest()
                                try:sites.append(checked_image_site(pid,maps,path,pc,digest,read))
                                except Exception as ex:sites.append(dict(pc=pc,error=str(ex)))
                            frame=frame.older()
                        row['sites']=sites
                        chain_sites=[]
                        for frame_row in row['frame_chain']:
                            pc=frame_row['return_address']
                            line=next((l for l in maps.splitlines() if 'x' in l.split()[1] and int(l.split('-')[0],16)<=pc-5<int(l.split()[0].split('-')[1],16)),None)
                            if line and len(line.split())>=6 and line.split(maxsplit=5)[5].startswith('/'):
                                path=line.split(maxsplit=5)[5]
                                digest=hashlib.sha256((Path(f'/proc/{pid}/root')/path.lstrip('/')).read_bytes()).hexdigest()
                                try:chain_sites.append(dict(frame=frame_row,proof=checked_image_site(pid,maps,path,pc-5,digest,read)))
                                except Exception as ex:chain_sites.append(dict(frame=frame_row,error=str(ex)))
                        row['chain_sites']=chain_sites
                emit('RPC_ENTRY',tid=tid,**row)
            elif tid in pending:
                row=pending.pop(tid)
                if syscall==47:
                    row['reply_hex']=reply_buffers(read,row.get('iovecs',[]),result)
                emit('RPC_RETURN',tid=tid,result=result,**row)
            else:emit('RPC_UNPAIRED',tid=tid,syscall=syscall,result=result)
        except (gdb.error,OSError,ValueError) as ex:emit('CAPTURE_ERROR',error=str(ex))
        gdb.execute('continue')
    emit('REGISTRAR_ENDED',pending=pending)



HELPER_SHA = 'acc4be9299ae4b758697c82ac9389e525f139bc0e92421e68456f67e6694f920'
# Frozen helper disassembly: each return precedes the instruction consuming RAX.
SELECTION_SITES = [(0x100000ef7, 'seteuid_call'), (0x100000efc, 'seteuid_return'),
    (0x100000eff, 'geteuid_call'), (0x100000f04, 'geteuid_return'),
    (0x100000f0f, 'errno_call'), (0x100000f14, 'errno_return'),
    (0x100000f19, 'getuid_call'), (0x100000f1e, 'getuid_return'),
    (0x100000f21, 'geteuid_print_call'), (0x100000f26, 'geteuid_print_return'),
    (0x100000f55, 'verify_identity_call'), (0x100000f5a, 'verify_identity_return'),
    (0x100000fc3, 'original_find_call'), (0x100000fc6, 'original_find_return')]


def selection_trace(sites=None, loader=None):
    """One sequential hardware boundary, plus the resolved callee; no writes."""
    import gdb
    from observer_mapped_image import checked_image_site
    pid=gdb.selected_inferior().pid
    read=lambda a,n:bytes(gdb.selected_inferior().read_memory(a,n))
    reg=lambda name:int(gdb.parse_and_eval('$'+name))
    def emit(kind, **row):
        gdb.write(kind+' '+json.dumps(dict(unix=time.time(),monotonic=time.monotonic(),pid=pid,**row))+'\n');gdb.flush()
    def proof(address):
        maps=Path(f'/proc/{pid}/maps').read_text()
        line=next(l.split(maxsplit=5) for l in maps.splitlines() if 'x' in l.split()[1] and int(l.split('-')[0],16)<=address<int(l.split()[0].split('-')[1],16))
        path=line[5];digest=hashlib.sha256((Path(f'/proc/{pid}/root')/path.lstrip('/')).read_bytes()).hexdigest()
        if path.endswith('/bootstrap-host-rendezvous') and digest!=HELPER_SHA:raise ValueError('helper changed')
        return checked_image_site(pid,maps,path,address,digest,read)
    def symbol(name):
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        from xsim.macho import MachO
        maps=Path(f'/proc/{pid}/maps').read_text()
        for line in maps.splitlines():
            row=line.split(maxsplit=5)
            if len(row)!=6 or 'x' not in row[1] or not row[5].endswith(('/libsystem_c.dylib','/libsystem_kernel.dylib')):continue
            raw=(Path(f'/proc/{pid}/root')/row[5].lstrip('/')).read_bytes();m=MachO(raw)
            if name not in m.symbols:continue
            # The slice is retained verbatim within the universal image.
            offset=raw.find(m.data)+m.file_offset(m.symbols[name])
            address=int(row[0].split('-')[0],16)+offset-int(row[2],16)
            proof(address)
            return address
        raise ValueError('mapped callee symbol absent: '+name)
    events=[];hits=[];lookup_output=None;lookup_thread=None
    def stopped(event):events.append(event)
    gdb.events.stop.connect(stopped)
    class Hook(gdb.Breakpoint):
        def __init__(self,address,name):
            self.address=address;self.label=name
            super().__init__('*'+hex(address),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True)
        def stop(self):
            nonlocal lookup_output,lookup_thread
            row=dict(name=self.label,proof=proof(self.address),thread=list(gdb.selected_thread().ptid),registers={r:reg(r) for r in ('rax','rdi','rsi','rdx','rsp','rbp')})
            if self.label=='errno_return':row['errno']=struct.unpack('<i',read(reg('rax'),4))[0]
            if self.label=='original_find_call':
                target=struct.unpack('<Q',read(reg('rbp')-0x70,8))[0];row['callee']=proof(target)
                row['name_bytes']=read(reg('rsi'),64).hex()
            if self.label=='lower_lookup_call':
                lookup_output=reg('rdx');lookup_thread=list(gdb.selected_thread().ptid)
                row['name_bytes']=read(reg('rsi'),128).split(b'\0',1)[0].hex()
                row['output_before']=read(lookup_output,4).hex()
                stub=self.address+5+struct.unpack('<i',read(self.address+1,4))[0]
                row['stub']=proof(stub)
                if read(stub,2)!=b'\xff\x25':raise ValueError('unexpected lookup stub')
                cell=stub+6+struct.unpack('<i',read(stub+2,4))[0]
                row['resolved_entry']=struct.unpack('<Q',read(cell,8))[0]
                row['resolved_proof']=proof(row['resolved_entry'])
            if self.label=='lower_lookup_return':
                if list(gdb.selected_thread().ptid)!=lookup_thread:raise ValueError('lookup return thread changed')
                row['output_after']=read(lookup_output,4).hex()
                row['abi_status']=reg('rax')&0xffffffff
            emit('SELECTION_BOUNDARY',**row);hits.append(self)
            return True
    queue=list(SELECTION_SITES if sites is None else sites)
    active=Hook(*queue.pop(0));callee=None
    if loader is not None:
        from observe_display_backboardd_hid import arm_loader
        arm_loader(gdb,loader,proof,emit,read,reg)
    emit('SELECTION_ARMED',sites=SELECTION_SITES if sites is None else sites,
         birth=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19],namespace=os.readlink(f'/proc/{pid}/ns/pid'))
    if sites is not None and any(name=='backboardd_main' for _,name in sites):
        emit('INITIALIZATION_ATTACH',pc=reg('rip'),proof=proof(reg('rip')),stack=gdb.execute('thread apply all bt 24',to_string=True),registers={r:reg(r) for r in ('orig_rax','rax','rdi','rsi','rdx','rsp','rbp')},chain=frame_chain(read,reg('rbp')))
    action='signal SIGCONT'
    try:
        while gdb.selected_inferior().pid:
            events.clear();hits.clear();gdb.execute(action);action='continue'
            if not gdb.selected_inferior().pid:break
            if hits:
                for hit in hits:
                    label=hit.label
                    if label=='backboardd_main':continue
                    hit.delete()
                    if label=='original_find_call' and sites is None:
                        target=struct.unpack('<Q',read(reg('rbp')-0x70,8))[0]
                        queue[:0]=[(target,'original_find_entry'),(target+0x26,'lower_lookup_call'),(target+0x2b,'lower_lookup_return')]
                    if label=='lower_lookup_call':
                        stub=hit.address+5+struct.unpack('<i',read(hit.address+1,4))[0]
                        cell=stub+6+struct.unpack('<i',read(stub+2,4))[0]
                        callee=Hook(struct.unpack('<Q',read(cell,8))[0],'lower_lookup_entry')
                    if label=='seteuid_call' and sites is None:callee=Hook(symbol('_seteuid'),'mapped_seteuid_entry')
                    if hit is active:active=Hook(*queue.pop(0)) if queue else None
                continue
            # GDB 17 may report a plain StopEvent for a user trap.
            syscall=reg('orig_rax')
            signo=int(gdb.parse_and_eval('$_siginfo.si_signo'))
            signals=([signal.Signals(signo).name] if syscall not in (60,231) and signo in (2,5,14,11,6,7,4) else [])
            if signals:
                sig=signals[-1];emit('SELECTION_SIGNAL',signal=sig,info=gdb.execute('p $_siginfo',to_string=True),pc=reg('rip'),proof=proof(reg('rip')))
                if sig=='SIGINT':
                    emit('INITIALIZATION_STOP',stack=gdb.execute('thread apply all bt 24',to_string=True),registers={r:reg(r) for r in ('rip','orig_rax','rax','rdi','rsi','rdx','rsp','rbp')},chain=frame_chain(read,reg('rbp')))
                    gdb.execute('detach');break
                if sig=='SIGTRAP':
                    if int(gdb.parse_and_eval('$_siginfo.si_code'))>0:raise RuntimeError('unexpected hardware trap')
                    action='signal SIGTRAP'
                elif sig in ('SIGSEGV','SIGABRT','SIGBUS','SIGILL'):
                    gdb.execute('bt 32');action='signal '+sig
            else:
                emit('SELECTION_EXIT_BOUNDARY',syscall=reg('orig_rax'),status=reg('rdi'))
        emit('SELECTION_ENDED')
    finally:gdb.events.stop.disconnect(stopped)

def gdb_command(pid, selection=False):
    directory=str(Path(__file__).resolve().parent)
    if selection:
        return ['gdb','-q','-nx','-batch','-iex','add-auto-load-safe-path /usr/lib/x86_64-linux-gnu/libthread_db.so.1','-p',str(pid),'-ex','set pagination off',
            '-ex','handle SIG35 nostop noprint pass','-ex','handle SIGTRAP stop print nopass',
            '-ex','handle SIGSTOP nostop noprint nopass','-ex','handle SIGALRM stop print pass','-ex','handle SIGSEGV stop print pass',
            '-ex','catch syscall exit exit_group','-ex',f'python import sys;sys.path.insert(0,{directory!r});import observe_display_hid_registrar as r;r.selection_trace()']
    return ['gdb','-q','-nx','-batch','-p',str(pid),'-ex','set pagination off',
            '-ex','handle SIG35 nostop noprint pass','-ex','handle SIGTRAP nostop noprint pass',
            '-ex','handle SIGSTOP nostop noprint nopass','-ex','handle SIGALRM stop print pass',
            '-ex','catch syscall sendmsg recvmsg exit exit_group',
            '-ex',f'python import sys;sys.path.insert(0,{directory!r});import observe_display_hid_registrar as r;r.trace()']


def attach(pid,birth,output,selection=False):
    proc=Path('/proc')/str(pid);token=os.pidfd_open(pid)
    try:
        assert (proc/'stat').read_text().rsplit(')',1)[1].split()[19]==birth
        signal.pidfd_send_signal(token,signal.SIGSTOP)
        with Path(output).open('x') as stream:
            return subprocess.call(gdb_command(pid,selection),stdout=stream,stderr=subprocess.STDOUT)
    finally:
        try:signal.pidfd_send_signal(token,signal.SIGCONT)
        except ProcessLookupError:pass
        os.close(token)


if __name__=='__main__':
    from observe_display_hid_loader import watch_registrar
    parser=argparse.ArgumentParser();parser.add_argument('--ready',type=Path,required=True);parser.add_argument('--output',required=True);parser.add_argument('--selection',action='store_true');args=parser.parse_args()
    raise SystemExit(watch_registrar(args.ready,args.output,lambda p,b,o:attach(p,b,o,args.selection)))
