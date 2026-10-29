#!/usr/bin/env python3
"""Passive identity collection and qualified hardware sites in original SimulatorHID."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

SITES={'decode':0x5e3c,'service':0x9b91,'dispatch':0x814d}

def census():
    rows=[]
    for p in Path('/proc').iterdir():
        if not p.name.isdecimal(): continue
        try:
            fields=(p/'stat').read_text().rsplit(')',1)[1].split(); maps=(p/'maps').read_text()
            if fields[0]=='Z' or '/RuntimeRoot/' not in maps:continue
            rows.append(dict(pid=int(p.name),birth=fields[19],argv=(p/'cmdline').read_bytes().decode().replace('\0',' '),maps=maps,status=(p/'status').read_text(),namespace=os.readlink(p/'ns/pid')))
        except (FileNotFoundError,ProcessLookupError):pass
    return rows

def identity(pid,birth):
    p=Path('/proc')/str(pid)
    assert (p/'stat').read_text().rsplit(')',1)[1].split()[19]==birth
    row=next(r for r in census() if r['pid']==pid)
    assert row['argv'].strip().endswith('/usr/libexec/backboardd')
    return row

def passive_identity(row):
    """Authenticate mapped backboardd bytes and lifetime without attaching."""
    from observer_mapped_image import checked_image_site
    row=identity(row['pid'],row['birth']);p=Path('/proc')/str(row['pid'])
    line=next(x for x in row['maps'].splitlines() if x.endswith('/RuntimeRoot/usr/libexec/backboardd') and 'r-x' in x)
    address=int(line.split('-')[0],16)
    image=p/'root'/line.split(maxsplit=5)[5].lstrip('/')
    digest=hashlib.sha256(image.read_bytes()).hexdigest()
    with (p/'mem').open('rb',buffering=0) as mem:
        def read(a,n):mem.seek(a);return mem.read(n)
        row['original_backboardd_proof']=checked_image_site(row['pid'],row['maps'],'/RuntimeRoot/usr/libexec/backboardd',address,digest,read)
    assert identity(row['pid'],row['birth'])['namespace']==row['namespace']
    return row

def initialization_join(text, candidate):
    armed=False
    for line in text.splitlines():
        if line.startswith('SELECTION_ARMED '):
            row=json.loads(line.split(' ',1)[1])
            armed=(row['pid']==candidate['pid'] and row['birth']==candidate['birth'] and row['namespace']==candidate['namespace'])
        if armed and line.startswith('SELECTION_BOUNDARY '):
            row=json.loads(line.split(' ',1)[1])
            if row['pid']==candidate['pid'] and row['name']=='backboardd_main' and row['proof']['sha256']=='f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f':return row
    return None

def startup_suffix(path, before, candidates, strict=False, authenticate=None):
    """Fresh suffix only; Darwin PID must join this authenticated Linux lifetime."""
    import re
    if not path.exists():return dict(matched=[],suffix='',sha256=None)
    with path.open('rb') as stream:
        stat=os.fstat(stream.fileno());offset=before[1] if stat.st_ino==before[0] else 0
        if stat.st_size<offset:raise RuntimeError('startup log truncated')
        stream.seek(offset);raw=stream.read()
        if path.stat().st_ino!=stat.st_ino:raise RuntimeError('startup log rotated during read')
    text=raw.decode(errors='replace');matched=[];proofs=[]
    for row in candidates:
        ids=next((l.split()[1:] for l in row['status'].splitlines() if l.startswith('NSpid:')),[])
        if ids and re.search(r'backboardd\['+re.escape(ids[-1])+r'(?::|\])[^\n]*startup complete',text):
            authenticated=(authenticate or passive_identity)(row)
            if strict:
                for key in ('pid','birth','namespace'):
                    if authenticated[key]!=row[key]:raise RuntimeError('startup lifetime/NSpid mismatch: '+key)
                actual_ids=next((l.split()[1:] for l in authenticated['status'].splitlines() if l.startswith('NSpid:')),[])
                if actual_ids!=ids:raise RuntimeError('startup lifetime/NSpid mismatch')
                if not any('/RuntimeRoot/usr/libexec/backboardd' in line and 'r-x' in line for line in row['maps'].splitlines()):raise RuntimeError('startup mapping missing')
            proofs.append(authenticated)
            if authenticated['original_backboardd_proof']['sha256']!='f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f':
                raise RuntimeError('unexpected original backboardd image')
            matched.append(row['pid'])
    return dict(inode=stat.st_ino,offset=offset,size=stat.st_size,suffix=text,sha256=hashlib.sha256(raw).hexdigest(),matched=matched,proofs=proofs)

BACKBOARDD_SHA='f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f'

class MarkerCursor:
    """An open prelaunch cursor; never accepts a replacement or rewritten prefix."""
    def __init__(self,path,attempt):
        self.path=Path(path);self.attempt=attempt
        self.stream=self.path.open('rb');self.stat=os.fstat(self.stream.fileno())
        self.prefix=self.stream.read();self.offset=len(self.prefix)
    def suffix(self,attempt):
        if attempt!=self.attempt:raise RuntimeError('wrong attempt')
        stat=self.path.stat();fdstat=os.fstat(self.stream.fileno())
        if (stat.st_dev,stat.st_ino)!=(self.stat.st_dev,self.stat.st_ino):raise RuntimeError('marker log rotated')
        if fdstat.st_size<self.offset:raise RuntimeError('marker log truncated')
        self.stream.seek(0)
        if self.stream.read(self.offset)!=self.prefix:raise RuntimeError('marker log prefix rewritten')
        raw=self.stream.read(1048577)
        if len(raw)>1048576:raise RuntimeError('marker suffix exceeds bound')
        if self.path.stat().st_ino!=stat.st_ino:raise RuntimeError('marker log rotated during read')
        return dict(attempt=attempt,device=stat.st_dev,inode=stat.st_ino,offset=self.offset,
                    raw_hex=raw.hex(),sha256=hashlib.sha256(raw).hexdigest())
    def close(self):self.stream.close()

def process_lifetime(pid):
    p=Path('/proc')/str(pid)
    stat=(p/'stat').read_text().rsplit(')',1)[1].split()
    if stat[0]=='Z':raise RuntimeError('process is zombie')
    status=(p/'status').read_text()
    return dict(pid=pid,birth=stat[19],namespace=os.readlink(p/'ns/pid'),
                nspid=next(l.split()[1:] for l in status.splitlines() if l.startswith('NSpid:')),
                argv=(p/'cmdline').read_bytes().hex())

def present_image(expected,suffix,digest):
    from observer_mapped_image import checked_image_site
    pid=expected['pid'];p=Path('/proc')/str(pid)
    if process_lifetime(pid)!=expected:raise RuntimeError('process lifetime mismatch')
    maps=(p/'maps').read_text()
    line=next(l for l in maps.splitlines() if l.endswith(suffix) and 'r-x' in l)
    address=int(line.split('-')[0],16)
    with (p/'mem').open('rb',buffering=0) as mem:
        def read(a,n):mem.seek(a);return mem.read(n)
        proof=checked_image_site(pid,maps,suffix,address,digest,read)
    if process_lifetime(pid)!=expected:raise RuntimeError('process lifetime changed during image authentication')
    return proof

def descriptor_routes(pid,cursor):
    rows=[]
    for fd in (Path('/proc')/str(pid)/'fd').iterdir():
        try:
            stat=fd.stat()
            rows.append(dict(fd=int(fd.name),target=os.readlink(fd),device=stat.st_dev,inode=stat.st_ino,
                             matches_log=(stat.st_dev,stat.st_ino)==(cursor.stat.st_dev,cursor.stat.st_ino),
                             fdinfo=(fd.parent.parent/'fdinfo'/fd.name).read_text()))
        except OSError as ex:rows.append(dict(fd=int(fd.name),error=str(ex)))
    return rows

def marker_gate(cursor,attempt,expected,suffix,digest):
    import re
    proof=present_image(expected,suffix,digest)
    receipt=cursor.suffix(attempt)
    raw=bytes.fromhex(receipt['raw_hex'])
    pattern=rb'backboardd\['+expected['nspid'][-1].encode()+rb'(?::|\])[^\n]*StartWindowServer: main display info:'
    if not re.search(pattern,raw):return None
    receipt.update(lifetime=expected,image=proof,descriptors=descriptor_routes(expected['pid'],cursor),
                   attribution_limit='Descriptor routing does not prove historical writer or logging-frame execution.')
    present_image(expected,suffix,digest)
    return receipt

def snapshot_frames():
    """GDB entry: one stopped all-thread sample, no breakpoints or continue loop."""
    import gdb
    pid=gdb.selected_inferior().pid
    maps=(Path('/proc')/str(pid)/'maps').read_text();rows=[];images={}
    for thread in gdb.selected_inferior().threads():
        thread.switch();frames=[];frame=gdb.newest_frame()
        for _ in range(12):
            if frame is None:break
            try:
                pc=int(frame.pc());row=dict(pc=pc,name=frame.name(),unwind_limit='Unwound PCs are not paired call/return observations.')
                line=next((l for l in maps.splitlines() if int(l.split('-')[0],16)<=pc<int(l.split('-')[1].split()[0],16)),None)
                if line:
                    row['mapping']=line;row['mapping_offset']=pc-int(line.split('-')[0],16)
                    fields=line.split(maxsplit=5)
                    if len(fields)==6 and fields[5].startswith('/'):
                        from observer_mapped_image import checked_image_site
                        image=Path('/proc')/str(pid)/'root'/fields[5].lstrip('/')
                        try:
                            if str(image) not in images:
                                data=image.read_bytes();images[str(image)]=(data,hashlib.sha256(data).hexdigest())
                            data,digest=images[str(image)]
                            row['image']=checked_image_site(pid,maps,fields[5],pc,digest,lambda a,n:gdb.selected_inferior().read_memory(a,n))
                            row['preceding_bytes']=bytes(gdb.selected_inferior().read_memory(pc-8,8)).hex()
                            row['preceding_bytes_limit']='Raw preceding bytes; a call instruction requires immutable disassembly confirmation.'
                            try:
                                import struct
                                from xsim.macho import MachO
                                macho=MachO(data);slice_offset=0
                                if data[:4]==bytes.fromhex('cafebabe'):
                                    for i in range(struct.unpack_from('>I',data,4)[0]):
                                        cpu,_,off,_,_=struct.unpack_from('>5I',data,8+20*i)
                                        if cpu==0x01000007:slice_offset=off;break
                                offset=row['image']['file_offset']-slice_offset
                                segment=next(seg for seg in macho.segments if seg.file_offset<=offset<seg.file_offset+seg.file_size)
                                row['vm_address']=segment.address+offset-segment.file_offset
                                row['vm_offset']=row['vm_address']-min(seg.address for seg in macho.segments if seg.file_size)
                            except Exception as ex:row['vm_limit']=str(ex)
                        except Exception as ex:row['image_limit']=str(ex)
                frames.append(row);frame=frame.older()
            except Exception as ex:
                frames.append(dict(error=str(ex)));break
        registers={}
        for name in ('rip','rsp','rbp','rax','rdi','rsi','rdx','rcx','r8','r9','r10','r11','r12','r13','r14','r15','eflags'):
            try:registers[name]=int(gdb.newest_frame().read_register(name))
            except Exception as ex:registers[name]=str(ex)
        rows.append(dict(ptid=thread.ptid,registers=registers,frames=frames))
    gdb.write('POST_MARKER_SNAPSHOT '+json.dumps(rows)+'\n')

def post_marker_snapshot(cursor,attempt,expected,suffix,digest,timeout=20):
    gate=marker_gate(cursor,attempt,expected,suffix,digest)
    if gate is None:raise RuntimeError('fresh same-PID marker absent')
    pid=expected['pid'];token=os.pidfd_open(pid)
    try:
        present_image(expected,suffix,digest)
        command=['gdb','-q','-nx','-batch','-p',str(pid),'-ex','set pagination off',
                 '-ex','handle SIG35 nostop noprint pass','-ex','handle SIGTRAP nostop noprint pass',
                 '-ex',"python import sys;sys.path.insert(0,"+repr(str(Path(__file__).resolve().parent))+");sys.path.insert(0,"+repr(str(Path(__file__).resolve().parents[1]))+");import observe_display_backboardd_hid as h;h.snapshot_frames()",'-ex','detach']
        start=time.monotonic()
        timed_out=False
        try:result=subprocess.run(command,capture_output=True,text=True,timeout=timeout)
        except subprocess.TimeoutExpired as ex:
            # subprocess.run kills and reaps GDB before raising; verify the same
            # lifetime and every remaining task below, and retain partial output.
            timed_out=True
            decode=lambda value:value.decode(errors='replace') if isinstance(value,bytes) else (value or '')
            result=subprocess.CompletedProcess(command,124,decode(ex.stdout),decode(ex.stderr))
        after=present_image(expected,suffix,digest)
        tasks=[]
        for task in (Path('/proc')/str(pid)/'task').iterdir():
            status=(task/'status').read_text();tracer=next(l.split()[1] for l in status.splitlines() if l.startswith('TracerPid:'))
            if tracer!='0':raise RuntimeError('snapshot task remains traced')
            tasks.append(dict(tid=int(task.name),tracer=tracer))
        cursor.suffix(attempt)
        receipt=dict(gate=gate,after=after,command=command,timed_out=timed_out,exit_code=result.returncode,stdout=result.stdout,stderr=result.stderr,
                     elapsed_seconds=time.monotonic()-start,untraced_tasks=tasks,descriptors_after=descriptor_routes(pid,cursor))
        if result.returncode or 'POST_MARKER_SNAPSHOT ' not in result.stdout or 'detached' not in result.stdout.lower():
            raise RuntimeError('snapshot failed: '+json.dumps(receipt))
        return receipt
    finally:os.close(token)

def arm(sites):
    """Runs in GDB. Hardware breakpoints preserve Apple text bytes."""
    import gdb
    class Site(gdb.Breakpoint):
        def __init__(self,name,address):
            self.label=name
            super().__init__('*'+hex(address),type=gdb.BP_HARDWARE_BREAKPOINT,internal=False)
        def stop(self):
            gdb.write('HID_SITE '+self.label+'\n')
            gdb.execute('info registers rip rdi rsi rdx rcx rax')
            gdb.execute('bt 12')
            return False
    for name,address in sites.items():Site(name,address)
    gdb.write('HID_OBSERVER_ARMED\n')

def gdb_command(pid,sites):
    module=Path(__file__).resolve()
    return ['gdb','-q','-nx','-batch','-p',str(pid),'-ex','set pagination off','-ex','handle SIG35 nostop noprint pass','-ex','handle SIGTRAP nostop noprint pass','-ex',"python import sys;sys.path.insert(0,"+repr(str(module.parent))+");import observe_display_backboardd_hid as h;h.arm("+repr(sites)+")",'-ex','continue','-ex','thread apply all bt 10','-ex','detach']

def attach(pid,birth):
    from observer_mapped_image import checked_image_site
    row=identity(pid,birth);p=Path('/proc')/str(pid)
    line=next(x for x in row['maps'].splitlines() if '/SimulatorHID.framework/SimulatorHID' in x and 'r-x' in x)
    base=int(line.split('-')[0],16)
    canonical=Path(line.split(maxsplit=5)[5]); digest=hashlib.sha256(canonical.read_bytes()).hexdigest()
    sites={n:base+v for n,v in SITES.items()}
    with (p/'mem').open('rb',buffering=0) as mem:
        def read(address,count):mem.seek(address);return mem.read(count)
        row['proof']={n:checked_image_site(pid,row['maps'],'/SimulatorHID.framework/SimulatorHID',v,digest,read) for n,v in sites.items()}
    with (p/'mem').open('rb',buffering=0) as mem:
        def read(address,count):mem.seek(address);return mem.read(count)
        line=next(x for x in row['maps'].splitlines() if x.endswith('/RuntimeRoot/usr/libexec/backboardd') and 'r-x' in x)
        address=int(line.split('-')[0],16);canonical=Path(line.split(maxsplit=5)[5]);digest=hashlib.sha256(canonical.read_bytes()).hexdigest()
        row['original_backboardd_proof']=checked_image_site(pid,row['maps'],'/RuntimeRoot/usr/libexec/backboardd',address,digest,read)
    assert identity(pid,birth)['namespace']==row['namespace']
    print(json.dumps(row),flush=True)
    return subprocess.call(gdb_command(pid,sites))

def initialization_command(pid, entry, loader=None, selected_header=False):
    from observe_display_hid_registrar import gdb_command as command
    command=[arg.replace('r.selection_trace()', 'r.selection_trace('+repr([(entry,'backboardd_main')])+(', loader='+repr(loader) if loader is not None else '')+')') for arg in command(pid,True)]
    if selected_header:
        command=[arg.replace('r.selection_trace(', 'import observe_display_backboardd_hid as h;import functools;h.arm_loader=functools.partial(h.arm_loader,selected_header=True);r.selection_trace(') for arg in command]
    return command


def initialize(pid,birth,selected_header=False):
    import signal
    from observe_display_hid_parent import main_address
    token=os.pidfd_open(pid)
    try:
        row=identity(pid,birth)
        signal.pidfd_send_signal(token,signal.SIGSTOP)
        end=time.monotonic()+3
        while Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[0] not in ('T','t'):
            if time.monotonic()>end:raise TimeoutError('backboardd stop')
            time.sleep(.001)
        row=passive_identity(row)
        line=next(x for x in row['maps'].splitlines() if x.endswith('/RuntimeRoot/usr/libexec/backboardd') and 'r-x' in x)
        image=Path(f'/proc/{pid}/root')/line.split(maxsplit=5)[5].lstrip('/')
        entry=main_address(image,int(line.split('-')[0],16))
        print('INITIALIZATION_IDENTITY '+json.dumps(dict(identity=row,entry=entry)),flush=True)
        maps=row['maps']
        line=next(x.split(maxsplit=5) for x in maps.splitlines() if 'x' in x.split()[1] and x.endswith('/usr/lib/dyld'))
        dyld=Path(f'/proc/{pid}/root')/line[5].lstrip('/')
        assert hashlib.sha256(dyld.read_bytes()).hexdigest()=='d4d4ccae837448409615f226290497e8d3ce98f3e64591df07fea67afe1e7f5f'
        address=int(line[0].split('-')[0],16)+960329-int(line[2],16)
        return subprocess.call(initialization_command(pid,entry,address,selected_header))
    finally:
        try:signal.pidfd_send_signal(token,signal.SIGCONT)
        except ProcessLookupError:pass
        os.close(token)


SELECTED_SUFFIX='/RuntimeRoot/usr/lib/dyld_sim'
SELECTED_SHA='45e2b52ae13d2b86ed8e8076d7339dd3dc2bf64f61d1ab35d150d043a9775e9b'
SELECTED_HOST_SHA='d4d4ccae837448409615f226290497e8d3ce98f3e64591df07fea67afe1e7f5f'
SELECTED_SITES=(960329,1048709,1048714)
SELECTED_STUB=bytes.fromhex('8b4424084989ca')
SELECTED_SAMPLE='fade0c020000144b0002040000000000000000ab00000058000000020000009d0009c3b02002000c000000000000000000000000000000000000000000000000'

def arm_loader(gdb, address, proof, emit, read, reg, post_read=False, selected_header=False):
    """Four reads at one authenticated syscall site; no syscall-wide tracing."""
    import struct
    if post_read and selected_header:raise ValueError('selected header conflicts with post-read')
    pid=gdb.selected_inferior().pid
    lifetime=(Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19],os.readlink(f'/proc/{pid}/ns/pid'))
    selected_armed=False;selected_done=False;selected_thread=None
    assert read(address,3)==b'\x0f\x05\xc3'
    pending={}; completed=0; hooks=[]; other={}; other_count=0; caller_count=0; post_armed=False; post_pending=None; post_done=False
    class Return(gdb.Breakpoint):
        def __init__(self,pc,entry):
            self.entry=entry
            super().__init__('*'+hex(pc),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True)
        def stop(self):
            nonlocal caller_count, post_armed, selected_armed, selected_thread
            entry=self.entry
            if list(gdb.selected_thread().ptid)!=entry['thread'] or reg('rsp')!=entry['rsp']+8:
                if entry.get('selected_header'):raise RuntimeError('selected caller thread/stack mismatch')
                return False
            if entry.get('selected_header'):
                current=proof(reg('rip'))
                if current['sha256']!=SELECTED_HOST_SHA or current['file_offset']!=SELECTED_SITES[2]:raise RuntimeError('selected caller mapping mismatch')
                if (Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19],os.readlink(f'/proc/{pid}/ns/pid'))!=lifetime:raise RuntimeError('selected caller lifetime mismatch')
            emit('LOADER_CALLER_RETURN',entry=entry,proof=proof(reg('rip')),result=reg('rax'),rsp=reg('rsp'))
            self.enabled=False
            caller_count+=1
            if selected_header and caller_count==4:
                selected_armed=True;selected_thread=entry['thread']
                emit('LOADER_SELECTED_ARMED',thread=entry['thread'],caller_returns=caller_count,active=3,maximum=4)
            if entry.get('selected_header'):
                emit('LOADER_SELECTED_CALLER_RETURN',entry=entry,proof=proof(reg('rip')),result=reg('rax'),rsp=reg('rsp'))
            if post_read and caller_count==4:
                post_armed=True
                emit('LOADER_POST_ARMED',thread=entry['thread'],rsp=reg('rsp'),caller_returns=caller_count,limit=1)
            return False
    class Read(gdb.Breakpoint):
        def __init__(self,pc,phase):
            self.phase=phase
            super().__init__('*'+hex(pc),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True)
        def stop(self):
            nonlocal completed, other_count, post_pending, post_done, selected_done
            tid=gdb.selected_thread().ptid[1]
            if self.phase=='entry':
                if post_armed and not post_done:
                    if post_pending is not None:raise RuntimeError('overlapping post-read operation')
                    pc=struct.unpack('<Q',read(reg('rsp'),8))[0]
                    post_pending=dict(thread=list(gdb.selected_thread().ptid),rsp=reg('rsp'),syscall=reg('rax'),
                        instruction=proof(address),caller=proof(pc-5),return_proof=proof(pc),
                        registers={r:reg(r) for r in ('rdi','rsi','rdx','r10','r8','r9')})
                    if post_pending['syscall'] in (0,1,3,17,18):
                        fd=reg('rdi');path=Path(f'/proc/{pid}/fd/{fd}')
                        try:
                            st=path.stat()
                            post_pending['descriptor']=dict(path=os.readlink(path),inode=st.st_ino,device=st.st_dev,
                                fdinfo=Path(f'/proc/{pid}/fdinfo/{fd}').read_text())
                        except OSError as ex:post_pending['descriptor_error']=str(ex)
                    emit('LOADER_POST_ENTRY',**post_pending)
                    return False
                selected=selected_header and selected_armed and not selected_done and reg('rax')==17 and reg('r10')==656340 and reg('rdx')==64
                if selected_header and completed>=4 and not selected:return False
                if reg('rax')!=17:
                    if other_count<4:
                        row=dict(thread=list(gdb.selected_thread().ptid),rsp=reg('rsp'),syscall=reg('rax'),instruction=proof(address),registers={r:reg(r) for r in ('rdi','rsi','rdx','r10','r8','r9')})
                        other[tid]=row;other_count+=1;emit('LOADER_OTHER_ENTRY',**row)
                    return False
                if completed>=4 and not selected:return False
                fd=reg('rdi');offset=reg('r10');proc=Path(f'/proc/{pid}')
                if selected:
                    try:target_path=os.readlink(proc/'fd'/str(fd))
                    except OSError:return False
                    if not target_path.endswith(SELECTED_SUFFIX):return False
                path=proc/'fd'/str(fd);st=path.stat()
                with path.open('rb') as f:
                    digest=hashlib.file_digest(f,'sha256').hexdigest()
                    f.seek(offset);sample=f.read(min(reg('rdx'),256))
                    assert (os.fstat(f.fileno()).st_ino,os.fstat(f.fileno()).st_dev)==(st.st_ino,st.st_dev)
                assert (path.stat().st_ino,path.stat().st_dev)==(st.st_ino,st.st_dev)
                pc=struct.unpack('<Q',read(reg('rsp'),8))[0]
                call=read(pc-5,5)
                row=dict(thread=list(gdb.selected_thread().ptid),rsp=reg('rsp'),fd=fd,offset=offset,count=reg('rdx'),buffer=reg('rsi'),
                         descriptor=dict(path=os.readlink(path),inode=st.st_ino,device=st.st_dev,sha256=digest,fdinfo=(proc/'fdinfo'/str(fd)).read_text(),sample_hex=sample.hex()),
                         instruction=proof(address),caller=proof(pc-5),return_proof=proof(pc),call_hex=call.hex(),
                         direct_target=pc+struct.unpack('<i',call[1:])[0] if call[0]==0xe8 else None,
                         birth=(proc/'stat').read_text().rsplit(')',1)[1].split()[19],namespace=os.readlink(proc/'ns/pid'))
                if selected:
                    if row['thread']!=selected_thread:raise RuntimeError('selected entry thread mismatch')
                    if (row['birth'],row['namespace'])!=lifetime:raise RuntimeError('selected lifetime mismatch')
                    if digest!=SELECTED_SHA or sample.hex()!=SELECTED_SAMPLE:raise RuntimeError('selected original descriptor mismatch')
                    for site,expected in ((row['instruction'],SELECTED_SITES[0]),(row['caller'],SELECTED_SITES[1]),(row['return_proof'],SELECTED_SITES[2])):
                        if site['sha256']!=SELECTED_HOST_SHA or site['file_offset']!=expected:raise RuntimeError('selected mapped site mismatch')
                    if call[0]!=0xe8 or row['direct_target']!=address-len(SELECTED_STUB) or read(address-len(SELECTED_STUB),len(SELECTED_STUB))!=SELECTED_STUB:raise RuntimeError('selected wrapper mismatch')
                    row['wrapper']=proof(address-len(SELECTED_STUB));row['selected_header']=True
                if pending:raise RuntimeError('overlapping bounded loader reads')
                for old in hooks[2:]:old.delete()
                del hooks[2:]
                hooks.append(Return(pc,row));pending[tid]=row
                emit('LOADER_SELECTED_ENTRY' if selected else 'LOADER_READ_ENTRY',**row)
            elif post_pending is not None:
                if list(gdb.selected_thread().ptid)!=post_pending['thread'] or reg('rsp')!=post_pending['rsp']:
                    raise RuntimeError('post-read return identity mismatch')
                emit('LOADER_POST_RETURN',entry=post_pending,result=reg('rax'),instruction=proof(address+2))
                post_pending=None;post_done=True
                hooks[0].enabled=False;hooks[1].enabled=False
            elif tid in other:
                row=other.pop(tid)
                if reg('rsp')!=row['rsp']:raise RuntimeError('shared syscall return stack mismatch')
                emit('LOADER_OTHER_RETURN',entry=row,result=reg('rax'),instruction=proof(address+2))
            elif tid in pending:
                row=pending.pop(tid)
                if list(gdb.selected_thread().ptid)!=row['thread'] or reg('rsp')!=row['rsp']:raise RuntimeError('loader return thread/stack mismatch')
                if row.get('selected_header'):
                    if (Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19],os.readlink(f'/proc/{pid}/ns/pid'))!=lifetime:raise RuntimeError('selected return lifetime mismatch')
                    st=Path(f'/proc/{pid}/fd/{row["fd"]}').stat()
                    if (st.st_ino,st.st_dev)!=(row['descriptor']['inode'],row['descriptor']['device']):raise RuntimeError('selected stale descriptor')
                    if reg('rax')!=64 or read(row['buffer'],64).hex()!=SELECTED_SAMPLE:raise RuntimeError('selected output mismatch')
                    site=proof(address+2)
                    if site['sha256']!=SELECTED_HOST_SHA or site['file_offset']!=SELECTED_SITES[0]+2:raise RuntimeError('selected return mapping mismatch')
                    selected_done=True
                else:completed+=1
                emit('LOADER_SELECTED_RETURN' if row.get('selected_header') else 'LOADER_READ_RETURN',entry=row,result=reg('rax'),instruction=proof(address+2),buffer_hex=read(row['buffer'],min(max(reg('rax'),0),256)).hex())
                if selected_done or (completed>=4 and not post_read and not selected_header):
                    hooks[0].enabled=False;hooks[1].enabled=False
            return False
    hooks.extend([Read(address,'entry'),Read(address+2,'return')])
    emit('LOADER_ARMED',instruction=proof(address),limit=4,post_read=post_read)
    def finish():
        emit('LOADER_FINAL',reads=completed,caller_returns=caller_count,post_armed=post_armed,
             post_done=post_done,unmatched_post=post_pending,unmatched_reads=list(pending.values()),unmatched_other=list(other.values()))
    return finish


PARENT_DYLD_SHA='d4d4ccae837448409615f226290497e8d3ce98f3e64591df07fea67afe1e7f5f'
MEDIA_SUFFIX='/RuntimeRoot/System/Library/Frameworks/MediaToolbox.framework/MediaToolbox'

def parent_read_selected(syscall,path,offset,count):
    return syscall==17 and path.endswith(MEDIA_SUFFIX) and offset==7230720 and count==256

def arm_parent_read(address,proof,emit,read,reg):
    """One selected pair; two slots, with syscall-return reused for caller."""
    import gdb
    import struct
    pid=gdb.selected_inferior().pid
    pending=None;completed=False;caller_done=False;hooks=[]
    def descriptor(fd):
        path=Path(f'/proc/{pid}/fd/{fd}');st=path.stat()
        with path.open('rb') as f:
            digest=hashlib.file_digest(f,'sha256').hexdigest()
            f.seek(7230720);sample=f.read(256)
            assert (os.fstat(f.fileno()).st_ino,os.fstat(f.fileno()).st_dev)==(st.st_ino,st.st_dev)
        assert (path.stat().st_ino,path.stat().st_dev)==(st.st_ino,st.st_dev)
        return dict(path=os.readlink(path),inode=st.st_ino,device=st.st_dev,sha256=digest,sample_hex=sample.hex())
    class Hook(gdb.Breakpoint):
        def __init__(self,pc,phase):
            self.phase=phase
            super().__init__('*'+hex(pc),type=gdb.BP_HARDWARE_BREAKPOINT,internal=True)
        def stop(self):
            nonlocal pending,completed,caller_done
            tid=list(gdb.selected_thread().ptid)
            if self.phase=='entry':
                if pending or completed:return False
                try:path=os.readlink(f'/proc/{pid}/fd/{reg("rdi")}')
                except OSError:return False
                if not parent_read_selected(reg('rax'),path,reg('r10'),reg('rdx')):return False
                rsp=reg('rsp');pc=struct.unpack('<Q',read(rsp,8))[0];call=read(pc-5,5)
                if call[0]!=0xe8:raise RuntimeError('selected caller is not direct E8')
                target=pc+struct.unpack('<i',call[1:])[0]
                if target not in (address-7,address-10):raise RuntimeError('selected direct target mismatch')
                stub=read(target,address-target)
                if stub not in (bytes.fromhex('8b4424084989ca'),bytes.fromhex('4989ca48c7c011000000')):raise RuntimeError('selected syscall wrapper mismatch')
                pending=dict(thread=tid,rsp=rsp,fd=reg('rdi'),buffer=reg('rsi'),saved_return=pc,
                    registers={r:reg(r) for r in ('rax','rdi','rsi','rdx','r10','r8','r9')},
                    descriptor=descriptor(reg('rdi')),instruction=proof(address),caller=proof(pc-5),
                    return_proof=proof(pc),call_hex=call.hex(),direct_target=target,target_proof=proof(target),stub_hex=stub.hex(),
                    birth=Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19],namespace=os.readlink(f'/proc/{pid}/ns/pid'))
                emit('PARENT_READ_ENTRY',**pending)
            elif pending and tid==pending['thread']:
                expected=pending['rsp']+(8 if self.phase=='caller' else 0)
                if reg('rsp')!=expected:raise RuntimeError('selected return stack mismatch')
                if self.phase=='return':
                    fresh=descriptor(pending['fd'])
                    if fresh!=pending['descriptor']:raise RuntimeError('selected descriptor changed')
                    result=reg('rax');result=result-(1<<64) if result>=1<<63 else result
                    emit('PARENT_READ_RETURN',entry=pending,result=result,descriptor=fresh,
                        buffer_hex=read(pending['buffer'],min(max(result,0),256)).hex(),instruction=proof(address+2))
                    completed=True
                    hooks[0].enabled=False;self.enabled=False
                    hooks.append(Hook(pending['saved_return'],'caller'))
                    emit('PARENT_SLOT_REUSE',active=3,maximum=4)
                else:
                    emit('PARENT_CALLER_RETURN',entry=pending,result=reg('rax'),rsp=reg('rsp'),proof=proof(reg('rip')))
                    caller_done=True;pending=None;self.enabled=False
                    emit('PARENT_READ_REMOVED',active=2,maximum=4)
            return False
    hooks.extend([Hook(address,'entry'),Hook(address+2,'return')])
    emit('PARENT_READ_ARMED',instruction=proof(address),active=4,maximum=4)
    def finish():
        emit('PARENT_READ_FINAL',completed=completed,caller_done=caller_done,pending=pending)
        for hook in hooks:
            if hook.is_valid():hook.delete()
    return finish


def watch_initialization(ready,selected_header=False):
    """Arm before parent launch; mapping polling cannot exclude an earlier main."""
    Path(ready).write_text('watching\n')
    end=time.monotonic()+410
    while time.monotonic()<end:
        for row in census():
            if row['argv'].strip().endswith('/usr/libexec/backboardd'):
                print('EARLY_DISCOVERY '+json.dumps(row),flush=True)
                return initialize(row['pid'],row['birth'],selected_header)
        time.sleep(.01)
    raise TimeoutError('early backboardd mapping watch expired')


def proxy_join(rows):
    """Only a backboardd-labelled proxy with an original mapped parent qualifies."""
    from observe_display_hid_parent import parent_mapping
    for row in rows:
        if row['argv'].split()!=['xpcproxy_sim','com.apple.backboardd']:continue
        if not any(l.endswith('/RuntimeRoot/usr/libexec/xpcproxy_sim') and 'x' in l.split()[1] for l in row['maps'].splitlines()):continue
        status=dict(l.split(':',1) for l in row['status'].splitlines() if ':' in l)
        parent=next((p for p in rows if p['pid']==int(status['PPid']) and p['namespace']==row['namespace'] and parent_mapping(p['maps'])),None)
        if parent is not None:return dict(proxy=row,parent=parent,nspid=status['NSpid'].split())
    return None


def watch_proxy(ready, post_read=False, parent_operation=False):
    import signal
    from observe_display_hid_parent import proxy_command
    Path(ready).write_text('watching\n');end=time.monotonic()+410
    while time.monotonic()<end:
        joined=proxy_join(census())
        if joined:
            if parent_operation:
                print('PROXY_FIRST_OBSERVED '+json.dumps(dict(joined,monotonic=time.monotonic())),flush=True)
                return 0
            row=joined['proxy'];pid=row['pid'];token=os.pidfd_open(pid)
            try:
                assert Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[19]==row['birth']
                signal.pidfd_send_signal(token,signal.SIGSTOP)
                deadline=time.monotonic()+3
                while Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[0] not in ('T','t'):
                    if time.monotonic()>deadline:raise TimeoutError('proxy stop')
                    time.sleep(.001)
                current=proxy_join(census())
                assert current and current['proxy']['pid']==pid and current['proxy']['birth']==row['birth']
                assert current['parent']['birth']==joined['parent']['birth']
                maps=current['proxy']['maps']
                line=next(l.split(maxsplit=5) for l in maps.splitlines() if l.endswith('/usr/lib/dyld') and 'x' in l.split()[1])
                image=Path(f'/proc/{pid}/root')/line[5].lstrip('/')
                assert hashlib.sha256(image.read_bytes()).hexdigest()=='d4d4ccae837448409615f226290497e8d3ce98f3e64591df07fea67afe1e7f5f'
                loader=int(line[0].split('-')[0],16)+960329-int(line[2],16)
                print('PROXY_JOIN '+json.dumps(dict(current,monotonic=time.monotonic(),pidfd=token,before_stop=joined)),flush=True)
                return subprocess.call(proxy_command(pid,loader,post_read))
            finally:
                try:signal.pidfd_send_signal(token,signal.SIGCONT)
                except ProcessLookupError:pass
                os.close(token)
        time.sleep(.01)
    raise TimeoutError('joined backboardd proxy not observed')


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--post-marker-request',type=Path);a.add_argument('--selected-header',action='store_true');a.add_argument('--parent-operation',action='store_true');a.add_argument('--post-read',action='store_true');a.add_argument('--proxy-watch',type=Path);a.add_argument('--initialization-watch',type=Path);a.add_argument('--parent-watch',action='store_true');a.add_argument('--initialization',action='store_true');a.add_argument('--passive',action='store_true');a.add_argument('--pid',type=int);a.add_argument('--birth');args=a.parse_args()
    if args.post_marker_request:
        request=json.loads(args.post_marker_request.read_text())
        cursor=MarkerCursor(request['log'],request['attempt'])
        cursor.offset=request['offset'];cursor.prefix=bytes.fromhex(request['prefix_hex'])
        if (cursor.stat.st_dev,cursor.stat.st_ino)!=(request['device'],request['inode']):raise RuntimeError('marker log replaced before authentication')
        try:print(json.dumps(post_marker_snapshot(cursor,request['attempt'],request['lifetime'],'/RuntimeRoot/usr/libexec/backboardd',BACKBOARDD_SHA,request['timeout'])))
        finally:cursor.close()
        raise SystemExit(0)
    if args.proxy_watch:raise SystemExit(watch_proxy(args.proxy_watch,args.post_read,args.parent_operation))
    if args.initialization_watch:raise SystemExit(watch_initialization(args.initialization_watch,args.selected_header))
    if args.initialization:raise SystemExit(initialize(args.pid,args.birth))
    if args.parent_watch:
        end=time.monotonic()+90
        while time.monotonic()<end:
            for row in census():
                if row['argv'].strip().split()[0].endswith('/sbin/launchd_sim') and '/RuntimeRoot/sbin/launchd_sim' in row['maps']:
                    from observer_mapped_image import checked_image_site
                    p=Path('/proc')/str(row['pid']);line=next(x for x in row['maps'].splitlines() if x.endswith('/RuntimeRoot/sbin/launchd_sim') and 'r-x' in x);address=int(line.split('-')[0],16);canonical=Path(line.split(maxsplit=5)[5]);digest=hashlib.sha256(canonical.read_bytes()).hexdigest()
                    with (p/'mem').open('rb',buffering=0) as mem:
                        def read(address,count):mem.seek(address);return mem.read(count)
                        row['original_launchd_proof']=checked_image_site(row['pid'],row['maps'],'/RuntimeRoot/sbin/launchd_sim',address,digest,read)
                    print(json.dumps(row),flush=True)
                    raise SystemExit(subprocess.call(gdb_command(row['pid'],{})))
            time.sleep(.02)
        raise SystemExit('original launchd_sim not observed')
    if args.pid and args.passive:
        print(json.dumps(passive_identity(dict(pid=args.pid,birth=args.birth))));raise SystemExit(0)
    if args.pid:raise SystemExit(attach(args.pid,args.birth))
    print(json.dumps(census()))
