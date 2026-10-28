"""Passive pending Mach buffer capture. Never ptrace, signal, or modify a target."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import time
from run_display_owned_server import identity


def read_memory(pid, address, size):
    if not 0 < size <= 65536 or address <= 0:
        raise ValueError('memory extent exceeds bound')
    fd = os.open(f'/proc/{pid}/mem', os.O_RDONLY)
    try:
        raw = os.pread(fd, size, address)
    finally:
        os.close(fd)
    if len(raw) != size:
        raise ValueError('short memory read')
    return raw


def header(raw):
    bits, size, remote, local, voucher, mid = struct.unpack_from('<IIIIIi', raw)
    return dict(bits=bits, size=size, remote=remote, local=local, voucher=voucher, id=mid)


def sample(pid, birth, address, size):
    before = identity(pid)
    if before['birth'] != birth or before['state'] in ('Z','X'):
        raise ValueError('target lifetime changed')
    proc = Path('/proc')/str(pid)
    statuses = [(t/'status').read_text() for t in (proc/'task').iterdir()]
    if any(int(next(l.split()[1] for l in s.splitlines() if l.startswith('TracerPid:'))) for s in statuses):
        raise ValueError('target already traced')
    raw = read_memory(pid,address,size)
    syscall = (proc/'syscall').read_text()
    maps = (proc/'maps').read_text()
    result = dict(identity=before, unix=time.time(), address=address, hex=raw.hex(),
                  header=header(raw), syscall=syscall, maps=maps,
                  environment_hex=(proc/'environ').read_bytes().hex(), stack_candidates=[])
    # Retained transport stack bytes are evidence only, not an entry-time sample.
    fields = syscall.split()
    if fields and fields[0] == '47':
        sp = int(fields[-2],16)
        end = next(int(l.split()[0].split('-')[1],16) for l in maps.splitlines()
                   if int(l.split()[0].split('-')[0],16)<=sp<int(l.split()[0].split('-')[1],16))
        stack = read_memory(pid,sp,min(end-sp,65536))
        result['stack'] = dict(address=sp,hex=stack.hex())
        needle = struct.pack('<Q',address)
        for off in range(16,len(stack)-40,8):
            if stack[off:off+8] != needle: continue
            values = struct.unpack_from('<QiIIIIIQ',stack,off)
            number,dpid,dtid,arch = struct.unpack_from('<IIII',stack,off-16)
            if number != 38: continue
            result['stack_candidates'].append(dict(address=sp+off-16,number=number,
                darwin_pid=dpid,darwin_tid=dtid,architecture=arch,msg=values[0],option=values[1],
                send_size=values[2],rcv_size=values[3],rcv_name=values[4],timeout=values[5],
                priority=values[6],rcv_msg=values[7]))
    if identity(pid)['birth'] != birth: raise ValueError('target changed during read')
    return result


def transport_frames(stack, sp, darwin_pid, darwin_tid):
    frames=[]
    for off in range(0,len(stack)-56+1,8):
        number,pid,tid,arch=struct.unpack_from('<IIII',stack,off)
        if (number,pid,tid)!=(38,darwin_pid,darwin_tid): continue
        values=struct.unpack_from('<QiIIIIIQ',stack,off+16)
        frames.append(dict(address=sp+off,number=number,darwin_pid=pid,darwin_tid=tid,
            architecture=arch,msg=values[0],option=values[1],send_size=values[2],
            rcv_size=values[3],rcv_name=values[4],timeout=values[5],priority=values[6],rcv_msg=values[7]))
    return frames


def pending_sample(pid,birth,dpid,dtid):
    proc=Path('/proc')/str(pid)
    fields=(proc/'syscall').read_text().split()
    if not fields or fields[0]!='47': raise ValueError('not blocked in transport recvmsg')
    sp=int(fields[-2],16);maps=(proc/'maps').read_text()
    end=next(int(l.split()[0].split('-')[1],16) for l in maps.splitlines()
        if int(l.split()[0].split('-')[0],16)<=sp<int(l.split()[0].split('-')[1],16))
    frames=transport_frames(read_memory(pid,sp,min(end-sp,65536)),sp,dpid,dtid)
    if len(frames)!=1: raise ValueError('transport frame is not unique: '+str(len(frames)))
    frame=frames[0]
    # A receive-only operation may retain an old message at msg. Never decode it as a send.
    address=frame['msg'] or frame['rcv_msg']
    row=sample(pid,birth,address,24)
    row['transport_frame']=frame
    row['outgoing_header']=row['header'] if frame['option']&1 and frame['send_size']>=24 else None
    row['outgoing_bytes']=read_memory(pid,address,frame['send_size']).hex() if frame['option']&1 and frame['send_size'] else None
    row['buffer_interpretation']='retained pending bytes; entry time unproved' if frame['option']&1 else 'receive-only; buffer is not an outgoing request'
    return row


class BoundedLog:
    def __init__(self,path,offset=None):
        self.path=Path(path);st=self.path.stat();self.identity=(st.st_dev,st.st_ino)
        self.offset=st.st_size if offset is None else offset
        self.start=self.offset;self.tail=b''
    def read(self):
        with self.path.open('rb') as f:
            st=os.fstat(f.fileno())
            if (st.st_dev,st.st_ino)!=self.identity or st.st_size<self.offset:
                raise ValueError('log rotated or truncated')
            f.seek(self.offset);raw=f.read(1024*1024);self.offset+=len(raw)
        self.tail=(self.tail+raw)[-8*1024*1024:]
        return self.tail.decode(errors='replace').split('\n')[:-1]


def main():
    p=argparse.ArgumentParser();p.add_argument('--target',required=True);p.add_argument('--output',required=True);p.add_argument('--log-offset',type=int)
    a=p.parse_args();out=Path(a.output);out.mkdir(parents=True,exist_ok=False)
    log=BoundedLog('/mnt/DATA/xsim-linux-cache/display-l10-prefix/private/var/log/dserver.log',a.log_offset)
    seen=set();start=time.time();target=None
    (out/'ready.json').write_text(json.dumps(dict(unix=start,offset=log.offset,log=str(log.path),log_identity=log.identity,passive=True)))
    while time.time()-start<390 and not(out/'stop').exists():
        lines=log.read()
        if target is None:
            for proc in Path('/proc').iterdir():
                if not proc.name.isdigit():continue
                try:
                    if (proc/'cmdline').read_bytes().split(b'\0')[0]==os.fsencode(a.target):
                        target=identity(int(proc.name));break
                except OSError:pass
        if target:
            pid=target['pid'];birth=target['birth']
            calls=[i for i,l in enumerate(lines) if re.search(rf'Received call #38 .*from PID {pid} \((\d+)\), TID {pid} \(\d+\)$',l)]
            for index in calls[-1:]:
                call=lines[index];m=re.search(rf'PID {pid} \((\d+)\), TID {pid} \((\d+)\)',call)
                actor=f'[P:{pid}({m[1]})][T:{pid}({m[2]})]'
                tail=lines[index+1:]
                if any(('Replying to call #' in l and actor in l) or re.search(rf'Received call #.*from PID {pid} \({m[1]}\), TID {pid} \({m[2]}\)$',l) for l in tail):continue
                key=hashlib.sha256((birth+call).encode()).hexdigest()
                if key in seen:continue
                try:
                    captured=pending_sample(pid,birth,int(m[1]),int(m[2]))
                    captured.update(call=call,call_sha256=key,log_offset=log.start,log_end=log.offset,log_identity=log.identity,actor=actor,scope='live pending buffer and retained transport frame, not entry bytes')
                    (out/(key+'.json')).write_text(json.dumps(captured,indent=2));seen.add(key)
                except (OSError,ValueError,StopIteration) as error:
                    if not (out/'errors.jsonl').exists() or (out/'errors.jsonl').stat().st_size<1024*1024:
                        with (out/'errors.jsonl').open('a') as f:f.write(json.dumps(dict(call=call,error=repr(error),unix=time.time()))+'\n')
        time.sleep(.1)
    (out/'receipt.json').write_text(json.dumps(dict(passive=True,ptrace=False,helpers=[],echild=True,samples=len(seen),started_unix=start,finished_unix=time.time(),log_start=log.start,log_end=log.offset,log_identity=log.identity)))

if __name__=='__main__':main()
