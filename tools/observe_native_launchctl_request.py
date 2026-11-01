"""Aux-only passive lifecycle, current log and retained transport frame capture."""
import hashlib
import json
import os
import re
from pathlib import Path
import struct
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import observe_native_exec_path as exec_path


class HardwareSites(exec_path.SelectedOpenStop):
    """Sole ptracer, up to four x86 execution sites, without instruction writes.

    This primitive checks live site bytes, records registers and restores debug
    registers. The caller must separately authenticate mapped images/slides/ABI
    and consume material while stopped. It supplies no semantic association.
    New tasks/exec refuse rather than escaping the authenticated task inventory.
    """
    def __init__(self, targets, out, sites, seconds=30):
        if not isinstance(sites, dict) or not 1 <= len(sites) <= 4:
            raise ValueError('one to four hardware sites required')
        for address, pin in sites.items():
            if type(address) is not int or address <= 0 or not isinstance(pin, bytes) or not 0 < len(pin) <= 16:
                raise ValueError('nonempty hardware address/byte pins required')
        self.sites = dict(sites)
        self.debug = {}
        super().__init__(targets, out, b'/unused-hardware-sites', seconds)

    def resume(self, tid, signo=0):
        if tid not in self.debug:
            saved = [exec_path._ptrace(3, tid, 848+8*i) & ((1<<64)-1) for i in range(8)]
            if saved[7] & 255:
                raise ValueError('existing debug register owner')
            self.debug[tid] = saved
            for index, (address, pin) in enumerate(self.sites.items()):
                if memory(tid, address, len(pin)) != pin:
                    raise ValueError('live hardware site bytes mismatch')
                exec_path._ptrace(6, tid, 848+8*index, address)
            exec_path._ptrace(6, tid, 848+8*6, 0)
            exec_path._ptrace(6, tid, 848+8*7, sum(1 << (2*i) for i in range(len(self.sites))))
        exec_path._ptrace(7, tid, data=signo)
        self.stopped.discard(tid)
        self.pending.pop(tid, None)

    def run(self):
        import ctypes
        import signal
        try:
            self.attach()
            while self.live:
                if len(self.events) >= 128:
                    raise ValueError('hardware event bound')
                tid, status = self.wait(self.deadline)
                if os.WIFEXITED(status) or os.WIFSIGNALED(status):
                    self.emit('terminal',tid=tid,status=status)
                    self.live.pop(tid)
                    continue
                self.stopped.add(tid)
                sig, event = os.WSTOPSIG(status), status >> 16
                if event:
                    if event in (1,2,3):
                        child = ctypes.c_ulonglong()
                        exec_path._ptrace(0x4201,tid,data=ctypes.addressof(child))
                        self.live[child.value] = exec_path.identity(child.value)
                        self.discovered_child(tid,child.value)
                    raise RuntimeError('hardware task topology/exec/group stop unsupported')
                info = ctypes.create_string_buffer(128)
                exec_path._ptrace(0x4202, tid, data=ctypes.addressof(info))
                code = struct.unpack_from('<i', info.raw, 8)[0]
                if sig == signal.SIGTRAP and code == 4:  # TRAP_HWBKPT
                    registers = (ctypes.c_ulonglong*27)()
                    exec_path._ptrace(12, tid, data=ctypes.addressof(registers))
                    rip = registers[16]
                    dr6 = exec_path._ptrace(3, tid, 848+8*6) & 15
                    addresses = list(self.sites)
                    if rip not in self.sites or dr6 != 1 << addresses.index(rip):
                        raise ValueError('hardware stop site/status mismatch')
                    pin = self.sites[rip]
                    if memory(tid, rip, len(pin)) != pin:
                        raise ValueError('executed hardware site bytes mismatch')
                    self.emit('executed-site',tid=tid,address=rip,bytes_hex=pin.hex(),
                              registers=list(registers),debug_status=dr6,
                              connection_associated=False,production_ready=False)
                    # Resume flag suppresses this execution fault for one instruction.
                    registers[18] |= 1 << 16
                    exec_path._ptrace(13, tid, data=ctypes.addressof(registers))
                    exec_path._ptrace(6, tid, 848+8*6, 0)
                else:
                    self.pending[tid] = sig
                    self.emit('signal',tid=tid,signal=sig,code=code)
                    if sig in (signal.SIGSEGV, signal.SIGBUS, signal.SIGILL):
                        break  # detach forwards the actual pending fault.
                self.resume(tid, self.pending.get(tid, 0))
        finally:
            self.finish()

    def prepare_detach(self, tid):
        if tid in self.debug:
            saved = self.debug[tid]
            before = self.read_debug(tid)
            exec_path._ptrace(6,tid,848+8*7,0)
            for index in (0,1,2,3,6,7):
                exec_path._ptrace(6,tid,848+8*index,saved[index])
            observed = self.read_debug(tid)
            self.emit('debug-restored',tid=tid,before=before,expected=saved,
                      observed=observed,exact=observed==saved)
            if observed != saved:
                raise RuntimeError('debug restoration readback mismatch')

    @staticmethod
    def read_debug(tid):
        return [exec_path._ptrace(3,tid,848+8*i) & ((1<<64)-1) for i in range(8)]

    def discovered_child(self, parent, child):
        if parent in self.debug:
            self.debug[child] = list(self.debug[parent])
            self.emit('topology-refused',parent=parent,child=child,
                      restore_baseline=self.debug[child])


