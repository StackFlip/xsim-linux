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
    out=Path(directory)
    if (out/'pre-send.json').exists():raise ValueError('selected backend boundary already used')
    ready,raw=read_published_json(out/'backend-ready.json')
    if not ready.get('ready'):raise ValueError('selected backend not ready')
    server=backend_identity(ready['server']['pid'])
    if server!=ready['server']:raise ValueError('selected backend server identity changed')
    client=backend_identity(client_pid)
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
    c=bootstrap_config()
    if c.get('stopped_authentication'):c=stopped_authentication_config(c)
    out=Path(c['directory'])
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
                            if c.get('selected_identity'):
                                boundary=validated_selected_boundary(c,inf.pid,item,os.getpid(),
                                    lambda evidence:emit('selected_stopped_identity',diagnostic=evidence,
                                        selected_thread=list(key),occurrence=item['occurrence']))
                            else:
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
    maps=identity['maps'] if identity and 'maps' in identity else Path('/proc',str(pid),'maps').read_text();images={};sites=[];raw_images=dict((identity or {}).get('raw_images',{}));wire_sites=[]
    sampled={v['path']:v['sha256'] for v in (identity or {}).get('mapped_samples',[]) if v.get('equal')}
    for line in maps.splitlines():
        row=line.split(maxsplit=5)
        if len(row)!=6 or 'x' not in row[1] or not row[5].startswith('/'):continue
        path=Path('/proc',str(pid),'root')/row[5].lstrip('/')
        if identity and 'raw_images' in identity and row[5] not in raw_images:continue
        pin=sampled.get(row[5])
        if pin is None:
            if row[5] not in raw_images:raw_images[row[5]]=path.read_bytes()
            pin=hashlib.sha256(raw_images[row[5]]).hexdigest()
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


SELECTED_REQUIRED = {
    '/launchctl': 'def78b103b149ad6d67b2e1a9e6dd4de0e1a1b7e4e00683e5fb5f2f78bfd2f48',
    '/libsystem_kernel.dylib': SELECTED_CLIENT_SHA,
    '/libsystem_notify.dylib': '0d730187419b58ca5f5f86c57eb2f4295f302b288b4c1b8b0ba4470006b284eb',
}


def selection_remaining(deadline):
    remaining=deadline-time.monotonic()
    if remaining<=0:raise ValueError('selection absolute deadline exhausted')
    return remaining


def selection_read(path, limit, deadline):
    selection_remaining(deadline)
    with Path(path).open('rb') as stream:data=stream.read(limit+1)
    selection_remaining(deadline)
    if len(data)>limit:raise ValueError('selection read exceeds byte cap: '+str(path))
    return data


def selected_process(proc, deadline, tracer=0):
    raw=selection_read(proc/'stat',8192,deadline).decode();fields=raw[raw.rindex(')')+2:].split()
    status=selection_read(proc/'status',65536,deadline).decode()
    values={l.split(':')[0]:l.split(':',1)[1].strip() for l in status.splitlines() if ':' in l}
    if fields[0] in ('Z','X','x'):raise ValueError('selected process dead')
    if int(values['TracerPid'])!=tracer:raise ValueError('selected process tracer mismatch')
    return dict(pid=int(proc.name),birth=fields[19],parent=int(fields[1]),
                namespace=os.readlink(proc/'ns/pid'),nspid=[int(v) for v in values['NSpid'].split()])


def selected_candidate(proc, joined, deadline, tracer=0):
    request=joined['request'];parent=Path('/proc',str(request['thread'][0]))
    # The parent is intentionally traced by the existing parent observer.
    status=selection_read(parent/'status',65536,deadline).decode()
    parent_tracer=int(next(l.split()[1] for l in status.splitlines() if l.startswith('TracerPid:')))
    anchor=dict(selected_process(parent,deadline,parent_tracer),tracer=parent_tracer)
    if anchor['birth']!=request['process_birth']:raise ValueError('selected parent birth mismatch')
    if anchor['namespace']!=request['namespace']:raise ValueError('selected parent namespace mismatch')
    child=selected_process(proc,deadline,tracer)
    if child['parent']!=anchor['pid']:raise ValueError('selected child parent mismatch')
    if child['namespace']!=anchor['namespace']:raise ValueError('selected child namespace mismatch')
    if child['nspid'][-1]!=joined['guest']:raise ValueError('selected child guest mismatch')
    return dict(child=child,parent=anchor,joined=joined)


