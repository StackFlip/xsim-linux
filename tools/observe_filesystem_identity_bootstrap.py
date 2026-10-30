"""Bounded authenticated transport and original XPC callback observer."""
import hashlib
import json
import os
from pathlib import Path
import struct
import sys
import subprocess
import time


def submission_abi(registers, owner, target, expected):
    if registers['rdi'] != owner['object'] or registers['rbx'] != owner['object']:
        raise ValueError('selected submission object mismatch')
    if registers['rsi'] & 0xffffffff != 5 or registers['rdx'] != 0:
        raise ValueError('selected submission event/value mismatch')
    if target != expected:
        raise ValueError('selected submission target mismatch')


def configure(pid, directory, helper=None, host=False):
    from xsim.macho import MachO
    maps=Path('/proc',str(pid),'maps').read_text()
    sites=[];images={}
    selected=[('/usr/lib/system/libsystem_kernel.dylib',['_dserver_rpc_mach_msg_overwrite'])]
    if helper is None and not host:selected.append(('/RuntimeRoot/usr/lib/system/libxpc.dylib',[]))
    for suffix,symbols in selected:
        row=next(l.split(maxsplit=5) for l in maps.splitlines() if l.endswith(suffix) and 'x' in l.split()[1])
        path=Path('/proc',str(pid),'root')/row[5].lstrip('/')
        if not path.exists() and suffix.endswith('libsystem_kernel.dylib'):
            path=Path('/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib')
        raw=path.read_bytes();m=MachO(raw);pin=hashlib.sha256(raw).hexdigest()
        images[row[5]]=dict(sha256=pin,aliases=[str(path)])
        offsets=([('transport',m.symbols[symbols[0]])]+([(name,m.symbols[sym]) for name,sym in [('event32','_kevent'),('event64','_kevent64'),('event72','_kevent_qos'),('event72','_kevent_id'),('attrs','_mach_port_get_attributes'),('spawn','_posix_spawn'),('child_exit','__exit'),('exec','_execve'),('account_open','_open'),('account_read','_read'),('account_geteuid','_geteuid')]] if host else [])) if symbols else [('block_call',0xe875),('function_call',0xe890),('reply_call',0x1b41b)]
        for name,vm in offsets:
            off=raw.find(m.data[:32])+m.file_offset(vm)
            address=int(row[0].split('-')[0],16)+off-int(row[2],16)
            sites.append(dict(name=name,address=address,path=row[5],sha256=pin,aliases=[str(path)]))
    if helper is None and not host:
        row=next(l.split(maxsplit=5) for l in maps.splitlines() if l.endswith('/usr/lib/system/libsystem_kernel.dylib') and 'x' in l.split()[1])
        path=Path('/proc',str(pid),'root')/row[5].lstrip('/')
        raw=path.read_bytes(); kernel=MachO(raw)
        for sym in ['_semaphore_wait','_semaphore_timedwait','_wait4','_waitid','_kevent64','_kevent_qos','_kevent_id']:
            off=raw.find(kernel.data[:32])+kernel.file_offset(kernel.symbols[sym])
            sites.append(dict(name='operation'+sym,address=int(row[0].split('-')[0],16)+off-int(row[2],16)))
    if helper is None and not host:
        row=next(l.split(maxsplit=5) for l in maps.splitlines() if l.endswith('/RuntimeRoot/usr/lib/system/libdispatch.dylib') and 'x' in l.split()[1])
        path=Path('/proc',str(pid),'root')/row[5].lstrip('/')
        raw=path.read_bytes(); dispatch=MachO(raw)
        for name,sym in [('dispatch_call','__dispatch_client_callout'),('dispatch_call2','__dispatch_client_callout2'),('dispatch_call3','__dispatch_client_callout3'),('dispatch_call4','__dispatch_client_callout4')]:
            off=raw.find(dispatch.data[:32])+dispatch.file_offset(dispatch.symbols[sym])
            sites.append(dict(name=name,address=int(row[0].split('-')[0],16)+off-int(row[2],16)))
    suffix='/sbin/launchd' if host else ('/bootstrap-runtime-launch' if helper else '/RuntimeRoot/sbin/launchd_sim')
    parent=next(l.split(maxsplit=5)[5] for l in maps.splitlines() if l.endswith(suffix) and 'x' in l.split()[1])
    image=Path(helper) if helper else Path('/proc',str(pid),'root')/parent.lstrip('/')
    images[parent]=dict(sha256=hashlib.sha256(image.read_bytes()).hexdigest(),aliases=[str(image)])
    if host:
        raw=image.read_bytes();m=MachO(raw);row=next(l.split(maxsplit=5) for l in maps.splitlines() if l.endswith('/sbin/launchd') and 'x' in l.split()[1])
        vm=m.symbols['_mportset_callback'];off=raw.find(m.data[:32])+m.file_offset(vm)
        sites.append(dict(name='handler',address=int(row[0].split('-')[0],16)+off-int(row[2],16),path=parent,sha256=images[parent]['sha256'],aliases=[str(image)]))
    if host:
        for name,sym in [('job_start','_job_start'),('job_child','_job_start_child'),('runtime_fork','_runtime_fork')]:
            vm=m.symbols[sym];off=raw.find(m.data[:32])+m.file_offset(vm)
            sites.append(dict(name=name,address=int(row[0].split('-')[0],16)+off-int(row[2],16),path=parent,sha256=images[parent]['sha256'],aliases=[str(image)]))
    if host:
        suffix='/usr/lib/system/libsystem_info.dylib'
        row=next(l.split(maxsplit=5) for l in maps.splitlines() if l.endswith(suffix) and 'x' in l.split()[1])
        path=Path('/proc',str(pid),'root')/row[5].lstrip('/')
        raw=path.read_bytes(); info=MachO(raw)
        for sym in ['_getpwuid','_si_search','_si_user_byuid','_search_user_byuid','_search_item_bynumber','_search_get_module','_cache_user_byuid','_file_user_byuid','_ds_user_byuid','__fsi_get_user','__fsi_get_line','__fsi_parse_user','__ds_running','__od_running','__ds_item']:
            off=raw.find(info.data[:32])+info.file_offset(info.symbols[sym])
            sites.append(dict(name='account'+sym,address=int(row[0].split('-')[0],16)+off-int(row[2],16)))
        # Pin the actual imported file operation, including its returned FILE*.
        # The pinned libinfo import stub is observed at its actual call boundary.
        if hashlib.sha256(raw).hexdigest() == 'd81e0be993215907cf8e23c0b44d1178d4d6ea70bc4ace4139d8fe1d0ac72af3':
            sites.append(dict(name='account_fopen',address=int(row[0].split('-')[0],16)+raw.find(info.data[:32])+info.file_offset(0x487e2)-int(row[2],16)))
    if helper is None and not host:
        raw=image.read_bytes()
        if images[parent]['sha256']!='8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3':
            raise ValueError('spawn producer image pin')
        m=MachO(raw);row=next(l.split(maxsplit=5) for l in maps.splitlines() if l.endswith(suffix) and 'x' in l.split()[1])
        # Pinned original MIG704 handler, policy call, creation/start results and OR branch.
        sites=[]
        for name,vm in [('producer_reply',0x10003f7aa),('producer704',0x10003dfb5),('completion705',0x10003e088),('completion_operation',0x10002737e),('completion_context_call',0x100027394),('completion_lookup_call',0x10002739e),('completion_lock_call',0x1000273e8),('completion_result_call',0x1000273f6),('completion805',0x10003f821),('completion_retain',0x100027416),('completion_readback',0x10002741d),('completion_submit_call',0x100018891),('completion_submit_entry',0x10001654e),('completion_submit_nonnull',0x100016572),('completion_submit_empty',0x1000165da),('completion_wake_call',0x100016648),('completion_wake_entry',0x100022c38),('completion_consume',0x100022e14),('completion_cleared',0x100022e25),('completion_status_call',0x100022e3d)]:
            off=raw.find(m.data[:32])+m.file_offset(vm)
            sites.append(dict(name=name,address=int(row[0].split('-')[0],16)+off-int(row[2],16)))
    if helper:
        raw=image.read_bytes()
        if images[parent]['sha256']!='1a17815650e3025675c7fe83dd96a8856bb4bbca9a8c6fbde6b529585f1a0159':
            raise ValueError('spawn helper call pin')
        m=MachO(raw);row=next(l.split(maxsplit=5) for l in maps.splitlines() if l.endswith(suffix) and 'x' in l.split()[1])
        off=raw.find(m.data[:32])+m.file_offset(0x100000cc6)
        sites.append(dict(name='producer_api_call',address=int(row[0].split('-')[0],16)+off-int(row[2],16)))
        off=raw.find(m.data[:32])+m.file_offset(0x100000d3a)
        sites.append(dict(name='completion_wait_call',address=int(row[0].split('-')[0],16)+off-int(row[2],16)))
    for line in maps.splitlines():
        row=line.split(maxsplit=5)
        if len(row)!=6 or 'x' not in row[1] or not row[5].startswith('/'):continue
        backing=Path('/proc',str(pid),'root')/row[5].lstrip('/')
        images[row[5]]=dict(sha256=hashlib.sha256(backing.read_bytes()).hexdigest(),aliases=[str(backing)])
    raw=Path('/proc',str(pid),'stat').read_text()
    return dict(pid=pid,starttime=raw[raw.rindex(')')+2:].split()[19],sites=sites,images=images,directory=str(directory),seconds=145,returned_child=helper is None and not host)