def identity(pid):
    p=Path('/proc')/str(pid);s=(p/'stat').read_text();f=s[s.rindex(')')+2:].split()
    return dict(pid=int(pid),birth=f[19],state=f[0],ppid=int(f[1]),stat=s,
                argv=(p/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace'))


def memory(pid,address,size):
    if not 0<size<=65536 or address<=0:raise ValueError('invalid extent')
    fd=os.open(f'/proc/{pid}/mem',os.O_RDONLY)
    try:raw=os.pread(fd,size,address)
    finally:os.close(fd)
    if len(raw)!=size:raise ValueError('short read')
    return raw


def frames(raw,sp):
    result=[]
    for off in range(0,len(raw)-56+1,8):
        number,pid,tid,arch=struct.unpack_from('<IIII',raw,off)
        if number!=38 or not 0<pid<100000 or not 0<tid<100000:continue
        msg,option,send,rcv,name,timeout,priority,rcvmsg=struct.unpack_from('<QiIIIIIQ',raw,off+16)
        if max(send,rcv)>65536 or not option&3:continue
        result.append(dict(address=sp+off,darwin_pid=pid,darwin_tid=tid,msg=msg,option=option,
                           send_size=send,rcv_size=rcv,rcv_name=name,timeout=timeout,priority=priority,rcv_msg=rcvmsg))
    return result


def pathname_argument(fields):
    """x86_64 Linux stat/lstat/access/open and *at path argument."""
    if not fields:return None
    index={2:1,4:1,6:1,21:1,257:2,262:2,332:2}.get(int(fields[0])) if fields[0].isdigit() else None
    return int(fields[index],16) if index is not None else None


def capture(pid):
    row=identity(pid);p=Path('/proc')/str(pid);row['maps']=(p/'maps').read_text();row['unix']=time.time()
    row['namespaces']={n:os.readlink(p/'ns'/n) for n in ('pid','mnt','user','net')}
    row['fds']={}
    for fd in (p/'fd').iterdir():
        try:row['fds'][fd.name]=os.readlink(fd)
        except FileNotFoundError:pass
    row['tasks']=[]
    for t in (p/'task').iterdir():
        status=(t/'status').read_text()
        if int(next(l.split()[1] for l in status.splitlines() if l.startswith('TracerPid:'))):raise ValueError('already traced')
        call=(t/'syscall').read_text();task=dict(tid=int(t.name),syscall=call,status=status,frames=[])
        fields=call.split()
        address=pathname_argument(fields)
        if address:
            try:task['pathname']=memory(pid,address,1024).split(b'\0',1)[0].decode(errors='replace')
            except (OSError,ValueError) as error:task['pathname_error']=repr(error)
        if fields and fields[0]=='47':
            sp=int(fields[-2],16)
            end=next(int(l.split()[0].split('-')[1],16) for l in row['maps'].splitlines() if int(l.split()[0].split('-')[0],16)<=sp<int(l.split()[0].split('-')[1],16))
            raw=memory(pid,sp,min(end-sp,65536));task['stack']=dict(address=sp,hex=raw.hex())
            task['frames']=frames(raw,sp)
            for frame in task['frames']:
                address=frame['msg'] or frame['rcv_msg']
                if address:
                    try:
                        h=memory(pid,address,24);bits,size,remote,local,voucher,mid=struct.unpack('<IIIIIi',h)
                        frame['header']=dict(bits=bits,size=size,remote=remote,local=local,voucher=voucher,id=mid)
                        frame['bytes']=memory(pid,address,min(65536,max(24,frame['send_size']))).hex()
                        frame['interpretation']='retained send buffer, entry bytes unproved' if frame['option']&1 else 'receive only, not an outgoing request'
                    except (OSError,ValueError) as e:frame['error']=repr(e)
        row['tasks'].append(task)
    if identity(pid)['birth']!=row['birth']:raise ValueError('lifetime changed')
    return row


def update_calls(lines,pending):
    for line in lines:
        call=re.search(r'Received call #(\d+) .*from PID (\d+) \((\d+)\), TID (\d+) \((\d+)\)',line)
        if call:
            number,pid,dpid,tid,dtid=map(int,call.groups())
            if 'dserver_callnum_s2c' in line:continue
            pending[(pid,tid)]=dict(number=number,darwin_pid=dpid,darwin_tid=dtid,line=line,reads=[],queue=[])
            continue
        actor=re.search(r'\[P:(\d+)\(\d+\)\]\[T:(\d+)\(\d+\)\]',line)
        if not actor:continue
        key=tuple(map(int,actor.groups()));row=pending.get(key)
        if row is None:continue
        if 'Replying to call #' in line:
            pending.pop(key);continue
        read=re.search(r'Successfully read (\d+) byte\(s\) at (0x[0-9a-f]+)',line)
        if read:row['reads'].append(dict(size=int(read[1]),address=int(read[2],16)))
        if 'kmsg' in line:row['queue'].append(line)


def observe(out,log,stop,ready=None):
    out=Path(out);out.mkdir();log=Path(log);offset=log.stat().st_size if log.exists() else 0
    seen={};last={};start=time.time();logid=None;pending={};carry=b''
    with (out/'lifecycle.jsonl').open('x') as events,(out/'current-dserver.log').open('xb') as stream:
        if ready is not None:ready.set()
        while not stop.is_set():
            if log.exists():
                st=log.stat();key=(st.st_dev,st.st_ino)
                if logid is not None and (key!=logid or st.st_size<offset):raise ValueError('log changed')
                logid=key
                with log.open('rb') as f:f.seek(offset);raw=f.read(4*1024*1024);offset=f.tell()
                stream.write(raw);stream.flush()
                chunks=(carry+raw).split(b'\n');carry=chunks.pop()
                update_calls([l.decode(errors='replace') for l in chunks],pending)
            now={}
            for p in Path('/proc').iterdir():
                if not p.name.isdigit():continue
                try:
                    row=identity(p.name)
                    if (p/'comm').read_text().strip()!='mldr':continue
                    key=(row['pid'],row['birth']);now[key]=row
                    authkey=(key,row['argv'])
                    if authkey not in seen:
                        auth=dict(row);auth['maps']=(p/'maps').read_text();auth['images']={}
                        for line in auth['maps'].splitlines():
                            path=line.split(maxsplit=5)[-1]
                            if '/RuntimeRoot/' in path and Path(path).name in ('launchctl','launchd_sim','notifyd','lsd','liblaunch_sim.dylib') and Path(path).is_file() and path not in auth['images']:
                                auth['images'][path]=hashlib.sha256(Path(path).read_bytes()).hexdigest()
                        (out/f'identity-{key[0]}-{key[1]}-{hashlib.sha256(row["argv"].encode()).hexdigest()[:8]}.json').write_text(json.dumps(auth,indent=2));seen[authkey]=True
                    if key not in last or time.time()-last[key]>(.5 if '/Volumes/SystemRoot' in row['argv'] or row['argv'].startswith('launchd_sim ') else 5):
                        sample=capture(row['pid'])
                        for task in sample['tasks']:
                            call=pending.get((row['pid'],task['tid']))
                            task['current_log_call']=call
                            task['joined_frames']=[f for f in task['frames'] if call and call['number']==38 and f['darwin_pid']==call['darwin_pid'] and f['darwin_tid']==call['darwin_tid'] and any(r['address']==f['msg'] for r in call['reads'])]
                        (out/f'sample-{key[0]}-{time.time_ns()}.json').write_text(json.dumps(sample));last[key]=time.time()
                except (OSError,ValueError,StopIteration) as e:
                    events.write(json.dumps(dict(unix=time.time(),pid=p.name,error=repr(e)))+'\n')
            events.write(json.dumps(dict(unix=time.time(),processes=list(now.values())))+'\n');events.flush()
            stop.wait(.2)
    (out/'pending.json').write_text(json.dumps(list(pending.values()),indent=2))
    (out/'receipt.json').write_text(json.dumps(dict(passive=True,ptrace=False,signals=False,started=start,finished=time.time(),log_end=offset,log_identity=logid)))


def attachment_marker(pid, carry, raw):
    combined=carry+raw
    found=re.search(rb'strace: Process '+str(pid).encode()+rb' attached(?:\r?\n)',combined) is not None
    return combined[-4096:],found


def trace_startup(pid, out, stop, ready=None, duration=130, limit=16*1024*1024):
    """Bounded executed Linux operations for one authenticated parent, no children."""
    import signal
    import subprocess
    if not 0 < duration <= 130 or not 0 < limit <= 16*1024*1024:
        raise ValueError('trace bounds')
    out=Path(out);out.mkdir()
    before=capture(pid)  # Refuse any existing tracer, including worker threads.
    before['maps']=Path('/proc',str(pid),'maps').read_text()
    before['fds']={}
    for fd in Path('/proc',str(pid),'fd').iterdir():
        try:before['fds'][fd.name]=os.readlink(fd)
        except FileNotFoundError:pass
    (out/'identity.json').write_text(json.dumps(before))
    cmd=['strace','-ttt','-T','-yy','-s','256','-e',
         'trace=%file,read,pread64,close,dup,dup2,dup3,fcntl,lseek,mmap,munmap,futex,recvmsg,sendmsg',
         '-e','raw=read,pread64',
         '-p',str(pid)]
    started=time.monotonic();reason='exit'
    with (out/'stdout').open('xb') as stdout,(out/'stderr').open('xb') as stderr:
        proc=subprocess.Popen(cmd,stdout=stdout,stderr=subprocess.PIPE)
        import selectors,gzip
        encoded=gzip.GzipFile(fileobj=stderr,mode="wb",mtime=0)
        selector=selectors.DefaultSelector();selector.register(proc.stderr,selectors.EVENT_READ)
        raw_bytes=0;attached_unix=None;attachment_carry=b''
        def drain():
            nonlocal raw_bytes,attached_unix,attachment_carry
            for key,_ in selector.select(0):
                raw=os.read(key.fileobj.fileno(),65536);raw_bytes+=len(raw)
                if not raw:selector.unregister(key.fileobj);continue
                attachment_carry,found=attachment_marker(pid,attachment_carry,raw)
                if attached_unix is None and found:
                    attached_unix=time.time()
                    (out/'attached.json').write_text(json.dumps(dict(unix=attached_unix,pid=pid,birth=before['birth'],status=Path('/proc',str(pid),'status').read_text())))
                encoded.write(raw);encoded.flush();stderr.flush()
        try:
            if identity(pid)['birth']!=before['birth']:raise ValueError('trace lifetime changed')
            if ready is not None:ready.set()
            while proc.poll() is None:
                drain()
                if stop.wait(.01):reason='controller stop';break
                if time.monotonic()-started>=duration:reason='duration';break
                if (out/'stderr').stat().st_size>=limit:reason='output bound';break
        finally:
            if proc.poll() is None:proc.send_signal(signal.SIGINT)
            deadline=time.monotonic()+3
            while proc.poll() is None and time.monotonic()<deadline:
                drain();time.sleep(.01)
            if proc.poll() is None:proc.kill()
            proc.wait(timeout=3)
            while selector.get_map():drain()
            encoded.close()
            selector.close();proc.stderr.close()
    try:after=capture(pid)
    except (OSError,ValueError) as error:after=dict(error=repr(error))
    (out/'after-detach.json').write_text(json.dumps(after))
    receipt=dict(attached_unix=attached_unix,watcher_ready_is_attachment=False,thread_scope='main Linux thread only; workers and children excluded',command=cmd,exit_code=proc.returncode,elapsed_seconds=time.monotonic()-started,
        reason=reason,pid=pid,birth=before['birth'],scope='parent only, Linux operations; no Darwin API inference',
        output_bytes=(out/'stderr').stat().st_size,byte_limit=limit,duration_limit=duration,
        polling_seconds=.01,raw_bytes=raw_bytes,trace_encoding='gzip of exact raw strace bytes; byte limit applies to retained compressed output',detach_grace_seconds=3,kill_grace_seconds=3,
        read_encoding='raw fd, buffer address, count, offset and return in hexadecimal; no payload or repeated fd path',
        data_loss='no filtering; parent only; attachment and detachment exclude operations outside interval',
        stdout_sha256=hashlib.sha256((out/'stdout').read_bytes()).hexdigest(),
        stderr_sha256=hashlib.sha256((out/'stderr').read_bytes()).hexdigest())
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2))
    return receipt