def selected_maps_change_evidence(identity, maps):
    """Retain the compared buffers; row equality is not backing validation."""
    selected=identity['maps']
    def required(text):
        return [line for line in text.splitlines() if len(line.split(maxsplit=5))==6
                and any(line.split(maxsplit=5)[5].endswith(s) for s in SELECTED_REQUIRED)]
    old=selected.splitlines();new=maps.splitlines();old_set=set(old);new_set=set(new)
    removed=[line for line in old if line not in new_set]
    added=[line for line in new if line not in old_set]
    before=required(selected);after=required(maps)
    def bounded(rows):return [line[:1024] for line in rows[:256]]
    return dict(child=identity['child'],parent=identity['parent'],joined=identity['joined'],
        selected_maps=selected,stopped_maps=maps,maps_complete=True,
        selected_sha256=hashlib.sha256(selected.encode()).hexdigest(),
        stopped_sha256=hashlib.sha256(maps.encode()).hexdigest(),
        removed=bounded(removed),added=bounded(added),removed_count=len(removed),added_count=len(added),
        diff_complete=len(removed)<=256 and len(added)<=256 and all(len(line)<=1024 for line in removed+added),
        required_selected_rows=bounded(before),required_stopped_rows=bounded(after),
        required_rows_complete=len(before)<=256 and len(after)<=256 and all(len(line)<=1024 for line in before+after),
        required_pins=SELECTED_REQUIRED,
        classification='required-rows-unchanged-backing-unverified' if before==after else 'required-mapping-rows-changed',
        backing_identity_revalidated=False,scope='exact rejecting maps read; raw row comparison only, no stopped descriptor/hash/live-site proof')


def revalidate_selected(identity, tracer=0, deadline=None, on_maps_change=None, on_identity=None):
    deadline=deadline if deadline is not None else time.monotonic()+5
    current=selected_candidate(Path('/proc',str(identity['child']['pid'])),identity['joined'],deadline,tracer)
    if current!= {k:identity[k] for k in ('child','parent','joined')}:raise ValueError('selected birth or identity changed')
    maps=selection_read(Path('/proc',str(identity['child']['pid']),'maps'),1024*1024,deadline).decode()
    changed=maps!=identity['maps']
    diagnostic=selected_maps_change_evidence(identity,maps)
    if changed and on_maps_change is not None:on_maps_change(diagnostic)
    try:
        if len(maps.splitlines())>8192:raise ValueError('selected maps exceed row cap')
        if not diagnostic['diff_complete'] or not diagnostic['required_rows_complete']:
            raise ValueError('selected mapping diagnostic truncated')
        if 'required_identity' in identity:
            manifest={}
            diagnostic.update(required_selected=identity['required_identity'],required_stopped=manifest)
            selected_required_identity(Path('/proc',str(identity['child']['pid'])),maps,
                identity['configured_sites'],deadline,manifest)
            diagnostic.update(required_selected=identity['required_identity'],required_stopped=manifest,
                backing_identity_revalidated=True)
            if manifest!=identity['required_identity']:raise ValueError('selected required backing/site identity changed')
            diagnostic['classification']='unrelated-map-change-required-identity-unchanged' if changed else 'required-identity-unchanged'
    except (OSError,ValueError,KeyError,StopIteration) as error:
        diagnostic.update(identity_error=str(error),classification='required-identity-changed-or-unverified')
        if on_identity is not None:on_identity(diagnostic)
        raise
    try:final=selected_candidate(Path('/proc',str(identity['child']['pid'])),identity['joined'],deadline,tracer)
    except (OSError,ValueError,KeyError,StopIteration) as error:
        diagnostic.update(identity_error=str(error),classification='required-identity-changed-or-unverified')
        if on_identity is not None:on_identity(diagnostic)
        raise
    if final!=current:
        diagnostic.update(identity_error='selected identity changed during stopped authentication',classification='required-identity-changed-or-unverified')
        if on_identity is not None:on_identity(diagnostic)
        raise ValueError('selected identity changed during stopped authentication')
    diagnostic.update(stopped_identity=final,expected_child_tracer=tracer)
    if on_identity is not None:on_identity(diagnostic)
    if changed:raise ValueError('selected mappings changed')
    # A read/hash worker cannot consume a refreshed selection budget.
    selection_remaining(deadline)
    return diagnostic