def wire_message(memory, address, extent=None, original=None):
    """Linux x86_64 msghdr; bounded raw bytes, never infer received capacity."""
    raw=memory(address,56)
    name,nlen,iov,count,control,clen,flags=struct.unpack('<QI4xQQQQI4x',raw)
    result=dict(address=address,hex=raw.hex(),name=name,namelen=nlen,iov=iov,
                iovlen=count,control=control,controllen=clen,flags=flags,iovecs=[])
    if count>16 or nlen>4096 or clen>4096:raise ValueError('wire metadata bound exceeded')
    if original:
        if (iov,count,name,control)!=(original['iov'],original['iovlen'],original['name'],original['control']):
            raise ValueError('wire output pointers changed')
        nlen=min(nlen,original['namelen']);clen=min(clen,original['controllen'])
    result['peer_hex']=memory(name,nlen).hex() if name and nlen else ''
    result['control_hex']=memory(control,clen).hex() if control and clen else ''
    remaining=max(0,extent) if extent is not None else 65536
    budget=65536
    for i in range(count):
        iraw=memory(iov+16*i,16);base,length=struct.unpack('<QQ',iraw)
        if original and (base,length)!=(original['iovecs'][i]['base'],original['iovecs'][i]['length']):
            raise ValueError('wire output iovec changed')
        n=min(length,remaining,budget)
        data=memory(base,n) if n else b''
        result['iovecs'].append(dict(base=base,length=length,hex=data.hex(),descriptor_hex=iraw.hex()))
        remaining-=n;budget-=n
    result['sample_truncated']=extent is not None and remaining>0
    return result


def selected_backend_boundary(directory, client_pid, guest, send):
    """Flush a boundary while the selected client's qualified send site is stopped.

    Prepared backend hooks already cover this interval. This does not allocate
    another clock or assert ingress/queue ownership.
    """
    from tools.observe_filesystem_identity_receiver import backend_identity, publish_json_once, read_published_json
    out=Path(directory);ready,raw=read_published_json(out/'backend-ready.json')
    if not ready.get('ready'):raise ValueError('selected backend not ready')
    server=backend_identity(ready['server']['pid'])
    if server!=ready['server']:raise ValueError('selected backend server identity changed')
    client=backend_identity(client_pid)
    if (out/'pre-send.json').exists():raise ValueError('selected backend boundary already used')
    record=dict(server=server,client=client,guest=guest,send=send,unix=time.time(),
                backend_ready_sha256=hashlib.sha256(raw).hexdigest(),
                endpoints=Path('/proc/net/unix').read_text(),transaction_join=False)
    try:publish_json_once(out/'pre-send.json',record)
    except FileExistsError:raise ValueError('selected backend boundary already used') from None
    return record


def bootstrap_command(config_path, pid):
    path=Path(config_path)
    return ['env','XSIM_BOOTSTRAP_CONFIG_FILE='+str(path),
            'XSIM_BOOTSTRAP_CONFIG_SHA256='+hashlib.sha256(path.read_bytes()).hexdigest(),
            'gdb','-q','-nx','-batch','-p',str(pid),'-x',str(Path(__file__).resolve())]


def bootstrap_config():
    path=os.environ.get('XSIM_BOOTSTRAP_CONFIG_FILE')
    if path:
        raw=Path(path).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=os.environ.get('XSIM_BOOTSTRAP_CONFIG_SHA256'):
            raise ValueError('bootstrap configuration file hash mismatch')
        return json.loads(raw)
    return json.loads(os.environ['XSIM_BOOTSTRAP_CONFIG'])