def parent_startup_image(maps):
    for name in ('launchd_sim','launchd_sim_trampoline'):
        if any('r-x' in line and line.endswith('/RuntimeRoot/sbin/'+name) for line in maps.splitlines()):return name
    return None


def authenticated_milestone(pid, birth, image):
    """A mapped executable file, authenticated by live device/inode and hash."""
    current=identity(pid)
    if current['birth']!=birth:raise ValueError('milestone lifetime changed')
    maps=Path('/proc',str(pid),'maps').read_text()
    st=image.stat()
    rows=[]
    for line in maps.splitlines():
        fields=line.split(maxsplit=5)
        if len(fields)!=6 or fields[5]!=str(image) or 'x' not in fields[1]:continue
        major,minor=(int(v,16) for v in fields[3].split(':'))
        if (major,minor,int(fields[4]))!=(os.major(st.st_dev),os.minor(st.st_dev),st.st_ino):
            raise ValueError('milestone mapped object mismatch')
        rows.append(line)
    if not rows:return None
    digest=hashlib.sha256(image.read_bytes()).hexdigest()
    if identity(pid)['birth']!=birth:raise ValueError('milestone lifetime changed')
    return dict(unix=time.time(),process=current,maps=maps,path=str(image),sha256=digest,
                executable_rows=rows,device=st.st_dev,inode=st.st_ino,
                meaning='passively observed executable mapping; no executed entry or syscall result')