def validated_selected_boundary(config,pid,item,tracer,emit):
    if not config.get('selected_identity',{}).get('required_identity'):
        raise ValueError('selected required identity absent')
    revalidate_selected(config['selected_identity'],tracer=tracer,on_identity=emit)
    return selected_backend_boundary(config['selected_backend'],pid,config['selected_join']['guest'],item)


def selected_required_identity(proc,maps,sites,deadline,receipt=None):
    """Full mapped backing and configured hook proof, scoped to one live lifetime."""
    rows=[line.split(maxsplit=5) for line in maps.splitlines()]
    if len(rows)>8192:raise ValueError('selected maps exceed row cap')
    required=[r for r in rows if len(r)==6 and 'x' in r[1] and any(r[5].endswith(s) for s in SELECTED_REQUIRED)]
    if not required or len(required)>32:raise ValueError('selected image mappings exceed cap or missing')
    if any(not any(r[5].endswith(s) for r in required) for s in SELECTED_REQUIRED):
        raise ValueError('selected required image missing')
    if len(sites)>32:raise ValueError('selected site cap')
    cache={};images=[];hooks=[];total=0
    if receipt is None:receipt={}
    receipt.update(images=images,sites=hooks,complete=False)
    with (proc/'mem').open('rb',buffering=0) as memory:
        for row in required:
            with (proc/'root'/row[5].lstrip('/')).open('rb') as stream:
                reconciliation={}
                st=os.fstat(stream.fileno())
                proof=dict(row=row,mount=reconciliation,complete=False,descriptor_stat=dict(device=st.st_dev,inode=st.st_ino,size=st.st_size,mtime_ns=st.st_mtime_ns,ctime_ns=st.st_ctime_ns))
                images.append(proof)
                key=selected_backing(stream,row,proc.name,deadline,reconciliation)
                if key not in cache:
                    raw=stream.read(64*1024*1024+1);selection_remaining(deadline)
                    total+=len(raw)
                    if len(raw)!=key[2] or total>128*1024*1024:raise ValueError('selected image read extent mismatch')
                    cache[key]=(raw,hashlib.sha256(raw).hexdigest())
                raw,pin=cache[key]
                if key!=selected_backing(stream,row,proc.name,deadline):raise ValueError('selected backing changed during read')
                expected=next(v for suffix,v in SELECTED_REQUIRED.items() if row[5].endswith(suffix))
                proof.update(sha256=pin,expected_sha256=expected,descriptor=list(key))
                if pin!=expected:raise ValueError('selected required full image hash mismatch: '+row[5])
                address=int(row[0].split('-')[0],16);end=int(row[0].split('-')[1],16);offset=int(row[2],16)
                memory.seek(address);live=memory.read(32)
                proof['live']=dict(address=address,offset=offset,hex=live.hex(),expected_hex=raw[offset:offset+32].hex())
                if len(live)!=32 or live!=raw[offset:offset+32]:raise ValueError('selected live bytes mismatch')
                proof.update(descriptor=list(key),sha256=pin,
                    live=dict(address=address,offset=offset,hex=live.hex()),complete=True)
                for site in sites:
                    addr=site['address']
                    if not address<=addr<end:continue
                    off=offset+addr-address
                    if addr+16>end:raise ValueError('selected hook extent outside mapping')
                    memory.seek(addr);data=memory.read(16)
                    hooks.append(dict(site=site,row=row,offset=off,hex=data.hex(),expected_hex=raw[off:off+16].hex(),sha256=pin))
                    if len(data)!=16 or data!=raw[off:off+16]:raise ValueError('selected hook live bytes mismatch')
    if len(hooks)!=len(sites):raise ValueError('selected hook mapping missing or ambiguous')
    receipt['complete']=True
    return receipt