def run():
    import gdb
    sys.path.insert(0,'/workspace')
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from tools.observer_mapped_image import checked_image_site
    c=bootstrap_config();out=Path(c['directory'])
    inf=gdb.selected_inferior();events=out/'events.jsonl'
    sources={str(Path(__file__).resolve()):hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    for name in ['observe_filesystem_identity_demand.py','observer_mapped_image.py']:
        path=Path(__file__).with_name(name).resolve();sources[str(path)]=hashlib.sha256(path.read_bytes()).hexdigest()
    (out/'active-sources.json').write_text(json.dumps(dict(gdb_pid=os.getpid(),gdb_version=gdb.VERSION,sources=sources),indent=2)+'\n')
    def birth(path):
        try:
            raw=Path(path,'stat').read_text();return raw[raw.rindex(')')+2:].split()[19]
        except FileNotFoundError:return None
    assert birth('/proc/%d'%inf.pid)==c['starttime']
    def emit(kind,**fields):
        t=gdb.selected_thread();key=list(t.ptid) if t else []
        pid=gdb.selected_inferior().pid
        row=dict(kind=kind,unix=time.time(),thread=key,process_birth=birth('/proc/%d'%pid) if pid else None,thread_birth=birth('/proc/%d/task/%d'%(pid,key[1])) if key and pid else None,**fields)
        with events.open('a') as f:f.write(json.dumps(row)+'\n');f.flush()
    def reg(n):return int(gdb.parse_and_eval('$'+n))
    def memory(a,n):return bytes(gdb.selected_inferior().read_memory(a,n))
    def word(a):return struct.unpack('<Q',memory(a,8))[0]
    def cstring(address):
        data=bytearray()
        for i in range(4096):
            b=memory(address+i,1)[0]
            if not b:break
            data.append(b)
        return bytes(data)
    validated={}
    def auth(a):
        pid=gdb.selected_inferior().pid;cache_key=(pid,a)
        if cache_key in validated:return validated[cache_key]
        maps=Path('/proc',str(pid),'maps').read_text()
        row=next(l.split(maxsplit=5) for l in maps.splitlines() if len(l.split(maxsplit=5))==6 and int(l.split()[0].split('-')[0],16)<=a<int(l.split()[0].split('-')[1],16))
        pin=c['images'].get(row[5])
        if pin is None:raise ValueError('unconfigured caller image '+row[5])
        result=checked_image_site(pid,maps,row[5],a,pin['sha256'],memory,pin['aliases'])
        validated[cache_key]=result;emit('site',site=result);return result
    def packet(a,n):
        if n<24 or not a:return None
        raw=memory(a,min(n,65536));bits,size,remote,local,voucher,mid=struct.unpack_from('<IIIIIi',raw)
        ool=[]
        if bits&0x80000000 and len(raw)>=28:
            count=struct.unpack_from('<I',raw,24)[0];offset=28
            for _ in range(min(count,16)):
                if offset+12>len(raw):break
                typ=raw[offset+11]
                if typ==0:offset+=12;continue
                if typ!=1 or offset+16>len(raw):break
                ptr=word(a+offset);length=struct.unpack_from('<I',raw,offset+12)[0]
                if 0<length<=65536:ool.append(dict(address=ptr,size=length,hex=memory(ptr,length).hex()))
                offset+=16
        return dict(address=a,capacity=n,bits=bits,size=size,remote=remote,local=local,id=mid,hex=raw.hex(),ool=ool)
    def caller_chain():
        frames=[];fp=reg('rbp')
        for _ in range(48):
            try:
                nxt,pc=struct.unpack('<QQ',memory(fp,16))
                try:proof=auth(pc)
                except Exception as error:proof=dict(error=str(error))
                frames.append(dict(fp=fp,return_pc=pc,authentication=proof))
                if not fp<nxt<fp+1048576:break
                fp=nxt
            except (gdb.error,OverflowError):break
        return frames
    def snapshot():
        rows=[]
        for thread in inf.threads():
            thread.switch();regs={n:reg(n) for n in ['rip','rsp','rbp','rdi','rsi','rdx','rcx','r8','r9','rax']}
            frames=[];fp=regs['rbp']
            for _ in range(48):
                try:
                    nxt,pc=struct.unpack('<QQ',memory(fp,16))
                    try:proof=auth(pc)
                    except Exception as error:proof=dict(error=str(error))
                    frames.append(dict(fp=fp,return_pc=pc,authentication=proof))
                    if not fp<nxt<fp+1048576:break
                    fp=nxt
                except (gdb.error,OverflowError):break
            rows.append(dict(thread=list(thread.ptid),birth=birth('/proc/%d/task/%d'%(inf.pid,thread.ptid[1])),registers=regs,frames=frames,stack=memory(regs['rsp'],256).hex()))
        emit('snapshot',tasks=rows,maps=Path('/proc',str(inf.pid),'maps').read_text())
    wire_context={};wire_pending={};wire_serial=[]
    pending={};callbacks={};breaks=[];failure=[];accounts={};account_pids=set();selected_threads=set();producers={};producer_requests={};completion_threads={};completion_replies={};completion_serial=[];retained={};wake_pairs={};submission_pairs={};submission_active={};mach_serial=[]
    def wire_lifetime(context, key):
        if (context['process_birth']!=birth('/proc/%d'%inf.pid)
                or context['thread_birth']!=birth('/proc/%d/task/%d'%(inf.pid,key[1]))
                or context['namespace']!=os.readlink('/proc/%d/ns/pid'%inf.pid)):
            raise ValueError('wire lifetime changed')
        selection=context.get('selection')
        if selection and hashlib.sha256(Path(selection['selection']).read_bytes()).hexdigest()!=selection['sha256']:
            raise ValueError('wire selection receipt changed')
        for entry in context['saved_returns']:
            if word(entry['rsp'])!=entry['caller']:
                raise ValueError('wire saved caller stack changed')
            validated.pop((inf.pid,entry['caller']),None)
            if auth(entry['caller'])!=entry['caller_auth']:
                raise ValueError('wire saved caller authentication changed')
    def switch_wire(key, continuation=False):
        context=wire_context[key]
        wire_lifetime(context,key)
        for old in breaks:
            if old.is_valid():old.enabled=False
        if continuation:
            sites=[v for v in c['wire_sites'] if v['name']=='wire_receive_entry']
            for entry in context['saved_returns']:
                BP(entry['caller'],entry['api']+'_return',(key,entry['rsp']+8))
        else:sites=c['wire_sites']
        for site in sites:BP(site['address'],site['name'])
        active=sum(bool(bp.is_valid() and bp.enabled) for bp in breaks)
        if active>4:raise ValueError('wire hardware site ceiling')
        emit('wire_continuation_stage' if continuation else 'wire_stage',
             context=context,sites=sites,active_sites=active)
    class BP(gdb.Breakpoint):
        def __init__(self,a,kind,expected=None):
            auth(a);super().__init__('*%d'%a,internal=True,**({'type':gdb.BP_HARDWARE_BREAKPOINT} if c.get('selected_wire') else {}));self.inferior=gdb.selected_inferior().num;self.kind=kind;self.expected=expected;breaks.append(self)
        def stop(self):
            try:
                key=tuple(gdb.selected_thread().ptid);rsp=reg('rsp')
                if self.expected and (key,rsp)!=self.expected:return False
                kind=self.kind
                if kind.startswith('wire_'):
                    context=wire_context.get(key)
                    if not context:return False
                    wire_lifetime(context,key)
                    if rsp>context['rsp']:
                        wire_context.pop(key)
                        raise ValueError('wire transport unwound')
                    if word(context['rsp'])!=context['caller']:raise ValueError('wire transport stack changed')
                    fp=reg('rbp');inside=False
                    for _ in range(48):
                        if fp+8==context['rsp']:inside=True;break
                        nxt=word(fp)
                        if not fp<nxt<fp+1048576:break
                        fp=nxt
                    if not inside:return False
                    direction='send' if 'send' in kind else 'receive'
                    slot=(key,direction,rsp)
                    if kind.endswith('_entry'):
                        if len(wire_serial)>=min(c.get('wire_event_limit',2000),2000):raise ValueError('wire event ceiling')
                        if slot in wire_pending:raise ValueError('wire pending collision')
                        call=memory(reg('rip'),5)
                        if call[0]!=0xe8:raise ValueError('wire primitive is not a direct call')
                        target=reg('rip')+5+struct.unpack('<i',call[1:])[0]
                        primitive=auth(target)
                        if memory(target,10)!=bytes.fromhex('8b4424084989ca0f05c3'):
                            raise ValueError('wire primitive bytes mismatch')
                        number=word(rsp)&0xffffffff
                        if number!={'send':46,'receive':47}[direction]:raise ValueError('wire syscall number mismatch')
                        if direction=='receive':switch_wire(key)
                        frame=wire_message(memory,reg('rsi'),None if direction=='send' else 0)
                        item=dict(occurrence=len(wire_serial)+1,transport_occurrence=context['occurrence'],
                                  api_occurrence=next(v['occurrence'] for v in context['saved_returns'] if v['api']=='mach_api'),direction=direction,rsp=rsp,
                                  fd=reg('rdi'),syscall=number,flags=reg('rdx'),message=frame,
                                  site=auth(reg('rip')),frames=caller_chain(),mach_point=memory(context['packet']['address'],24).hex())
                        try:item['fd_target']=os.readlink('/proc/%d/fd/%d'%(inf.pid,item['fd']))
                        except OSError as error:item['fd_error']=str(error)
                        wire_serial.append(item['occurrence']);wire_pending[slot]=item
                        if direction=='send' and c.get('selected_backend'):
                            boundary=selected_backend_boundary(c['selected_backend'],inf.pid,c['selected_join']['guest'],item)
                            emit('backend_pre_send',boundary=boundary)
                            c.pop('selected_backend')
                        emit('wire_entry',entry=item)
                    else:
                        item=wire_pending.pop(slot,None)
                        if item is None:raise ValueError('wire return without entry')
                        raw=reg('rax')&((1<<64)-1);result=raw-(1<<64) if raw>>63 else raw
                        frame=wire_message(memory,item['message']['address'],max(result,0) if direction=='receive' else 0,item['message'])
                        if direction=='receive' and result<=0:
                            frame['control_hex']='';frame['peer_hex']=''
                        payload=b''.join(bytes.fromhex(v['hex']) for v in frame['iovecs'])
                        emit('wire_return',entry=item,result=result,raw_rax=raw,message=frame,
                             s2c_magic=direction=='receive' and result>=4 and payload[:4]==bytes.fromhex('11ca2c05'))
                        # A raw datagram never establishes RPC success. Arm the
                        # actual saved returns after receive results, including errors
                        # and S2C; the next receive entry restores the wire sites.
                        context['last_wire_result']=dict(occurrence=item['occurrence'],result=result,
                            direction=direction,flags=frame['flags'],sample_truncated=frame['sample_truncated'])
                        if direction=='receive' or result<0:switch_wire(key,continuation=True)
                elif kind.startswith('completion'):
                    regs={n:reg(n) for n in ['rip','rsp','rbp','rax','rbx','r12','r13','r14','r15','rdi','rsi','rdx','rcx','r8','r9']}
                    if kind in ('completion_submit_call','completion_submit_entry','completion_submit_nonnull','completion_submit_empty'):
                        if kind in ('completion_submit_nonnull','completion_submit_empty'):
                            entry=submission_active.get(key)
                            if entry is None or reg('rbx')!=entry['owner']['object']:return False
                            emit(kind,entry=entry,registers=regs,site=auth(reg('rip')))
                            return False
                        obj=reg('rdi');owner=retained.get(obj)
                        if owner is None:return False
                        entry=dict(owner=owner,registers=regs,site=auth(reg('rip')),frames=caller_chain())
                        if kind=='completion_submit_call':
                            target=reg('rip')+5+struct.unpack('<i',memory(reg('rip')+1,4))[0]
                            expected=next(s['address'] for s in c['sites'] if s['name']=='completion_submit_entry')
                            submission_abi(regs,owner,target,expected)
                            entry.update(target=target,target_auth=auth(target))
                            submission_pairs[(key,rsp-8)]=entry
                            length=5
                        else:
                            caller=submission_pairs.pop((key,rsp),None)
                            if caller is None:raise ValueError('selected submission entry missing caller')
                            if word(rsp)!=caller['registers']['rip']+5:raise ValueError('selected submission return mismatch')
                            if regs['rsi']&0xffffffff!=5 or regs['rdx']!=0:raise ValueError('selected dispatcher ABI mismatch')
                            entry.update(caller=caller,return_address=word(rsp),return_auth=auth(word(rsp)))
                            submission_active[key]=entry
                            length=None
                        pending[(key,kind,rsp if length else rsp+8)]=entry
                        BP(reg('rip')+length if length else word(rsp),kind+'_return',(key,rsp if length else rsp+8))
                        emit(kind,entry=entry)
                        return False
                    if kind in ('completion_wake_call','completion_wake_entry'):
                        obj=reg('rdi');owner=retained.get(obj)
                        if owner is None:return False
                        entry=dict(owner=owner,registers=regs,field_hex=memory(obj+0x13c,4).hex(),frames=caller_chain(),site=auth(reg('rip')))
                        if kind=='completion_wake_call':
                            target=word(reg('rbx')+0x1f0)
                            expected=next(s['address'] for s in c['sites'] if s['name']=='completion_wake_entry')
                            if reg('rbx')!=obj or target!=expected:raise ValueError('selected wake callback target mismatch')
                            entry.update(target=target,target_auth=auth(target))
                            wake_pairs[(key,rsp-8)]=entry
                            length=6
                        else:
                            caller=wake_pairs.pop((key,rsp),None)
                            if caller is None:raise ValueError('selected wake entry missing immediate caller')
                            entry['caller']=caller
                            if word(rsp)!=caller['registers']['rip']+6:raise ValueError('selected wake return address mismatch')
                            length=None
                        pending[(key,kind,rsp if length else rsp+8)]=entry
                        BP(reg('rip')+length if length else word(rsp),kind+'_return',(key,rsp if length else rsp+8))
                        emit(kind,entry=entry,namespace=os.readlink('/proc/%d/ns/pid'%inf.pid))
                        return False
                    if kind in ('completion_retain','completion_readback','completion_consume','completion_cleared','completion_status_call'):
                        obj=reg('rbx');field=obj+0x13c
                        if kind=='completion_retain':
                            request=completion_threads.get(key)
                            if request is None or reg('r14')&0xffffffff!=request['request']['remote']:return False
                            if not retained:
                                for site in c['sites']:
                                    if site['name'] in ('completion_submit_call','completion_submit_entry','completion_submit_nonnull','completion_submit_empty','completion_wake_call','completion_wake_entry','completion_consume','completion_cleared','completion_status_call'):BP(site['address'],site['name'])
                            retained[obj]=dict(request=request,object=obj,field=field,reply_name=reg('r14')&0xffffffff)
                        owner=retained.get(obj)
                        if owner is None:return False
                        entry=dict(owner=owner,registers=regs,field_hex=memory(field,4).hex(),frames=caller_chain(),site=auth(reg('rip')))
                        if kind in ('completion_readback','completion_consume') and c.get('retained_schema'):
                            from tools.observe_filesystem_identity_receiver import sample_retained_right
                            schema=json.loads(Path(c['retained_schema']).read_text())
                            # Join the selected request's full bytes, not its reply name alone.
                            copied=schema['selection']
                            request=owner['request']['request']
                            if schema['reply_name']!=request['remote'] or schema['body_hex']!=request['hex'][48:]:
                                raise ValueError('selected705 copyout/store request mismatch')
                            entry['right_table']=sample_retained_right(schema,owner['reply_name'],inf.pid,c['starttime'])
                            entry['right_table']['original_request']=request
                        emit(kind,entry=entry)
                        if kind=='completion_status_call':
                            entry['output']=reg('rdx');pending[(key,kind,rsp)]=entry
                            BP(reg('rip')+5,kind+'_return',(key,rsp))
                        return False
                    if kind.endswith('_return'):
                        entry=pending.pop((key,kind[:-7],rsp))
                        extra={}
                        if kind=='completion_submit_entry_return':submission_active.pop(key,None)
                        if kind=='completion705_return':
                            extra['reply']=packet(entry['reply'],40)
                            completion_threads.pop(key,None)
                        if entry.get('output'):extra['output_hex']=memory(entry['output'],4).hex()
                        emit(kind,entry=entry,registers=regs,site=auth(reg('rip')),**extra)
                        self.enabled=False;return False
                    entry=dict(registers=regs,frames=caller_chain(),site=auth(reg('rip')))
                    if kind=='completion705':
                        request=packet(reg('rdi'),word(reg('rdi'))>>32)
                        if request['id']!=705:return False
                        # A fresh sequence is scoped to this authenticated parent and thread birth.
                        entry.update(request=request,reply=reg('rsi'),sequence=len(completion_serial)+1)
                        completion_serial.append(entry['sequence']);completion_threads[key]=entry;completion_replies[request['remote']]=entry
                    elif kind=='completion805':
                        request=completion_replies.get(reg('rdi'))
                        if request is None:return False
                        entry['request']=request
                    elif kind=='completion_wait_call':
                        entry.update(target_auth=auth(word(reg('rbp')-0x68)),output=reg('rdx'))
                        entry['output_before']=memory(entry['output'],4).hex()
                    else:
                        if key not in completion_threads:return False
                        entry['request']=completion_threads[key]
                        if kind=='completion_operation':entry['output']=reg('rcx')
                        if kind=='completion_result_call':entry['output']=reg('rdx')
                    is_call=kind.endswith('_call')
                    length=3 if kind=='completion_wait_call' else 5
                    pending[(key,kind,rsp if is_call else rsp+8)]=entry
                    BP(reg('rip')+length if is_call else word(rsp),kind+'_return',(key,rsp if is_call else rsp+8))
                    emit(kind,entry=entry,namespace=os.readlink('/proc/%d/ns/pid'%inf.pid))
                elif kind.startswith('producer'):
                    regs={n:reg(n) for n in ['rip','rsp','rbp','rax','rbx','r12','r13','r14','r15','rdi','rsi','rdx','rcx','r8','r9']}
                    if kind=='producer704':
                        request=packet(reg('rdi'),word(reg('rdi'))>>32)
                        if request['id']!=704:return False
                        selected_threads.add(key)
                        entry=dict(request=request,reply=reg('rsi'),caller=auth(word(rsp)),registers=regs)
                        producers[key]=entry;producer_requests[request['remote']]=entry
                        pending[(key,kind,rsp+8)]=entry;BP(word(rsp),'producer704_return',(key,rsp+8))
                    elif kind=='producer_reply':
                        request=producer_requests.get(reg('rdi'))
                        if request is None:return False
                        entry=dict(registers=regs,request=request,caller=auth(word(rsp)),frames=caller_chain())
                        pending[(key,kind,rsp+8)]=entry;BP(word(rsp),'producer_reply_return',(key,rsp+8))
                    elif kind=='producer_reply_return':
                        entry=pending.pop((key,'producer_reply',rsp))
                        emit(kind,entry=entry,registers=regs,site=auth(reg('rip')));self.enabled=False;return False
                    elif kind=='producer_api_call':
                        target=word(reg('rbp')-0x60)
                        entry=dict(registers=regs,target_auth=auth(target),pid_address=word(rsp+32))
                        entry['pid_before']=memory(entry['pid_address'],4).hex()
                        pending[(key,kind,rsp)]=entry
                        BP(reg('rip')+3,'producer_api_return',(key,rsp))
                    elif kind=='producer_api_return':
                        entry=pending.pop((key,'producer_api_call',rsp))
                        emit(kind,entry=entry,raw_rax=reg('rax'),eax=reg('rax')&0xffffffff,pid_hex=memory(entry['pid_address'],4).hex(),site=auth(reg('rip')));self.enabled=False;return False
                    elif key not in producers:return False
                    elif kind=='producer704_return':
                        entry=pending.pop((key,'producer704',rsp))
                        emit(kind,entry=entry,reply=packet(entry['reply'],40),registers=regs,site=auth(reg('rip')));producers.pop(key,None);self.enabled=False;return False
                    elif kind.endswith('_return'):
                        entry=pending.pop((key,kind[:-7],rsp))
                        emit(kind,entry=entry,registers=regs,output_hex=memory(entry['output'],4).hex() if entry.get('output') else None,site=auth(reg('rip')));self.enabled=False;return False
                    else:
                        entry=dict(registers=regs,request=producers[key]['request'],frames=caller_chain())
                        if kind=='producer_policy':entry['target_auth']=auth(word(reg('rax')+0x68))
                        if kind=='producer_create':entry['output']=word(rsp+8)
                        if kind in ('producer_policy','producer_create','producer_start'):
                            pending[(key,kind,rsp)]=entry;BP(reg('rip')+(3 if kind=='producer_policy' else 5),kind+'_return',(key,rsp))
                    emit(kind,entry=entry,site=auth(reg('rip')),stack_hex=memory(rsp,64).hex(),namespace=os.readlink('/proc/%d/ns/pid'%inf.pid))
                elif kind in ('dispatch_call','dispatch_call2','dispatch_call3','dispatch_call4'):
                    target=reg({'dispatch_call':'rsi','dispatch_call2':'rdx','dispatch_call3':'rcx','dispatch_call4':'r8'}[kind]);proof=auth(target)
                    if not proof['mapping'].endswith(c.get('select_dispatch_path','/RuntimeRoot/sbin/launchd_sim')):return False
                    selected_threads.add(key)
                    entry=dict(target=target,target_auth=proof,context=reg('rdi'),args={n:reg(n) for n in ['rdi','rsi','rdx','rcx','r8','r9']},caller=auth(word(rsp)),frames=caller_chain())
                    emit('parent_dispatch',entry=entry);pending[(key,'dispatch_call',rsp+8)]=entry;BP(word(rsp),'dispatch_return',(key,rsp+8))
                elif kind=='dispatch_return':
                    emit('parent_dispatch_return',entry=pending.pop((key,'dispatch_call',rsp)),raw_rax=reg('rax'));self.enabled=False
                elif kind.startswith('operation'):
                    if key not in selected_threads:return False
                    if kind.endswith('_return'):
                        entry=pending.pop((key,kind[:-7],rsp));emit('operation_return',api=kind[:-7],entry=entry,result=reg('rax'));self.enabled=False
                    else:
                        entry=dict(args={n:reg(n) for n in ['rdi','rsi','rdx','rcx','r8','r9']},site=auth(reg('rip')),caller=auth(word(rsp)),frames=caller_chain())
                        emit('operation_entry',api=kind,entry=entry);pending[(key,kind,rsp+8)]=entry;BP(word(rsp),kind+'_return',(key,rsp+8))
                elif kind.startswith('account'):
                    if kind.endswith('_return'):
                        entry=pending.pop((key,kind[:-7],rsp)); extra={}
                        result=reg('rax')
                        if kind in ('account__fsi_get_line_return',) and result:
                            extra['line_hex']=cstring(result).hex()
                        if kind=='account_getpwuid_return' and result:
                            raw=memory(result,80)
                            extra['passwd_hex']=raw.hex()
                            extra['passwd']=dict(name=cstring(struct.unpack_from('<Q',raw,0)[0]).decode(),uid=struct.unpack_from('<I',raw,16)[0],gid=struct.unpack_from('<I',raw,20)[0],home=cstring(struct.unpack_from('<Q',raw,48)[0]).decode(),shell=cstring(struct.unpack_from('<Q',raw,56)[0]).decode())
                        if kind=='account_fopen_return' and result:
                            descriptors=list(Path('/proc',str(gdb.selected_inferior().pid),'fd').iterdir())
                            if len(descriptors)>256:raise ValueError('account descriptor bound')
                            extra['fds']=[]
                            for fd in descriptors:
                                try:
                                    st=fd.stat();extra['fds'].append(dict(fd=int(fd.name),target=os.readlink(fd),device=st.st_dev,inode=st.st_ino,size=st.st_size))
                                except OSError as e:extra['fds'].append(dict(fd=int(fd.name),error=str(e)))
                        if kind=='account_read_return' and 0<result<=65536:extra['bytes_hex']=memory(entry['args']['rsi'],min(result,entry['args']['rdx'])).hex()
                        emit('account_return',api=kind[:-7],entry=entry,result=result,**extra)
                        if kind=='account_getpwuid_return':accounts.pop(key,None)
                        self.enabled=False
                    else:
                        if kind=='account_getpwuid':
                            if reg('rdi')!=1000:return False
                            if key[0] not in account_pids and len(account_pids)>=1:return False
                            account_pids.add(key[0])
                            accounts[key]=dict(uid=reg('rdi'),rsp=rsp)
                        if key not in accounts:return False
                        entry=dict(args={n:reg(n) for n in ['rdi','rsi','rdx','rcx','r8','r9']},rsp=rsp,caller=word(rsp),caller_auth=auth(word(rsp)),site=auth(reg('rip')))
                        if kind in ('account_fopen','account_open'):entry['path_hex']=cstring(reg('rdi')).hex()
                        if kind=='account_fopen':entry['mode_hex']=cstring(reg('rsi')).hex()
                        if kind=='account__fsi_parse_user':entry['line_hex']=cstring(reg('r8')).hex()
                        if kind=='account_read':
                            try:entry['fd_target']=os.readlink('/proc/%d/fd/%d'%(gdb.selected_inferior().pid,reg('rdi')))
                            except OSError as e:entry['fd_error']=str(e)
                        if kind=='account_si_user_byuid' and reg('rdi'):
                            entry['module_hex']=memory(reg('rdi'),48).hex()
                            table=word(reg('rdi')+40);target=word(table+24)
                            entry['target']=target;entry['target_auth']=auth(target) if target else None
                        emit('account_entry',api=kind,entry=entry)
                        pending[(key,kind,rsp+8)]=entry;BP(word(rsp),kind+'_return',(key,rsp+8))
                elif kind=='fixture_parent':emit('fixture_parent',pid=gdb.selected_inferior().pid)
                elif kind in ('job_start','job_child','runtime_fork'):
                    fields=dict(args={n:reg(n) for n in ['rdi','rsi','rdx','rcx','r8','r9']},frames=caller_chain())
                    if kind!='runtime_fork':
                        fields['job']=reg('rdi');fields['raw']=memory(reg('rdi'),640).hex();fields['strings']={}
                        for offset in range(0,640,8):
                            try:
                                address=word(reg('rdi')+offset)
                                data=bytearray()
                                for i in range(512):
                                    b=memory(address+i,1)[0]
                                    if not b:break
                                    if b<32 or b>126:raise ValueError('nontext')
                                    data.append(b)
                                if len(data)>2:fields['strings'][str(offset)]=dict(address=address,text=data.decode())
                            except Exception:pass
                    if demand:
                        fields['identity']=demand.identity(gdb.selected_inferior())
                        if kind=='job_start':demand.choose_job(bytes.fromhex(fields['raw']))
                    emit(kind,**fields)
                elif kind in ('spawn','child_exit','exec'):
                    entry=dict(args={n:reg(n) for n in ['rdi','rsi','rdx','rcx','r8','r9']},rsp=rsp)
                    if kind in ('spawn','exec'):
                        address=reg('rsi') if kind=='spawn' else reg('rdi');data=bytearray()
                        for i in range(4096):
                            b=memory(address+i,1)[0]
                            if not b:break
                            data.append(b)
                        entry['path_hex']=data.hex()
                    entry['caller']=word(rsp);entry['caller_auth']=auth(word(rsp))
                    emit(kind+'_entry',entry=entry,frames=caller_chain())
                    if kind=='spawn' and demand and gdb.selected_inferior().num!=inf.num:
                        demand.transition_requested=gdb.selected_inferior()
                        return True
                    if kind!='child_exit':
                        pending[(key,kind,rsp+8)]=entry;BP(word(rsp),kind+'_return',(key,rsp+8))
                elif kind in ('spawn_return','exec_return'):
                    emit(kind,entry=pending.pop((key,kind[:-7],rsp)),result=reg('rax'));self.enabled=False
                elif kind in ('attrs','handler'):
                    entry=dict(args={n:reg(n) for n in ['rdi','rsi','rdx','rcx','r8','r9']},rsp=rsp)
                    if kind=='attrs':entry['count_in']=int.from_bytes(memory(reg('r8'),4),'little')
                    else:entry['event']=memory(reg('rsi'),32).hex()
                    pending[(key,kind,rsp+8)]=entry;emit(kind+'_entry',entry=entry,frames=caller_chain());BP(word(rsp),kind+'_return',(key,rsp+8))
                elif kind in ('attrs_return','handler_return'):
                    entry=pending.pop((key,kind[:-7],rsp));extra={}
                    if kind=='attrs_return':
                        count=int.from_bytes(memory(entry['args']['r8'],4),'little');extra=dict(count_out=count,info=memory(entry['args']['rcx'],min(count,entry['count_in'],64)*4).hex() if (reg('rax')&0xffffffff)==0 else None)
                    emit(kind,entry=entry,result=(reg('rax')&0xffffffff) if kind=='attrs_return' else None,raw_rax=reg('rax'),**extra);self.enabled=False
                elif kind.startswith('event') and not kind.endswith('_return'):
                    size={'event32':32,'event64':48,'event72':72}[kind];entry=dict(buffer=reg('rcx'),capacity=reg('r8'),size=size,args={n:reg(n) for n in ['rdi','rsi','rdx','rcx','r8','r9']})
                    pending[(key,kind)]=entry;emit('event_entry',api=kind,entry=entry,frames=caller_chain())
                    BP(word(rsp),kind+'_return',(key,rsp+8))
                elif kind.startswith('event'):
                    entry=pending.pop((key,kind[:-7]),None);result=reg('rax');count=result if result<0x80000000 else 0
                    emit('event_return',api=kind,result=result,entry=entry,bytes=memory(entry['buffer'],min(count,entry['capacity'],64)*entry['size']).hex() if entry and count else None,frames=caller_chain());self.enabled=False
                elif kind in ('transport','mach_api','mach_overwrite'):
                    parents=[v for k,v in pending.items() if len(k)==3 and k[0]==key and k[1] in ('mach_api','mach_overwrite','transport')]
                    parent=max(parents,key=lambda v:v['occurrence']) if parents else None
                    if c.get('selected_header_only') and kind!='mach_api' and parent is None:return False
                    caller=word(rsp)
                    try:caller_auth=auth(caller)
                    except Exception as e:caller_auth=dict(error=str(e),address=caller)
                    entry=dict(api=kind,site=auth(reg('rip')),options=reg('rsi'),send=reg('rdx'),receive=reg('rcx'),port=reg('r8'),buffer=reg('rdi') if kind=='mach_api' else word(rsp+16),caller=caller,caller_auth=caller_auth,rsp=rsp,timeout=reg('r9'),notify=word(rsp+8),thread=list(key),occurrence=len(mach_serial)+1,parent_occurrence=parent['occurrence'] if parent else None)
                    mach_serial.append(entry['occurrence'])
                    entry['packet']=packet(reg('rdi'),entry['send']) if entry['options']&1 else None
                    entry['caller_bytes']=memory(caller-5,21).hex()
                    # Earlier startup APIs are outside this selected invocation.
                    # Still refuse every mismatch once ID, options or caller selects it.
                    if c.get('selected_header_only') and kind=='mach_api' and not (
                            (entry['packet'] and entry['packet']['id']==1023)
                            or entry['options']==0x314003
                            or (caller_auth.get('sha256')=='0d730187419b58ca5f5f86c57eb2f4295f302b288b4c1b8b0ba4470006b284eb' and caller_auth.get('file_offset')==23635)):
                        return False
                    if c.get('selected_header_only') and kind=='mach_api' and not selected_header_valid(entry,c.get('selected_caller')):
                        emit('selected_header_refused',entry=entry,frames=caller_chain())
                        raise ValueError('selected header/caller refused')
                    if (key,kind,rsp+8) in pending:raise ValueError('API invocation stack reused while pending')
                    pending[(key,kind,rsp+8)]=entry;emit(kind+'_entry',entry=entry,frames=caller_chain())
                    if c.get('selected_wire'):
                        if kind=='transport':
                            if parent is None or not selected_header_valid(next(v for v in parents if v['api']=='mach_api'),c.get('selected_caller')):
                                raise ValueError('wire missing selected API parent')
                            entry['saved_returns']=sorted(parents+[dict(entry)],key=lambda v:v['occurrence'])
                            entry['process_birth']=birth('/proc/%d'%inf.pid)
                            entry['thread_birth']=birth('/proc/%d/task/%d'%(inf.pid,key[1]))
                            entry['namespace']=os.readlink('/proc/%d/ns/pid'%inf.pid)
                            entry['selection']=c.get('selected_join')
                            entry['stage_started']=time.monotonic()
                            wire_context[key]=entry
                            switch_wire(key)
                    else:BP(caller,kind+'_return',(key,rsp+8))
                elif kind in ('transport_return' ,'mach_api_return','mach_overwrite_return'):
                    context=wire_context.get(key) if c.get('selected_wire') else None
                    if c.get('selected_wire'):
                        if context is None:raise ValueError('wire return without lifetime')
                        wire_lifetime(context,key)
                    entry=pending.pop((key,kind[:-7],rsp),None)
                    if entry is None:raise ValueError('API return without entry')
                    response=packet(entry['buffer'],entry['receive']) if entry and reg('rax')==0 and entry['options']&2 else None
                    if c.get('select_705') and response and response['id']==705:selected_threads.add(key)
                    raw=reg('rax')&0xffffffff;result=raw-(1<<32) if raw>>31 else raw
                    emit(kind,entry=entry,result=result,raw_rax=reg('rax'),response=response,raw_receive=packet(entry['buffer'],entry['receive']) if entry and entry['options']&2 else None,frames=caller_chain());self.enabled=False
                    if context:
                        context['saved_returns']=[v for v in context['saved_returns'] if v['occurrence']!=entry['occurrence']]
                        if kind=='mach_api_return':
                            wire_context.pop(key)
                            emit('wire_interval_end',occurrence=entry['occurrence'],reason='actual original API return')
                            for old in breaks:
                                if old.is_valid():old.enabled=False
                            for site in c['sites']:BP(site['address'],site['name'])
                elif kind in ('block_call','reply_call','function_call'):
                    if c.get('select_705') and key not in selected_threads:return False
                    target=reg('rcx') if kind=='function_call' else word(reg('rdi')+16)
                    length=2 if kind=='function_call' else 3
                    callbacks[(key,rsp)]=dict(target=target,target_auth=auth(target),call=reg('rip'),arguments={n:reg(n) for n in ('rdi','rsi','rdx')})
                    emit(kind,callback=callbacks[(key,rsp)])
                    BP(target,'callback_entry',(key,rsp-8));BP(reg('rip')+length,'callback_return',(key,rsp))
                elif kind=='callback_entry':emit(kind,callback=callbacks.get((key,rsp+8)),saved_return=word(rsp));self.enabled=False
                elif kind=='callback_return':emit(kind,callback=callbacks.pop((key,rsp),None),rax=reg('rax'));self.enabled=False
            except Exception as error:
                from tools.observe_filesystem_identity_receiver import publication_error_fields
                failure.append(str(error));emit('error',error=str(error),**publication_error_fields(error));return True
            return False
    for cmd in ['set pagination off','set confirm off','set print thread-events off','handle all nostop noprint pass','handle SIGTRAP stop print nopass','handle SIGSEGV SIGBUS SIGILL stop print pass','handle SIGINT stop print nopass']:gdb.execute(cmd,to_string=True)
    gdb.execute('handle SIGALRM stop print pass',to_string=True)
    timer=None;demand=None;child_controller=None
    if c.get('demand'):
        from tools.observe_filesystem_identity_demand import Demand
        def fork_sites(child):
            parent=gdb.selected_inferior()
            gdb.execute('inferior %d'%child.num,to_string=True)
            for site in c['sites']:BP(site['address'],site['name'])
            gdb.execute('inferior %d'%parent.num,to_string=True)
        def exec_sites(child, reason='exec'):
            validated.clear()
            sites=[]
            for bp in breaks:
                if bp.is_valid() and bp.inferior==child.num:
                    locations=[dict(address=l.address,thread_groups=list(l.thread_groups)) for l in bp.locations]
                    # inferior is GDB's native descriptor; also verify each actual
                    # location belongs exclusively to the stopped program space.
                    if reason.startswith('terminal'):
                        if gdb.selected_inferior()!=child or not gdb.selected_thread().is_stopped():
                            raise RuntimeError('terminal retirement requires selected stopped owner')
                        if any(l['thread_groups']!=[child.num] for l in locations):
                            raise RuntimeError('terminal site has foreign program-space location: '+repr(locations))
                    sites.append(dict(number=bp.number,kind=bp.kind,inferior=bp.inferior,locations=locations))
            for site in sites:
                next(bp for bp in breaks if bp.is_valid() and bp.number==site['number']).delete()
            emit('exec_sites_retired',inferior=child.num,reason=reason,sites=sites,
                 owner_pid=child.pid,owner_birth=birth('/proc/%d'%child.pid),
                 program_space=child.progspace.filename)

        cleared=set()
        def rearm_sites(child):
            maps=Path('/proc',str(child.pid),'maps').read_text()
            required=['/sbin/launchd','/usr/lib/system/libsystem_kernel.dylib','/usr/lib/system/libsystem_info.dylib']
            if not any(l.endswith('/sbin/launchd') and 'x' in l.split()[1] for l in maps.splitlines()):cleared.add(child.num)
            if child.num not in cleared:return False
            if not all(any(l.endswith(p) and 'x' in l.split()[1] for l in maps.splitlines()) for p in required):return False
            config=configure(child.pid,out,host=True)
            # A transition may relocate images but may not substitute their bytes.
            known={v['sha256'] for v in c['images'].values()}
            if any(v['sha256'] not in known for v in config['images'].values()):raise ValueError('transition image changed')
            c['images'].update(config['images']);validated.clear()
            for site in config['sites']:BP(site['address'],site['name'])
            emit('transition_rearmed',config=config,identity=demand.identity(child))
            return True
        demand=Demand(emit,fork_sites,exec_sites,rearm_sites,config=c)
    try:
        snapshot()
        for site in ([] if c.get('exec_child') else c['sites']):
            if site['name'] not in ('completion_submit_call','completion_submit_entry','completion_submit_nonnull','completion_submit_empty','completion_wake_call','completion_wake_entry','completion_consume','completion_cleared','completion_status_call'):BP(site['address'],site['name'])
        if c.get('exec_child'):demand.begin_transition(inf)
        emit('armed',maps=Path('/proc',str(inf.pid),'maps').read_text())
        (out/'armed').touch()
        if c.get('fixture_go'):Path(c['fixture_go']).touch()
        if c.get('returned_child'):
            child_controller=subprocess.Popen(['python3',str(Path(__file__).resolve()),'--returned-child',str(out)],stdout=(out/'child-controller.stdout').open('wb'),stderr=(out/'child-controller.stderr').open('wb'))
        timer=subprocess.Popen(['python3',str(Path(__file__).resolve()),'--interrupt',str(os.getpid()),str(c['seconds'])])
        resume='continue'
        while inf.pid:
            gdb.execute(resume)
            if demand and demand.resume_stop():
                resume='continue';continue
            if not inf.pid:break
            sig=int(gdb.parse_and_eval('$_siginfo.si_signo'))
            emit('signal',signal=sig)
            if demand and gdb.selected_inferior().pid!=inf.pid and sig in (11,7,4):
                resume='signal %d'%sig;continue
            if sig==14:
                emit('terminal_signal',signal=sig,pid=inf.pid,starttime=c['starttime'],namespace=os.readlink('/proc/%d/ns/pid'%inf.pid))
                resume='signal SIGALRM';continue
            if failure or sig!=5:break
            resume='signal SIGTRAP'
    except BaseException as error:emit('error',error=repr(error))
    finally:
        if timer:
            timer.terminate();timer.wait()
        if child_controller:child_controller.wait(timeout=15)
        for bp in breaks:
            if bp.is_valid():bp.delete()
        if demand:demand.close()
        if inf.pid:
            gdb.execute('inferior %d'%inf.num,to_string=True)
            snapshot()
            emit('detach',wire_pending=list(wire_pending.values()),wire_context=list(wire_context.values()),pending=list(pending.values()),callbacks=list(callbacks.values()),result=gdb.execute('detach',to_string=True))

def child_log_pids(text, guest):
    """Exact server PID pair, never numeric guest/Linux equivalence."""
    import re
    return sorted({int(m.group(1)) for m in re.finditer(r'from PID (\d+) \('+str(guest)+r'\),',text)})


def child_capture_seconds(elapsed):
    return max(1,min(95,130-elapsed))


def selected_child_request(rows, helper_rows):
    successes=[r for r in helper_rows if r['kind']=='producer_api_return' and r['eax']==0]
    for request in rows:
        if request['kind']!='completion705':continue
        guest=struct.unpack_from('<i',bytes.fromhex(request['entry']['request']['hex']),32)[0]
        for spawn in successes:
            if int.from_bytes(bytes.fromhex(spawn['pid_hex']),'little',signed=True)==guest and spawn['unix']<=request['unix']:
                return dict(request=request,spawn=spawn,guest=guest)
    return None


SELECTED_WIRE_VMS = [('wire_send_entry',0x6a85c),('wire_send_return',0x6a861),
                     ('wire_receive_entry',0x6a8d7),('wire_receive_return',0x6a8dc)]
SELECTED_CLIENT_SHA = 'c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61'


def selected_wire_route(read, relocate):
    """Authenticate the selected direct route, including the duplicate wrapper."""
    for vm, expected in [(0x791c6,'e86516ffff'),(0x6a855,'c704242e000000'),
                         (0x6a85c,'e8e136feff'),(0x4df42,'8b4424084989ca0f05c3')]:
        if read(vm,len(bytes.fromhex(expected))) != bytes.fromhex(expected):
            raise ValueError('selected wire route bytes mismatch at '+hex(vm))
    for vm,target in [(0x791c6,0x6a830),(0x6a85c,0x4df42),(0x6a8d7,0x4df42)]:
        call=read(vm,5)
        if call[0]!=0xe8 or vm+5+struct.unpack('<i',call[1:])[0]!=target:
            raise ValueError('selected wire rel32 route mismatch')
    return [dict(name=name,address=relocate(vm)) for name,vm in SELECTED_WIRE_VMS]


def configure_selected_child(pid, directory, identity=None):
    from xsim.macho import MachO
    maps=Path('/proc',str(pid),'maps').read_text();images={};sites=[];raw_images={};wire_sites=[]
    sampled={v['path']:v['sha256'] for v in (identity or {}).get('mapped_samples',[]) if v.get('equal')}
    for line in maps.splitlines():
        row=line.split(maxsplit=5)
        if len(row)!=6 or 'x' not in row[1] or not row[5].startswith('/'):continue
        path=Path('/proc',str(pid),'root')/row[5].lstrip('/')
        pin=sampled.get(row[5])
        if pin is None:
            raw_images.setdefault(row[5],path.read_bytes());pin=hashlib.sha256(raw_images[row[5]]).hexdigest()
        images[row[5]]=dict(sha256=pin,aliases=[str(path)])
        names=([('transport','_dserver_rpc_mach_msg_overwrite'),('mach_api','_mach_msg'),('mach_overwrite','_mach_msg_overwrite')] if row[5].endswith('/libsystem_kernel.dylib') else [])
        if names:
            if row[5] not in raw_images:raw_images[row[5]]=path.read_bytes()
            raw=raw_images[row[5]];m=MachO(raw)
            for name,symbol in names:
                if symbol not in m.symbols:raise ValueError('selected child ABI symbol absent: '+symbol)
                off=raw.find(m.data[:32])+m.file_offset(m.symbols[symbol])
                address=int(row[0].split('-')[0],16)+off-int(row[2],16)
                if int(row[0].split('-')[0],16)<=address<int(row[0].split('-')[1],16):
                    sites.append(dict(name=name,address=address,symbol=symbol))
        if names:
            if pin!=SELECTED_CLIENT_SHA or hashlib.sha256(raw).hexdigest()!=SELECTED_CLIENT_SHA:
                raise ValueError('selected wire image pin mismatch')
            def read(vm,size):
                off=raw.find(m.data[:32])+m.file_offset(vm)
                return raw[off:off+size]
            def relocate(vm):
                off=raw.find(m.data[:32])+m.file_offset(vm)
                return int(row[0].split('-')[0],16)+off-int(row[2],16)
            for site in selected_wire_route(read,relocate):
                if int(row[0].split('-')[0],16)<=site['address']<int(row[0].split('-')[1],16):
                    wire_sites.append(site)
    if len(sites)!=3:raise ValueError('selected child Mach image set incomplete')
    if len(wire_sites)!=4:raise ValueError('selected child wire mapping incomplete')
    stat=Path('/proc',str(pid),'stat').read_text()
    return dict(pid=pid,starttime=stat[stat.rindex(')')+2:].split()[19],directory=str(directory),images=images,sites=sites,selected_header_only=True,selected_wire=len(wire_sites)==4,wire_sites=wire_sites)


def selected_header_valid(entry, caller=None):
    # The API's send size is authoritative here; retain the caller's raw
    # msgh_size independently, including the measured pre-call zero.
    p=entry['packet']
    proof=entry['caller_auth']
    if caller is None and (entry.get('site',{}).get('sha256')!='c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61' or not entry.get('caller_bytes','').startswith('e8bf970000')):
        return False
    caller=caller or dict(sha256='0d730187419b58ca5f5f86c57eb2f4295f302b288b4c1b8b0ba4470006b284eb',file_offset=23635,instruction_bytes='89c38d83feffffef83f80e0f872f0100')
    return (entry['send']==24 and entry['options']==0x314003 and entry['receive']==56 and p is not None
            and len(bytes.fromhex(p['hex']))==24 and not p['bits']&0x80000000
            and p['id']==1023 and p['remote']!=0 and p['local']!=0
            and p['bits']&0x1f==19 and (p['bits']>>8)&0x1f==21
            and entry['port']==p['local'] and 'error' not in proof
            and all(proof.get(k)==v for k,v in caller.items()))


def child_join_reference(selection, path):
    return dict(guest=selection['guest'],pid=selection['pid'],birth=selection['birth'],
                selection=str(path),sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest())


def observe_returned_child(directory):
    """Join the fresh705 child to server identity before bounded syscall observation."""
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from tools.run_filesystem_identity_kernel import capture_process_identity
    out=Path(directory);target=out/'returned-child';target.mkdir()
    log=Path('/mnt/DATA/xsim-linux-cache/fir5p/private/var/log/dserver.log')
    started=time.monotonic();deadline=started+130;selection=None
    refusals={}
    while time.monotonic()<deadline:
        try:
            rows=[json.loads(l) for l in (out/'events.jsonl').read_text().splitlines() if l.endswith('}')]
            helper=out.parent/'bootstrap-helper/events.jsonl'
            helper_rows=[json.loads(l) for l in helper.read_text().splitlines() if l.endswith('}')] if helper.exists() else []
            joined=selected_child_request(rows,helper_rows)
            if joined:
                request=joined['request'];guest=joined['guest']
                # Bound every read even when the server debug stream grows rapidly.
                with log.open('rb') as f:
                    f.seek(max(0,os.fstat(f.fileno()).st_size-64*1024*1024));text=f.read(64*1024*1024).decode(errors='replace')
                for pid in child_log_pids(text,guest):
                    try:
                        proc=Path('/proc',str(pid));identity=capture_process_identity(proc)
                        stat=identity['stat'];fields=stat[stat.rindex(')')+2:].split();birth=fields[19]
                        if int(fields[1])!=request['thread'][0]:raise ValueError('selected child parent mismatch')
                        if identity['pid_namespace']!=request.get('namespace',os.readlink('/proc/self/ns/pid')):raise ValueError('selected namespace mismatch')
                        nspid=next(l.split()[1:] for l in identity['status'].splitlines() if l.startswith('NSpid:'))
                        if int(nspid[-1])!=guest:raise ValueError('selected guest PID mismatch')
                        samples=[v for v in identity['mapped_samples'] if v.get('path','').endswith('/launchctl') and v.get('equal') and v.get('sha256')=='def78b103b149ad6d67b2e1a9e6dd4de0e1a1b7e4e00683e5fb5f2f78bfd2f48']
                        if not samples:raise ValueError('original launchctl bytes not sampled')
                        if any(l.startswith('TracerPid:') and int(l.split()[1]) for l in identity['status'].splitlines()):raise ValueError('selected child already traced')
                        config=configure_selected_child(pid,target,identity)
                        if time.monotonic()>=deadline:raise ValueError('selection authentication exhausted remaining ceiling')
                        if config['starttime']!=birth:raise ValueError('selected birth changed')
                        selection=dict(**joined,pid=pid,birth=birth,identity=identity,server_lines=[l for l in text.splitlines() if 'from PID '+str(pid)+' ('+str(guest)+'),' in l]);break
                    except (OSError,ValueError,ProcessLookupError) as error:
                        refusals[str(error)]=refusals.get(str(error),0)+1
            else:refusals['no joined successful spawn/705']=refusals.get('no joined successful spawn/705',0)+1
        except (OSError,ValueError) as error:refusals[str(error)]=refusals.get(str(error),0)+1
        if selection:break
        time.sleep(.05)
    (target/'coverage.json').write_text(json.dumps(dict(refusals=refusals,elapsed=time.monotonic()-started,selection_missing=selection is None),indent=2)+'\n')
    (target/'selection.json').write_text(json.dumps(selection,indent=2)+'\n')
    if selection is None:return
    if (out.parent/'selected-backend.json').exists():config['selected_backend']=str(out.parent/'receiver')
    config.update(seconds=child_capture_seconds(time.monotonic()-started),selected_join=child_join_reference(selection,target/'selection.json'))
    (target/'config.json').write_text(json.dumps(config,indent=2)+'\n')
    command=bootstrap_command(target/'config.json',selection['pid'])
    start=time.monotonic();result=subprocess.run(command,capture_output=True,timeout=config['seconds']+10)
    for name,raw in [('stdout',result.stdout),('stderr',result.stderr)]:(target/name).write_bytes(raw)
    (target/'receipt.json').write_text(json.dumps(dict(command=command,exit_code=result.returncode,elapsed_seconds=time.monotonic()-start,stdout_sha256=hashlib.sha256(result.stdout).hexdigest(),stderr_sha256=hashlib.sha256(result.stderr).hexdigest()),indent=2)+'\n')


if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--interrupt':
        time.sleep(float(sys.argv[3]));os.kill(int(sys.argv[2]),2)
    elif len(sys.argv)>1 and sys.argv[1]=='--returned-child':observe_returned_child(sys.argv[2])
    else:run()