def trace_current_parent(controller, stop, ready):
    """Watch without blocking the helper; attach once after a fresh mapped milestone."""
    candidates=json.loads((controller.OUT/'original-launchd-identities.json').read_text())
    parent_ids={int(line.split()[1]) for c in candidates for line in c['process']['status'].splitlines() if line.startswith('PPid:') and c['process']['argv'].strip()=='launchd_sim_trampoline_tank'}
    milestone=controller.RT/'System/Library/PrivateFrameworks/Espresso.framework/Espresso'
    (controller.OUT/'startup-watcher-ready.json').write_text(json.dumps(dict(unix=time.time(),ptrace_attached=False,milestone=str(milestone))))
    ready.set()
    deadline=time.monotonic()+130
    selected=None
    while not stop.is_set() and time.monotonic()<deadline:
        rows=[c['process'] for c in candidates if c['process']['argv'].strip()!='launchd_sim_trampoline_tank']
        rows.extend(p for p in controller.processes() if p['pid'] in parent_ids and p['argv'].startswith('launchd_sim '))
        for row in rows:
            pid=row['pid']
            try:
                current=identity(pid)
                maps=Path('/proc',str(pid),'maps').read_text()
                if current['birth']!=row['start'] or not current['argv'].startswith('launchd_sim '):continue
                if parent_startup_image(maps)!='launchd_sim':continue
                key=(pid,current['birth'])
                if selected is not None and selected!=key:raise ValueError('selected parent lifetime changed')
                selected=key
                observed=authenticated_milestone(pid,current['birth'],milestone)
                if observed is None:continue
                image=controller.RT/'sbin/launchd_sim'
                observed['parent_image']=authenticated_milestone(pid,current['birth'],image)
                if observed['parent_image'] is None:raise ValueError('parent image disappeared')
                (controller.OUT/'startup-image.json').write_text(json.dumps(observed))
                return trace_startup(pid,controller.OUT/'startup-trace',stop)
            except FileNotFoundError:continue
        stop.wait(.05)
    (controller.OUT/'startup-not-attached.json').write_text(json.dumps(dict(unix=time.time(),selected=selected,reason='controller stop' if stop.is_set() else 'milestone deadline')))