def selected_backing(stream, row, pid, deadline, reconciliation=None):
    st=os.fstat(stream.fileno());device=(os.major(st.st_dev),os.minor(st.st_dev))
    expected=tuple(int(v,16) for v in row[3].split(':'))
    actual=device;mount=None;devices=set()
    if device!=expected:
        info=selection_read('/proc/self/fdinfo/'+str(stream.fileno()),8192,deadline).decode()
        mount=next(l.split()[1] for l in info.splitlines() if l.startswith('mnt_id:'))
        devices=set()
        for subject in ('self',str(pid)):
            text=selection_read('/proc/'+subject+'/mountinfo',1024*1024,deadline).decode()
            devices.update(tuple(map(int,l.split()[2].split(':'))) for l in text.splitlines() if l.split()[0]==mount)
        if reconciliation is not None:reconciliation.update(descriptor_device=list(actual),mapped_device=list(expected),mount_id=mount,reconciled_devices=[list(d) for d in sorted(devices)],method='mountinfo')
        if len(devices)!=1:raise ValueError('selected backing mount ambiguous')
        device=next(iter(devices))
    if reconciliation is not None:reconciliation.update(descriptor_device=list(actual),mapped_device=list(expected),mount_id=mount,reconciled_devices=[list(d) for d in sorted(devices)] if mount is not None else [],method='mountinfo' if mount is not None else 'direct')
    if device!=expected or st.st_ino!=int(row[4]):raise ValueError('selected backing device/inode mismatch')
    if st.st_size>64*1024*1024:raise ValueError('selected image exceeds byte cap')
    return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)


def authenticate_selected(proc, joined, deadline, phase, tracer=0, stopped=None):
    identity=selected_candidate(proc,joined,deadline,tracer);phase('cheap-identity',identity=identity)
    def revalidate(stage):
        diagnostic_available=False
        def retain(diagnostic):
            nonlocal diagnostic_available
            if diagnostic.get('identity_error') or diagnostic['selected_sha256']!=diagnostic['stopped_sha256']:
                phase('revalidation-diagnostic',stage=stage,diagnostic=diagnostic)
                diagnostic_available=True
        try:
            if stopped is not None:stopped()
            revalidate_selected(identity,tracer=tracer,deadline=deadline,on_identity=retain)
        except (OSError,ValueError,KeyError,StopIteration) as error:
            phase('revalidation-refused',stage=stage,predicate=str(error),diagnostic_available=diagnostic_available)
            raise
    maps=selection_read(proc/'maps',1024*1024,deadline).decode();rows=[l.split(maxsplit=5) for l in maps.splitlines()]
    if len(rows)>8192:raise ValueError('selected maps exceed row cap')
    identity['maps']=maps;phase('maps',bytes=len(maps.encode()),rows=len(rows))
    required=[r for r in rows if len(r)==6 and 'x' in r[1] and any(r[5].endswith(s) for s in SELECTED_REQUIRED)]
    if set(s for s in SELECTED_REQUIRED if any(r[5].endswith(s) for r in required))!=set(SELECTED_REQUIRED):
        raise ValueError('selected required image missing')
    if len(required)>32:raise ValueError('selected image mappings exceed cap')
    cache={};raw_images={};samples=[];total=0
    with (proc/'mem').open('rb',buffering=0) as memory:
        for row in required:
            selection_remaining(deadline)
            backing=proc/'root'/row[5].lstrip('/')
            with backing.open('rb') as stream:
                key=selected_backing(stream,row,proc.name,deadline)
                if key not in cache:
                    phase('image-read-start',path=row[5],backing=key)
                    raw=stream.read(64*1024*1024+1);selection_remaining(deadline)
                    total+=len(raw)
                    if len(raw)!=key[2] or total>128*1024*1024:raise ValueError('selected image read extent mismatch')
                    pin=hashlib.sha256(raw).hexdigest();cache[key]=(raw,pin)
                    phase('image-read-end',path=row[5],backing=key,bytes=len(raw),sha256=pin,distinct=len(cache),total_bytes=total)
                raw,pin=cache[key]
                if selected_backing(stream,row,proc.name,deadline)!=key:raise ValueError('selected backing changed during read')
            expected=next(pin for suffix,pin in SELECTED_REQUIRED.items() if row[5].endswith(suffix))
            if pin!=expected:raise ValueError('selected required full image hash mismatch: '+row[5])
            address=int(row[0].split('-')[0],16);offset=int(row[2],16)
            memory.seek(address);live=memory.read(32)
            if len(live)!=32 or live!=raw[offset:offset+32]:raise ValueError('selected live bytes mismatch')
            raw_images[row[5]]=raw;samples.append(dict(path=row[5],sha256=pin,equal=True,address=address,offset=offset,device=row[3],inode=row[4]))
    revalidate('post-images');phase('revalidated')
    config=configure_selected_child(int(proc.name),phase.directory,dict(maps=maps,raw_images=raw_images,mapped_samples=samples))
    # Authenticate every actual configured hook's live bytes as well as mapping samples.
    with (proc/'mem').open('rb',buffering=0) as memory:
        for site in config['sites']+config['wire_sites']:
            address=site['address'];row=next(r for r in required if int(r[0].split('-')[0],16)<=address<int(r[0].split('-')[1],16))
            offset=int(row[2],16)+address-int(row[0].split('-')[0],16)
            memory.seek(address)
            if memory.read(16)!=raw_images[row[5]][offset:offset+16]:raise ValueError('selected hook live bytes mismatch')
    revalidate('post-configuration');selection_remaining(deadline)
    if config['starttime']!=identity['child']['birth']:raise ValueError('selected configuration birth mismatch')
    identity['configured_sites']=config['sites']+config['wire_sites']
    identity['required_identity']=selected_required_identity(proc,maps,identity['configured_sites'],deadline)
    phase('required-proof-read',required_identity=identity['required_identity'])
    revalidate('post-required-identity')
    phase('required-identity',identity=identity)
    config['selected_identity']=identity;phase('configuration-complete',distinct_images=len(cache),bytes_read=total)
    return dict(**joined,pid=int(proc.name),birth=identity['child']['birth'],identity=identity),config


