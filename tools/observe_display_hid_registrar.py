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


def gdb_command(pid):
    directory=str(Path(__file__).resolve().parent)
    return ['gdb','-q','-nx','-batch','-p',str(pid),'-ex','set pagination off',
            '-ex','handle SIG35 nostop noprint pass','-ex','handle SIGTRAP nostop noprint pass',
            '-ex','handle SIGSTOP nostop noprint nopass','-ex','handle SIGALRM stop print pass',
            '-ex','catch syscall sendmsg recvmsg exit exit_group',
            '-ex',f'python import sys;sys.path.insert(0,{directory!r});import observe_display_hid_registrar as r;r.trace()']


def attach(pid,birth,output):
    proc=Path('/proc')/str(pid);token=os.pidfd_open(pid)
    try:
        assert (proc/'stat').read_text().rsplit(')',1)[1].split()[19]==birth
        signal.pidfd_send_signal(token,signal.SIGSTOP)
        with Path(output).open('x') as stream:
            return subprocess.call(gdb_command(pid),stdout=stream,stderr=subprocess.STDOUT)
    finally:
        try:signal.pidfd_send_signal(token,signal.SIGCONT)
        except ProcessLookupError:pass
        os.close(token)


if __name__=='__main__':
    from observe_display_hid_loader import watch_registrar
    parser=argparse.ArgumentParser();parser.add_argument('--ready',type=Path,required=True);parser.add_argument('--output',required=True);args=parser.parse_args()
    raise SystemExit(watch_registrar(args.ready,args.output,attach))