def sample_current(pid, out, count=40):
    """Finite passive samples; no signals or ptrace, retain transient races."""
    if not 1<=count<=100:raise ValueError('bounded sample count required')
    out=Path(out);out.mkdir()
    for index in range(count):
        try:row=capture(pid)
        except (OSError,ValueError) as error:row=dict(error=repr(error),unix=time.time())
        (out/('%03d.json'%index)).write_text(json.dumps(row))
        time.sleep(.1)



# Static pins are deliberately separate from executed-site authentication.  None
# of these records authorizes ptrace, a load, selection, release or acknowledgement.
INSTALLED_REQUEST_IMAGES = {
    'bin/launchctl': ('0cda7e7be703893aa550e17dfab0f783c637ca3484f95f452bbb7213de98b425',
                     {'_load_and_unload_cmd': 0x1000023d0}, []),
    'sbin/launchd': ('cedfb834296afea8cc194933f8bfc8f3c530be97463e8266f6fcc990f676b0e9',
        {'_job_import_bulk': 0x100004b30, '_runtime_fork': 0x100026bb0,
         '_job_start': 0x100005ad0, '_job_remove': 0x100001be0}, [
        (0x100004ba9, 'e8a2f9ffff', 'call jobmgr_import2: RDI manager, RSI item; return RAX job candidate'),
        (0x100004bae, '488b4de8488b55e0488904d1', 'store returned job at batch index: [RBP-0x20], array [RBP-0x18]'),
        (0x100005e69, 'e8420d0200', 'call runtime_fork; job pointer [RBP-8], return EAX Darwin PID'),
        (0x10000644b, '8b4d9c488b45f88988a8010000', 'store Darwin PID [RBP-0x64] at job+0x1a8'),
        (0x100026ccd, 'e84a690000', 'call fork stub; return EAX is not an authenticated Linux PID')]),
    'usr/lib/system/liblaunch.dylib': ('b5cc4b46156d4c6c3f46658f828f81b3149d54ab3099c7c7a8053107d929917e',
        {'_launch_msg': 0x45a0, '_launch_msg_internal': 0x4690}, [
        (0x4835, 'e886dfffff', 'SubmitJob lookup return RAX; key RSI'),
        (0x3e79, 'e8c2f2ffff', 'launch_data_pack call'),
        (0x4055, 'e8e0a80000', 'sendmsg stub call: EDI fd, RSI Darwin msghdr, EDX flags')])
}


# Installed disassembly candidates, authenticated against the full images above.
# These are additional static pins, never executed-site authorization.
RECEIVE_ABI_SITES = {
    'sbin/launchd': [
        (0x100020e99, '488b7818', 'ipc_callback: RDI = conncb.conn at +0x18'),
        (0x100020ea8, 'e8cdc60000', 'launchd_msg_recv: RDI launch_t, RSI callback, RDX conncb'),
        (0x100020fd8, '48897df8488975f0', 'ipc_readmsg saves RDI decoded message, RSI conncb'),
        (0x1000217b8, 'e87333feff', 'SubmitJob array dispatch: RDI selected batch'),
    ],
    'usr/lib/system/liblaunch.dylib': [
        (0x2ddc, '83784000', 'launch_t.which at +0x40 selects fd +0x44 or +0x48'),
        (0x2a56, '483b4110', 'launch_data array count at +0x10'),
        (0x2a71, '488b4008', 'launch_data array pointer at +8; entries stride8'),
        (0x5345, 'ffd0', 'decoded receive callback: RDI root, RSI conncb; return 0x5347'),
    ],
}


def decode_launch_data(read, address):
    """Bounded read-only decoder for the pinned x86_64 in-memory layout.

    Caller must hold the process stopped and authenticate the installed ABI.
    Returned values alone prove neither execution nor connection association.
    Shared/cyclic nodes, duplicate keys and unsupported value types refuse.
    """
    seen = set()
    budget = 65536

    def exact(pointer, size):
        nonlocal budget
        if type(pointer) is not int or pointer <= 0 or not 0 < size <= budget:
            raise ValueError('launch_data read extent/budget')
        raw = read(pointer, size)
        if len(raw) != size:
            raise ValueError('launch_data short read')
        budget -= size
        return raw

    def node(pointer, depth=0):
        if depth > 16 or len(seen) >= 256 or pointer in seen:
            raise ValueError('launch_data cycle/alias/depth/node bound')
        seen.add(pointer)
        kind, value, count = struct.unpack('<QQQ', exact(pointer, 24))
        if kind in (1, 2):
            if count > 128 or (kind == 1 and count % 2):
                raise ValueError('launch_data array/dictionary extent')
            pointers = struct.unpack('<'+'Q'*count, exact(value, count*8)) if count else ()
            children = [node(p, depth+1) for p in pointers]
            if kind == 2:
                return children
            result = {}
            for key, item in zip(children[::2], children[1::2]):
                if not isinstance(key, str) or not key or key in result:
                    raise ValueError('launch_data duplicate/invalid dictionary key')
                result[key] = item
            return result
        if kind == 7:
            if count > 4096:
                raise ValueError('launch_data string extent')
            raw = exact(value, count+1)
            if raw[-1:] != b'\0' or b'\0' in raw[:-1]:
                raise ValueError('launch_data string termination')
            return raw[:-1].decode('utf-8', errors='strict')
        if kind == 6:
            if value not in (0, 1):
                raise ValueError('launch_data bool value')
            return bool(value)
        if kind == 4:
            return struct.unpack('<q', struct.pack('<Q', value))[0]
        raise ValueError('unsupported launch_data type '+str(kind))

    return node(address)