def selection_worker(out, target, deadline):
    def phase(kind,**fields):
        now=time.monotonic()
        with (target/'phases.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(phase=kind,monotonic=now,remaining=deadline-now,**fields))+'\n');stream.flush()
    phase.directory=target
    refusals={};count=0;joined=None;last_candidates=None
    while time.monotonic()<deadline:
        try:
            rows=[json.loads(l) for l in selection_read(out/'events.jsonl',4*1024*1024,deadline).decode().splitlines() if l.endswith('}')]
            helper=out.parent/'bootstrap-helper/events.jsonl'
            helpers=[json.loads(l) for l in selection_read(helper,4*1024*1024,deadline).decode().splitlines() if l.endswith('}')]
            joined=selected_child_request(rows,helpers)
            if joined:
                if last_candidates is None:phase('request',request_sha256=hashlib.sha256(json.dumps(joined,sort_keys=True).encode()).hexdigest(),joined=joined)
                # Current parent/guest/namespace evidence is sufficient; old log pairs are only hints.
                candidates=[]
                for index,proc in enumerate(Path('/proc').iterdir()):
                    if index>=4096:raise ValueError('selected current process census cap')
                    if not proc.name.isdigit():continue
                    try:selected_candidate(proc,joined,deadline)
                    except (OSError,ValueError,KeyError,StopIteration):continue
                    candidates.append(proc)
                pids=[int(p.name) for p in candidates]
                if pids!=last_candidates:phase('current-candidates',pids=pids,origin='current-proc',log_bytes=0)
                last_candidates=pids
                if len(candidates)>1:raise ValueError('selected current child ambiguous')
                for proc in candidates:
                    count+=1
                    if count>32:raise ValueError('selected authentication attempt cap')
                    phase('candidate-start',pid=int(proc.name),origin='current-proc')
                    try:
                        if os.environ.get('XSIM_STOPPED_AUTH')=='1':
                            cheap=selected_candidate(proc,joined,deadline)
                            phase('pre-attach-maps',maps=selection_read(proc/'maps',1024*1024,deadline).decode(),
                                  scope='live unverified buffer; observation permission only')
                            if selected_candidate(proc,joined,deadline)!=cheap:raise ValueError('selected cheap lifetime changed')
                            # Observation permission only; no image/configuration claim.
                            (target/'worker-result.json').write_text(json.dumps(dict(selection=None,cheap=cheap))+'\n')
                            phase('observation-permitted',identity=cheap);return
                        selection,config=authenticate_selected(proc,joined,deadline,phase)
                        selection_remaining(deadline)
                        (target/'worker-result.json').write_text(json.dumps(dict(selection=selection,config=config))+'\n')
                        phase('selection-complete');return
                    except (OSError,ValueError,KeyError,StopIteration) as error:
                        phase('candidate-refused',pid=int(proc.name),predicate=str(error))
                        raise
            time.sleep(min(.05,selection_remaining(deadline)))
        except (OSError,ValueError,KeyError,StopIteration) as error:
            reason=str(error);refusals[reason]=refusals.get(reason,0)+1
            if joined:
                phase('selection-refused',predicate=reason);break
    phase('worker-finished',refusals=refusals)


def bounded_selection(out, target, deadline, worker=selection_worker):
    import multiprocessing
    started=time.monotonic();process=multiprocessing.get_context('fork').Process(target=worker,args=(out,target,deadline))
    process.start()
    try:
        process.join(max(0,deadline-time.monotonic()))
    finally:
        cancelled=process.is_alive()
        if cancelled:process.kill()
        process.join(1)
        if process.is_alive():raise RuntimeError('selection worker could not be reaped')
    result=target/'worker-result.json'
    accepted=not cancelled and process.exitcode==0 and time.monotonic()<deadline and result.exists()
    (target/'coverage.json').write_text(json.dumps(dict(start=started,end=time.monotonic(),deadline=deadline,elapsed=time.monotonic()-started,selection_missing=not accepted,worker_pid=process.pid,worker_exit=process.exitcode,cancelled=cancelled,reaped=True))+'\n')
    return json.loads(result.read_text()) if accepted else dict(selection=None)


def selected_thread_census(identity, tracer, deadline, stopped=False):
    """Read every current task twice; no missing/running/foreign traced task passes."""
    proc=Path('/proc',str(identity['child']['pid']))
    current=selected_candidate(proc,identity['joined'],deadline,tracer)
    if current!={k:identity[k] for k in ('child','parent','joined')}:
        raise ValueError('selected lifetime changed')
    tasks=sorted((proc/'task').iterdir(),key=lambda p:int(p.name))
    if not tasks or len(tasks)>4096:raise ValueError('selected task census cap or empty')
    records=[]
    for task in tasks:
        raw=selection_read(task/'stat',8192,deadline).decode()
        fields=raw[raw.rindex(')')+2:].split()
        status=selection_read(task/'status',65536,deadline).decode()
        values={l.split(':')[0]:l.split(':',1)[1].strip() for l in status.splitlines() if ':' in l}
        record=dict(tid=int(task.name),birth=fields[19],state=fields[0],tracer=int(values['TracerPid']))
        records.append(record)
        if record['tracer']!=tracer:raise ValueError('selected task tracer mismatch')
        if fields[0] in ('Z','X','x'):raise ValueError('selected task dead')
        if stopped and fields[0]!='t':raise ValueError('selected task not ptrace stopped')
        if tracer==0 and fields[0] in ('t','T'):raise ValueError('selected task not resumed')
    if [p.name for p in tasks]!=[p.name for p in sorted((proc/'task').iterdir(),key=lambda p:int(p.name))]:
        raise ValueError('selected task census changed')
    if selected_candidate(proc,identity['joined'],deadline,tracer)!=current:
        raise ValueError('selected lifetime changed during task census')
    return dict(identity=current,tasks=records)


def stopped_authentication_config(initial):
    """Executed by the sole GDB before run() installs any hooks."""
    import gdb
    from tools.observe_filesystem_identity_receiver import publish_json_once
    target=Path(initial['directory']);identity=initial['cheap']
    deadline=initial['authentication_deadline'];proc=Path('/proc',str(identity['child']['pid']))
    def phase(kind,**fields):
        now=time.monotonic()
        with (target/'phases.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(phase=kind,monotonic=now,remaining=deadline-now,**fields))+'\n');stream.flush()
    phase.directory=target
    def held():
        if gdb.selected_inferior().pid!=int(proc.name):raise ValueError('selected inferior mismatch')
        census=selected_thread_census(identity,os.getpid(),deadline,stopped=True)
        threads=gdb.selected_inferior().threads()
        if {t.ptid[1] for t in threads}!={t['tid'] for t in census['tasks']} or not all(t.is_stopped() for t in threads):
            raise ValueError('GDB selected thread census mismatch')
        phase('all-threads-stopped',census=census)
    held()
    selection,config=authenticate_selected(proc,identity['joined'],deadline,phase,tracer=os.getpid(),stopped=held)
    held()
    # Same GDB proceeds directly to run(); no detach/reattach gap.
    publish_json_once(target/'selection.json',selection)
    config.update(seconds=selection_remaining(initial['deadline']),
                  selected_join=child_join_reference(selection,target/'selection.json'))
    if initial.get('selected_backend'):config['selected_backend']=initial['selected_backend']
    publish_json_once(target/'config.json',config)
    publish_json_once(target/'authentication-ready.json',dict(tracer=os.getpid(),deadline=deadline))
    return config


def supervise_stopped_authentication(command, identity, target, deadline, authentication_deadline):
    """The direct parent reaps the sole ptracer even if Python is blocked in read()."""
    import signal
    target=Path(target);process=None;reason=None;started=time.monotonic();forced_after_publication=False
    def cancel(signum,frame):raise InterruptedError('stopped supervisor cancelled by signal '+str(signum))
    handlers={s:signal.signal(s,cancel) for s in (signal.SIGTERM,signal.SIGINT)}
    try:
        selected_thread_census(identity,0,deadline)
        with (target/'stdout').open('wb') as stdout,(target/'stderr').open('wb') as stderr:
            process=subprocess.Popen(command,stdout=stdout,stderr=stderr)
            while process.poll() is None:
                bound=deadline if (target/'authentication-ready.json').exists() else min(deadline,authentication_deadline)
                if time.monotonic()>=bound:
                    reason='stopped authentication deadline' if bound==authentication_deadline else 'inherited deadline'
                    break
                time.sleep(min(.01,max(0,bound-time.monotonic())))
    except BaseException as error:
        reason=repr(error)
        raise
    finally:
        # Cleanup cannot itself be cancelled halfway through detach/reap.
        for s in handlers:signal.signal(s,signal.SIG_IGN)
        if process is not None:
            if process.poll() is None:
                forced_after_publication=(target/'authentication-ready.json').exists()
                process.kill()
            process.wait(timeout=1)
            receipt=dict(command=command,exit_code=process.returncode,pid=process.pid,reaped=True,
                         reason=reason,elapsed=time.monotonic()-started,deadline=deadline,
                         authentication_deadline=authentication_deadline)
            receipt['hooks_cleanup_verified']=not forced_after_publication
            # Barrier failure propagates: caller must not restore/handoff on failure.
            try:receipt['detached']=selected_thread_census(identity,0,time.monotonic()+1)
            except BaseException as error:
                receipt['cleanup_error']=repr(error)
                (target/'stopped-supervisor.json').write_text(json.dumps(receipt,indent=2)+'\n')
                for s,handler in handlers.items():signal.signal(s,handler)
                raise
            (target/'stopped-supervisor.json').write_text(json.dumps(receipt,indent=2)+'\n')
        for s,handler in handlers.items():signal.signal(s,handler)
        if forced_after_publication:
            raise RuntimeError('forced ptracer exit after authentication: hook retirement unverified; no handoff')
    return receipt


def observe_returned_child(directory):
    """One inherited deadline includes polling, reads, authentication and configuration."""
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    out=Path(directory);target=out/'returned-child';target.mkdir()
    started=time.monotonic();result=bounded_selection(out,target,started+130)
    if 'cheap' in result:
        from tools.observe_filesystem_identity_receiver import publish_json_once
        deadline=started+130;authentication_deadline=min(deadline,time.monotonic()+5)
        initial=dict(directory=str(target),cheap=result['cheap'],stopped_authentication=True,
                     deadline=deadline,authentication_deadline=authentication_deadline)
        if (out.parent/'selected-backend.json').exists():initial['selected_backend']=str(out.parent/'receiver')
        publish_json_once(target/'stopped-initial.json',initial)
        supervise_stopped_authentication(bootstrap_command(target/'stopped-initial.json',result['cheap']['child']['pid']),
            result['cheap'],target,deadline,authentication_deadline)
        return
    selection=result['selection']
    (target/'selection.json').write_text(json.dumps(selection,indent=2)+'\n')
    if selection is None:return
    config=result['config']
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