def select_submit_item(message, batch_index, item, plist_bytes):
    """Exact decoded material comparison; deliberately emits no readiness/ack.

    This may only be used after an independently executed connection/message join.
    It cannot establish that join from plist bytes or Label equality.
    """
    import plistlib
    def same(left, right):
        if type(left) is not type(right):
            return False
        if isinstance(left, dict):
            return (all(type(k) is str for k in left) and
                    all(type(k) is str for k in right) and left.keys() == right.keys() and
                    all(same(left[k], right[k]) for k in left))
        if isinstance(left, list):
            return len(left) == len(right) and all(same(a, b) for a, b in zip(left, right))
        return left == right

    batch = message.get('SubmitJob') if isinstance(message, dict) else None
    if not isinstance(batch, list) or not batch or len(batch) > 64:
        raise ValueError('SubmitJob batch extent/type')
    if type(batch_index) is not int or not 0 <= batch_index < len(batch):
        raise ValueError('SubmitJob selected index')
    if not same(batch[batch_index], item) or sum(same(v, item) for v in batch) != 1:
        raise ValueError('SubmitJob item mismatch/ambiguous batch')
    if not isinstance(plist_bytes, bytes) or not 0 < len(plist_bytes) <= 65536:
        raise ValueError('SubmitJob plist extent')
    expected = plistlib.loads(plist_bytes)
    if not same(expected, item) or not isinstance(item, dict):
        raise ValueError('SubmitJob exact plist mismatch')
    label, argv = item.get('Label'), item.get('ProgramArguments')
    if not isinstance(label, str) or not label or not isinstance(argv, list) or not argv:
        raise ValueError('SubmitJob Label/argv absent')
    if any(not isinstance(v, str) or not v or '\0' in v for v in [label, *argv]):
        raise ValueError('SubmitJob Label/argv malformed')
    return dict(batch_index=batch_index, label=label, argv=argv,
                plist_sha256=hashlib.sha256(plist_bytes).hexdigest(),
                plist_hex=plist_bytes.hex(), association_proved=False,
                production_ready=False, acknowledged=False)


def read_darwin_sendmsg(read, address):
    """Snapshot the pinned x86_64 Darwin msghdr/iovec input while stopped.

    Ancillary data and destination overrides need a separate authenticated ABI;
    refuse them rather than silently losing descriptor/connection semantics.
    This is material capture only, never evidence that sendmsg executed.
    """
    budget = 65536

    def exact(pointer, size):
        nonlocal budget
        if type(pointer) is not int or pointer <= 0 or not 0 < size <= budget:
            raise ValueError('sendmsg read bound')
        raw = read(pointer, size)
        if len(raw) != size:
            raise ValueError('sendmsg short read')
        budget -= size
        return raw

    # Darwin uses 32-bit socklen_t, iovlen and controllen, unlike Linux.
    name, namelen, iov, count, control, controllen, flags = struct.unpack(
        '<QI4xQi4xQIi', exact(address, 48))
    if name or namelen or control or controllen or flags:
        raise ValueError('unsupported sendmsg name/control/flags')
    if not 1 <= count <= 16:
        raise ValueError('sendmsg iovec count')
    vectors = exact(iov, count*16)
    chunks = []
    for index in range(count):
        pointer, size = struct.unpack_from('<QQ', vectors, index*16)
        if size:
            chunks.append(exact(pointer, size))
    if not chunks:
        raise ValueError('empty sendmsg payload')
    return b''.join(chunks)


def decode_launch_wire(raw):
    """Decode one complete bounded liblaunch frame without rewriting its bytes.

    Reference: liblaunch.c:167-171,698-869 in the read-only Darling clone.
    Installed pack/unpack execution and connection provenance remain separate.
    Pointer/padding words left uninitialized by pack are deliberately ignored.
    """
    if not isinstance(raw, bytes) or not 40 <= len(raw) <= 65536:
        raise ValueError('launch wire frame extent')
    magic, length = struct.unpack_from('<QQ', raw)
    if magic != 0xd2fea02366b39a41 or length != len(raw):
        raise ValueError('launch wire header')
    offset = 16
    nodes = 0

    def take(size):
        nonlocal offset
        if size < 0 or size > len(raw)-offset:
            raise ValueError('launch wire truncated material')
        value = raw[offset:offset+size]
        offset += size
        return value

    def node(depth=0):
        nonlocal nodes
        nodes += 1
        if nodes > 256 or depth > 16:
            raise ValueError('launch wire node/depth bound')
        kind, value, count = struct.unpack('<QQQ', take(24))
        if kind in (1, 2):
            if count > 128 or (kind == 1 and count % 2):
                raise ValueError('launch wire collection bound')
            take(count*8)
            values = [node(depth+1) for _ in range(count)]
            if kind == 2:
                return values
            result = {}
            for key, item in zip(values[::2], values[1::2]):
                if type(key) is not str or not key or key in result:
                    raise ValueError('launch wire duplicate/invalid key')
                result[key] = item
            return result
        if kind == 7:
            if count > 4096:
                raise ValueError('launch wire string bound')
            text = take((count+8)//8*8)[:count+1]
            if text[-1:] != b'\0' or b'\0' in text[:-1]:
                raise ValueError('launch wire string termination')
            return text[:-1].decode('utf-8', errors='strict')
        if kind == 4:
            return struct.unpack('<q', struct.pack('<Q', value))[0]
        if kind == 6 and value in (0, 1):
            return bool(value)
        raise ValueError('unsupported launch wire type/value '+str(kind))

    result = node()
    if offset != len(raw):
        raise ValueError('launch wire trailing material')
    return result


class LaunchWireSequence:
    """Bounded successful byte stream for one independently authenticated lifetime.

    Entries are snapshots at executed sendmsg entry; results are the signed
    Darwin return at its matching return site. Caller supplies the same opaque
    connection lifetime at both sites. This class does not authenticate that
    lifetime or associate a peer: identical payloads never prove a connection.
    """
    def __init__(self, connection):
        if not isinstance(connection, dict) or not connection:
            raise ValueError('nonempty connection lifetime required')
        import copy
        self.connection = copy.deepcopy(connection)
        self.pending = None
        self.buffer = b''
        self.sequence = 0
        self.events = 0
        self.total = 0
        self.failed = False

    def entry(self, connection, payload):
        if (self.failed or connection != self.connection or self.pending is not None or
                not isinstance(payload, bytes) or not 0 < len(payload) <= 65536 or self.events >= 128):
            self.failed = True
            raise ValueError('sendmsg connection/entry/order/bound')
        self.events += 1
        self.pending = payload

    def returned(self, connection, result):
        try:
            if (self.failed or connection != self.connection or self.pending is None or
                    type(result) is not int or result < -1 or result > len(self.pending)):
                raise ValueError('sendmsg connection/return/order/bound')
            payload, self.pending = self.pending, None
            if result == -1:
                return []  # No bytes accepted; errno/retry policy belongs to caller.
            if result == 0:
                raise ValueError('sendmsg zero progress')
            self.total += result
            if self.total > 1024*1024 or len(self.buffer)+result > 65536:
                raise ValueError('sendmsg stream byte bound')
            self.buffer += payload[:result]
            frames = []
            while len(self.buffer) >= 16:
                magic, size = struct.unpack_from('<QQ', self.buffer)
                if magic != 0xd2fea02366b39a41 or not 40 <= size <= 65536:
                    raise ValueError('sendmsg stream framing')
                if len(self.buffer) < size:
                    break
                raw, self.buffer = self.buffer[:size], self.buffer[size:]
                material = decode_launch_wire(raw)
                self.sequence += 1
                frames.append(dict(sequence=self.sequence, wire_hex=raw.hex(),
                    wire_sha256=hashlib.sha256(raw).hexdigest(), material=material,
                    connection_associated=False, production_ready=False))
            return frames
        except BaseException:
            self.failed = True
            raise

    def finish(self):
        if self.failed or self.pending is not None or self.buffer:
            raise ValueError('sendmsg incomplete/failed stream')


def authenticate_static_request_image(raw, digest, symbols, sites):
    """Check a full backing and exact unslid bytes; never infer execution/slide."""
    from xsim.macho import MachO
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError('request image hash mismatch')
    image = MachO(raw)
    for name, address in symbols.items():
        if image.symbols.get(name) != address:
            raise ValueError('request symbol site mismatch: '+name)
    checked = []
    for address, encoded, abi in sites:
        if not address or not isinstance(abi, str) or not abi.strip():
            raise ValueError('nonempty request site/ABI pins required')
        expected = bytes.fromhex(encoded)
        if not 0 < len(expected) <= 64:
            raise ValueError('request site extent')
        offset = image.file_offset(address)
        if image.data[offset:offset+len(expected)] != expected:
            raise ValueError('request instruction site mismatch: '+hex(address))
        checked.append(dict(unslid_address=hex(address), slice_file_offset=offset,
                            bytes=encoded, static_abi_candidate=abi))
    return dict(sha256=digest, architecture='x86_64', slice_sha256=hashlib.sha256(image.data).hexdigest(),
                symbols={n:hex(a) for n,a in symbols.items()}, sites=checked,
                executed=False, mapped_slide=None, dynamic_abi_authenticated=False)


def authenticate_mapped_request(pid, relative, backing=None):
    """Authenticate executable mapping identity and slide for each pinned site.

    The descriptor and maps must refer to the same inode/device. A FAT slice's
    offset is included; a basename or process name never authenticates a map.
    """
    from xsim.macho import MachO
    digest, symbols, sites = INSTALLED_REQUEST_IMAGES[relative]
    sites = [*sites, *RECEIVE_ABI_SITES.get(relative, [])]
    target = exec_path.identity(pid)
    root = Path('/proc',str(pid))
    maps = (root/'maps').read_text()
    paths = {line.split(None,5)[5] for line in maps.splitlines()
             if len(line.split(None,5))==6 and line.split(None,5)[5].endswith('/'+relative)}
    if backing is None and len(paths)!=1:
        raise ValueError('mapped backing path absent/ambiguous: '+relative)
    path = Path(backing) if backing is not None else root/'root'/next(iter(paths)).lstrip('/')
    mapped_path = str(backing) if backing is not None else next(iter(paths))
    descriptors=[]
    with path.open('rb') as stream:
        st = os.fstat(stream.fileno())
        raw = stream.read(16*1024*1024+1)
        checked = authenticate_static_request_image(raw,digest,symbols,sites)
        verified=exec_path.held_child_backing(pid,{mapped_path:digest},
            lambda kind,**data:descriptors.append(dict(kind=kind,**data)))
        image = MachO(raw)
        slice_offset = 0
        if raw[:4] == b'\xca\xfe\xba\xbe':
            count = struct.unpack_from('>I',raw,4)[0]
            offsets = [struct.unpack_from('>5I',raw,8+20*i) for i in range(count)]
            slice_offset = next(a[2] for a in offsets if a[0] == 0x1000007)
        rows = []
        for line in maps.splitlines():
            fields=line.split(None,5)
            device=tuple(int(v,16) for v in fields[3].split(':'))
            if len(fields)==6 and fields[5]==mapped_path and int(fields[4])==st.st_ino:
                rows.append(fields)
        resolved = []
        for address, encoded, abi in sites:
            offset = slice_offset+image.file_offset(address)
            candidates=[]
            for fields in rows:
                low,high=[int(v,16) for v in fields[0].split('-')]
                start=int(fields[2],16)
                if 'x' in fields[1] and start<=offset and offset+len(bytes.fromhex(encoded))<=start+high-low:
                    candidates.append((low+offset-start,fields))
            if len(candidates)!=1:
                raise ValueError('mapped site absent/ambiguous: '+relative+' '+hex(address)+' candidates='+str(len(candidates)))
            live,fields=candidates[0]
            observed=memory(pid,live,len(bytes.fromhex(encoded)))
            if observed.hex()!=encoded:
                raise ValueError('mapped instruction bytes mismatch: '+relative+' '+hex(live)+' expected='+encoded+' observed='+observed.hex())
            resolved.append(dict(unslid=address,address=live,slide=live-address,bytes_hex=encoded,abi=abi,mapping=fields))
        if len({r['slide'] for r in resolved})!=1 and resolved:
            raise ValueError('inconsistent mapped image slides')
        after=os.fstat(stream.fileno())
        fields=('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns')
        if any(getattr(st,n)!=getattr(after,n) for n in fields) or target!=exec_path.identity(pid):
            raise ValueError('mapped image/lifetime changed')
    checked.update(target=target,sites=resolved,maps=maps,mapped_authenticated=True,
                   metadata={n:getattr(after,n) for n in fields},
                   verified_backing=verified,descriptor_evidence=descriptors)
    return checked


def semantic_request_preflight(root=Path('/usr/libexec/darling')):
    """Read-only installed-image refusal, with the first unsupported edge named.

    This does not attach and cannot manufacture a material production witness.
    A later producer must independently prove execution, connection association,
    item acceptance, allocation/retirement and Darwin/Linux lifetime joins.
    """
    import stat
    images = {}
    for relative, (digest, symbols, sites) in INSTALLED_REQUEST_IMAGES.items():
        path = Path(root)/relative
        with path.open('rb') as stream:
            before = os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_size > 16*1024*1024:
                raise ValueError('request backing extent/type')
            raw = stream.read(16*1024*1024+1)
            checked = authenticate_static_request_image(raw, digest, symbols, [*sites, *RECEIVE_ABI_SITES.get(relative, [])])
            after = os.fstat(stream.fileno())
        fields = ('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns')
        if any(getattr(before,n) != getattr(after,n) for n in fields):
            raise ValueError('request backing changed during authentication')
        checked.update(path=str(path), metadata={n:getattr(after,n) for n in fields})
        images[relative] = checked
    return dict(schema='native-request-static-preflight-v1', images=images,
        static_authenticated=True, production_ready=False, armed=False,
        acknowledged=False, ptrace_attached=False, original_loads=0,
        unsupported_field='client.send.connection_message_sequence -> daemon.import.batch_item',
        interface='liblaunch _launchd_msg_send sendmsg@0x4055 -> host launchd _job_import_bulk@0x100004b30',
        minimal_dependency='Qualified no-text-patch executed-site observer associating the actual client socket/message with daemon ipc_callback and the selected import item; at pinned client send0x4055/return0x405a, daemon ipc_callback call0x100020ea8 (conncb+0x18), decoded callback liblaunch0x5345 (RDI root/RSI conncb), SubmitJob call0x1000217b8 and selected item0x100004ba9. Bounded in-memory and reference-layout wire/msghdr decoders exist, but installed wire ABI, mapped slides, executed entry/return and actual connection lifetime/peer association remain unqualified. Static bytes or identical wire payloads alone cannot provide this edge.')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--sample-pid',type=int);parser.add_argument('--output',required=True)
    parser.add_argument('--semantic-preflight',action='store_true')
    args=parser.parse_args()
    if args.semantic_preflight:
        if args.sample_pid is not None:parser.error('choose sample or static semantic preflight')
        with Path(args.output).open('x') as output:
            output.write(json.dumps(semantic_request_preflight(),indent=2)+'\n')
        raise SystemExit(2) # Measured refusal, never a production qualification.
    if args.sample_pid is None:parser.error('--sample-pid required for passive samples')
    sample_current(args.sample_pid,args.output)
