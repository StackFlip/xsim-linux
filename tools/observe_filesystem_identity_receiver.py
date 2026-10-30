"""Bounded read-only server copy-in, queue and copy-out identity observer."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import struct
import sys
import tempfile
import time
import traceback


MESSAGE_IDS = (404, 418, 504, 518, 704, 705, 804, 805)


def publish_json_once(path, value):
    """Expose complete JSON without replacing an existing publication."""
    path = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                dir=path.parent, prefix='.'+path.name+'.', suffix='.tmp',
                delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(value, stream)
            stream.write('\n')
        os.link(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_published_json(path):
    raw = Path(path).read_bytes()
    try:
        return json.loads(raw), raw
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        error.published_json_path = str(path)
        error.published_json_bytes = raw
        raise


def publication_error_fields(error):
    fields = dict(exception_type=type(error).__name__,
                  exception_traceback=traceback.format_exc())
    raw = getattr(error, 'published_json_bytes', None)
    if raw is not None:
        fields.update(published_json_path=error.published_json_path,
                      failed_json_hex=raw.hex(),
                      failed_json_sha256=hashlib.sha256(raw).hexdigest())
    return fields


def retain_queue_event(route, counts, focus):
    counts[route] = counts.get(route, 0) + 1
    return focus or counts[route] <= 4


def route_matches(queue, selected_queue, tracked):
    return queue in tracked or selected_queue in tracked


def sample_retained_right(schema, name, pid, birth):
    """Read actual server table storage while the original consumer is stopped.

    Double reads detect mutation; a stable read is a sample, not a held IPC lock.
    """
    owner=schema['owner'];process=owner['process'];raw=process['stat']
    if owner['linux_pid']!=pid or raw[raw.rindex(')')+2:].split()[19]!=birth:
        raise ValueError('retained right owner lifetime mismatch')
    server=Path('/proc',str(schema['server_pid']));stat=(server/'stat').read_text()
    if stat[stat.rindex(')')+2:].split()[19]!=schema['server_birth']:
        raise ValueError('retained right server lifetime mismatch')
    if hashlib.sha256((server/'exe').read_bytes()).hexdigest()!=schema['server_sha256']:
        raise ValueError('retained right server image mismatch')
    started=time.time()
    with (server/'mem').open('rb',buffering=0) as memory:
        def read(address,size):
            memory.seek(address);data=memory.read(size)
            if len(data)!=size:raise ValueError('short retained right read')
            return data
        def integer(address,size):return int.from_bytes(read(address,size),'little')
        def sample():
            table=integer(schema['table_pointer'],8);count=integer(schema['table_size'],4);index=name>>8
            if index<0 or index>=count or count>65536:raise ValueError('retained right table bound')
            address=table+index*schema['entry_size'];data=read(address,schema['entry_size'])
            obj=int.from_bytes(data[schema['object_offset']:schema['object_offset']+8],'little')
            bits=int.from_bytes(data[schema['bits_offset']:schema['bits_offset']+4],'little')
            active=integer(obj+schema['active_offset'],4) if obj and bits&0x001f0000 else None
            return dict(table=table,count=count,index=index,address=address,raw=data.hex(),object=obj,bits=bits,
                        generation=bits>>24,name_generation=name&255,right_type=(bits>>16)&31,urefs=bits&65535,
                        object_bits=active,object_active=bool(active&0x80000000) if active is not None else None,
                        generation_matches_name=(bits>>24)==(name&255),
                        selected_send_once_live=(bits>>24)==(name&255) and ((bits>>16)&31)==4
                                               and (bits&65535)>0 and bool(obj) and active is not None
                                               and bool(active&0x80000000))
        first=sample();second=sample()
    if first!=second:raise ValueError('retained right changed during sample')
    return dict(name=name,owner=owner,selection=schema['selection'],sample=first,
                started_unix=started,finished_unix=time.time(),ipc_lock_held=False)


def namespace_pid(status, receiver_status):
    """Translate a procfs-visible PID to the receiver's active PID namespace.

    NSpid lists share the procfs mount's ancestor prefix. Never compare an
    SCM_CREDENTIALS PID directly with the observer's PID.
    """
    def ids(text):
        return [int(v) for v in next(l for l in text.splitlines() if l.startswith('NSpid:')).split()[1:]]
    sender=ids(status);receiver=ids(receiver_status)
    if not receiver or len(sender)<len(receiver):raise ValueError('sender outside receiver PID namespace')
    return sender[len(receiver)-1]


def backend_identity(pid):
    proc=Path('/proc',str(pid));raw=(proc/'stat').read_text()
    return dict(pid=pid,birth=raw[raw.rindex(')')+2:].split()[19],status='\n'.join(l for l in (proc/'status').read_text().splitlines() if l.startswith(('NSpid:','Uid:','Gid:'))),
                namespace=os.readlink(proc/'ns/pid'),exe_sha256=hashlib.sha256((proc/'exe').read_bytes()).hexdigest())


EXACT_SERVER_SHA256 = '71be144d94ad318d0a9167bdf69cdc5b3eb127f19dbf24df2478601fe74459da'


def backend_types(emit, exact=False, names=None, expected_size=264):
    """Acquire actual debug Types before readiness; never substitute offsets."""
    import gdb
    emit('backend_language', language=gdb.execute('show language',to_string=True))
    gdb.execute('set language c++',to_string=True)
    names=names or ['DarlingServer::Call','DarlingServer::Call::MachMsgOverwrite','DarlingServer::Message','DarlingServer::Thread']
    types={}
    for name in names:
        expression="ptype /o '"+name+"'"
        emit('backend_type_attempt',name=name,expression=expression)
        typ=gdb.lookup_type(name)
        types[name]=typ
        emit('backend_debug_type',name=name,size=typ.sizeof,layout=gdb.execute(expression,to_string=True),
             fields=[dict(name=f.name,offset=f.bitpos//8,size=f.type.sizeof,base=f.is_base_class) for f in typ.fields() if hasattr(f,'bitpos')])
    call_type=types['DarlingServer::Call::MachMsgOverwrite']
    # Address formation uses actual Type objects, without reading an inferior.
    value=gdb.Value(4096).cast(call_type.pointer())
    paths={}
    for field in ['_header','_body','_thread']:
        paths[field]=int(value[field].address)-4096
    paths['_thread._M_ptr']=int(value['_thread']['_M_ptr'].address)-4096
    thread=gdb.Value(8192).cast(gdb.lookup_type('DarlingServer::Thread').pointer())
    paths['Thread._process._M_ptr']=int(thread['_process']['_M_ptr'].address)-8192
    emit('backend_type_addresses',paths=paths)
    if exact:
        def offset(typ,name):return next(f.bitpos//8 for f in typ.fields() if f.name==name)
        base=types['DarlingServer::Call'];message=types['DarlingServer::Message']
        body=next(f.type for f in call_type.fields() if f.name=='_body')
        bases=[(f.bitpos//8,f.type.sizeof) for f in call_type.fields() if f.is_base_class]
        actual=(base.sizeof,call_type.sizeof,message.sizeof,offset(message,'_header'),bases,body.sizeof,
                [f.bitpos//8 for f in body.fields()],paths)
        expected=(208,expected_size,256,0,[(0,208),(208,16)],40,[0,8,12,16,20,24,28,32],
                  {'_header':192,'_body':224,'_thread':8,'_thread._M_ptr':8,'Thread._process._M_ptr':40})
        if actual!=expected:raise ValueError('selected backend actual layout mismatch: '+repr(actual))
    return types


def install_selected_backend(c, emit, breaks, failures):
    """Observe typed receive storage, explicit Message moves and Call ownership."""
    import gdb
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from tools.observe_filesystem_identity_bootstrap import wire_message
    inf=gdb.selected_inferior();out=Path(c['directory']);server=backend_identity(inf.pid)
    spec=json.loads((out.parent/'selected-backend.json').read_text())
    if server['exe_sha256']!=spec['server_sha256']:raise ValueError('selected backend image mismatch')
    types=backend_types(emit,exact=server['exe_sha256']==EXACT_SERVER_SHA256)
    call_type=types['DarlingServer::Call::MachMsgOverwrite']
    def reg(n):return int(gdb.parse_and_eval('$'+n))
    def memory(a,n):return bytes(inf.read_memory(a,n))
    def word(a):return int.from_bytes(memory(a,8),'little')
    def symbol(n):
        if n.startswith('_Z'):
            # GDB aliases destructors by source name, sometimes resolving D2 to
            # the deleting D0. Use the exact ELF symbol for lifetime retirement.
            rows=subprocess.check_output(['nm',str(Path('/proc',str(inf.pid),'exe'))],text=True).splitlines()
            value=int(next(l.split()[0] for l in rows if l.split()[-1]==n),16)
            image=Path('/proc',str(inf.pid),'exe').read_bytes()
            if int.from_bytes(image[16:18],'little')==3:
                maps=Path('/proc',str(inf.pid),'maps').read_text().splitlines()
                value+=int(next(l.split()[0].split('-')[0] for l in maps if l.split()[2]=='00000000' and len(l.split())>5 and l.split()[-1]==os.readlink('/proc/%d/exe'%inf.pid)),16)
            return value
        return int(gdb.parse_and_eval("&'"+n+"'"))
    def verify(a):
        row=next(l.split(maxsplit=5) for l in Path('/proc',str(inf.pid),'maps').read_text().splitlines()
                 if int(l.split()[0].split('-')[0],16)<=a<int(l.split()[0].split('-')[1],16))
        backing=Path('/proc',str(inf.pid),'root')/row[5].lstrip('/')
        offset=a-int(row[0].split('-')[0],16)+int(row[2],16)
        with backing.open('rb') as f:f.seek(offset);expected=f.read(16)
        actual=memory(a,16)
        if actual!=expected:raise ValueError('selected backend site bytes mismatch')
        return dict(address=a,offset=offset,bytes=actual.hex(),image_sha256=hashlib.sha256(backing.read_bytes()).hexdigest())
    boundary_path=out/'pre-send.json';active={};serial=0;pending={};count=0;boundary_digest=None
    messages={};handoffs={};message_serial=0
    message_type=types['DarlingServer::Message']
    def message(address):return gdb.Value(address).cast(message_type.pointer())
    def owner():
        sym=gdb.lookup_static_symbol('currentThreadVar') or gdb.lookup_global_symbol('DarlingServer::currentThreadVar')
        if sym is None:raise ValueError('actual TLS owner symbol absent')
        tls=sym.value()
        thread=tls['_M_ptr']
        if not int(thread):return None
        interrupted=bool(thread['_interruptedForSignal'])
        call=thread['_activeCall']['_M_ptr']
        if interrupted:
            impl=thread['_interrupts']['c']['_M_impl'];finish=impl['_M_finish']
            cursor=finish['_M_cur']
            if int(cursor)==int(finish['_M_first']):
                node=finish['_M_node']-1;cursor=node.dereference()+int(finish['_M_last']-finish['_M_first'])
            call=(cursor-1).dereference()['interruptedCall']['_M_ptr']
        return dict(thread=int(thread),call=int(call),interrupted=interrupted,tls_address=int(tls.address))
    retired=[]
    def summary():
        emit('backend_selected_summary',pending=[dict(call=a,**life) for a,life in active.items() if life.get('selected')],retired=retired,transaction_join=False,missing_fact='client delivery/consumption and deferred805 are not established by Call results or reply entry')
    def boundary():
        nonlocal boundary_digest
        if not boundary_path.exists():return None
        b,raw=read_published_json(boundary_path);current=backend_identity(b['client']['pid'])
        if current!=b['client']:raise ValueError('selected client identity changed')
        if b['server']!=server:raise ValueError('selected server identity changed')
        boundary_digest=hashlib.sha256(raw).hexdigest()
        return b
    class Hook(gdb.Breakpoint):
        def __init__(self,a,kind,context=None):
            super().__init__('*%d'%a,internal=True);self.kind=kind;self.context=context;breaks.append(self)
        def stop(self):
            nonlocal serial,count,message_serial
            try:
                key=tuple(gdb.selected_thread().ptid);rsp=reg('rsp');kind=self.kind
                b=boundary()
                if kind=='move_return':
                    tid,expected_rsp,source,destination,life,control,data=self.context
                    if key!=tid or rsp!=expected_rsp:return False
                    dst=message(destination);src=message(source)
                    if int(dst['_controlHeader'])!=control or int(src['_controlHeader'])!=0 or int(dst['_buffer']['_M_impl']['_M_start'])!=data:
                        raise ValueError('Message move ownership transfer mismatch')
                    if messages.get(source)!=life:raise ValueError('Message source lifetime changed')
                    del messages[source];messages[destination]=life
                    emit('backend_message_move',source=source,destination=destination,lifetime=life,source_control_after=0,control=control,data=data,transaction_join=False)
                    self.enabled=False;return False
                if kind=='message_cleanup':
                    messages.pop(reg('rdi'),None);return False
                if kind=='move':
                    destination,source=reg('rdi'),reg('rsi');life=messages.get(source)
                    if life:
                        src=message(source)
                        Hook(word(rsp),'move_return',(key,rsp+8,source,destination,life,int(src['_controlHeader']),int(src['_buffer']['_M_impl']['_M_start'])))
                    return False
                if kind=='handoff':
                    address,source,header=reg('rdi'),reg('rcx'),reg('rdx');life=messages.get(source)
                    if life:
                        msg=message(source);data=int(msg['_buffer']['_M_impl']['_M_start'])
                        if data!=header:raise ValueError('Message header argument is not owned vector storage')
                        handoffs[address]=dict(message=source,message_lifetime=life,header=header,body_hex=memory(header+16,40).hex())
                        emit('backend_message_handoff',call=address,**handoffs[address],transaction_join=False)
                    return False
                if kind=='receive_entry':
                    pending[key]=(reg('rsi'),reg('rdx'),reg('rdi'))
                    return False
                if kind=='receive_return':
                    item=pending.pop(key,None);result=reg('rax')&0xffffffff
                    if result>>31:result-=1<<32
                    if not item or not b or result<=0:return False
                    address,capacity,fd=item
                    if result>capacity or capacity>16:raise ValueError('selected ingress batch bound')
                    for i in range(result):
                        extent=int.from_bytes(memory(address+64*i+56,4),'little')
                        frame=wire_message(memory,address+64*i,extent)
                        raw=b''.join(bytes.fromhex(v['hex']) for v in frame['iovecs'])
                        control=bytes.fromhex(frame['control_hex']);credentials=[];off=0
                        while off+16<=len(control):
                            length,level,typ=struct.unpack_from('<Qii',control,off)
                            if length<16 or off+length>len(control):raise ValueError('selected ingress cmsg bound')
                            if level==1 and typ==2 and length==28:credentials.append(struct.unpack_from('<iii',control,off+16))
                            off+=(length+7)&~7
                        expected=namespace_pid(b['client']['status'],server['status'])
                        matched=len(credentials)==1 and credentials[0][0]==expected
                        if matched:
                            # The indexed typed array is the actual receive storage. The
                            # returned iovec/control must designate that object's members.
                            array=gdb.selected_frame().read_var('messages')
                            msg=array['_M_elems'][i]
                            if int(msg['_dataDescriptor'].address)!=int.from_bytes(memory(address+64*i+16,8),'little') or int(msg['_controlHeader'])!=int.from_bytes(memory(address+64*i+32,8),'little'):
                                raise ValueError('receive array ownership mismatch')
                            message_serial+=1
                            messages[int(msg.address)]=dict(serial=message_serial,boundary_sha256=boundary_digest,credentials=credentials)
                        if not matched:continue
                        emit('backend_ingress_raw',message=int(msg.address) if matched else None,message_lifetime=messages.get(int(msg.address)) if matched else None,frame=frame,payload_hex=raw.hex(),header=list(struct.unpack('<4I',raw[:16])) if len(raw)>=16 else None,
                             credentials=credentials,expected_namespace_pid=expected,credential_pid_matches=len(credentials)==1 and credentials[0][0]==expected,
                             fd=fd,fd_target=os.readlink('/proc/%d/fd/%d'%(inf.pid,fd)),boundary_sha256=boundary_digest,transaction_join=False)
                    return False
                if kind=='construct':
                    address=reg('rdi');serial+=1
                    if address in active:raise ValueError('overlapping Call construction')
                    active[address]=dict(lifetime=serial,boundary_present=b is not None,handoff=handoffs.pop(address,None))
                    return False
                if kind=='destroy':
                    life=active.pop(reg('rdi'),None)
                    if life and life.get('selected'):
                        retired.append(dict(call=reg('rdi'),**life));emit('backend_destroy_raw',call=reg('rdi'),lifetime=life,transaction_join=False)
                    return False
                if not b:return False
                if kind=='dtape_return':
                    tid,expected_rsp,entry,life=self.context
                    if key!=tid or rsp!=expected_rsp:return False
                    ownership=owner()
                    current=active.get(ownership['call']) if ownership else None
                    if not current or current['lifetime']!=life['lifetime']:return False
                    value=reg('rax')&0xffffffff
                    emit('backend_dtape_return_raw',lifetime=life,owner=ownership,entry=entry,result=value-(1<<32) if value>>31 else value,transaction_join=False)
                    self.enabled=False
                    return False
                if kind in ('process','reply'):
                    address=reg('rdi');call=gdb.Value(address).cast(call_type.pointer())
                    header=call['_header'];guest=b['guest']
                    if int(header['pid'])!=guest or int(header['tid'])!=guest:return False
                    thread=call['_thread']['_M_ptr'];process=thread['_process']['_M_ptr']
                    expected=namespace_pid(b['client']['status'],server['status'])
                    life=active.get(address)
                    if not life or not life.get('handoff'):return False
                    if kind=='process' and memory(int(call['_body'].address),40).hex()!=life['handoff']['body_hex']:raise ValueError('Call body differs from owned Message')
                    if int(process['_pid'])!=expected:raise ValueError('Call process differs from Message credentials')
                    life['selected']=True
                    if kind=='reply':life['reply_entry_result']=reg('rsi')&0xffffffff
                    emit('backend_'+kind+'_raw',call=address,lifetime=life,header=str(header),body=str(call['_body']),
                         process_pid=int(process['_pid']),expected_namespace_pid=expected,guest_pid=int(process['_nspid']),guest_tid=int(thread['_nstid']),
                         result=reg('rsi')&0xffffffff if kind=='reply' else None,transaction_join=False,
                         missing_fact='reply delivery and client consumption remain separately unproved')
                elif kind in ('dtape','syscall_return'):
                    ownership=owner()
                    life=active.get(ownership['call']) if ownership else None
                    if not life or not life.get('selected'):return False
                    registers={n:reg(n) for n in ['rdi','rsi','rdx','rcx','r8','r9','rsp']}
                    if kind=='dtape':Hook(word(rsp),'dtape_return',(key,rsp+8,registers,dict(life)))
                    value=reg('rdi')&0xffffffff
                    if kind=='syscall_return':life['own_result']=value-(1<<32) if value>>31 else value
                    emit('backend_'+kind+'_raw',owner=ownership,lifetime=life,registers=registers,
                         result=(value-(1<<32) if value>>31 else value) if kind=='syscall_return' else None,transaction_join=False)
                count+=1
                if count>=2000:raise ValueError('selected backend event ceiling')
                return False
            except Exception as error:
                failures.append(str(error));emit('backend_error',error=str(error),**publication_error_fields(error));return True
    queue=symbol('DarlingServer::MessageQueue::receiveMany(int)')
    instructions=gdb.selected_frame().architecture().disassemble(queue,queue+1500)
    calls=[v for v in instructions if 'call' in v['asm'] and 'recvmmsg' in v['asm']]
    if len(calls)!=1:raise ValueError('selected recvmmsg site ambiguous')
    call=calls[0];sites=[('receive_entry',call['addr']),('receive_return',call['addr']+call['length'])]
    names=[('message_cleanup','DarlingServer::Message::_cleanupSelf()'),('move','DarlingServer::Message::_initWithOther(DarlingServer::Message&&)'),
           ('handoff','DarlingServer::Call::MachMsgOverwrite::MachMsgOverwrite(std::shared_ptr<DarlingServer::Thread>, dserver_rpc_call_mach_msg_overwrite*, DarlingServer::Message&&)'),
           ('construct','_ZN13DarlingServer4CallC2ESt10shared_ptrINS_6ThreadEENS_7AddressEP19dserver_rpc_callhdr'),
           ('destroy','_ZN13DarlingServer4CallD2Ev'),('process','DarlingServer::Call::MachMsgOverwrite::processCall()'),
           ('reply','DarlingServer::Call::MachMsgOverwrite::_sendReply(int)'),('dtape','dtape_mach_msg_overwrite'),
           ('syscall_return','DarlingServer::Thread::syscallReturn(int)')]
    sites.extend((kind,symbol(name)) for kind,name in names)
    pins=[]
    for kind,a in sites:
        pin=dict(kind=kind,**verify(a));pins.append(pin);emit('backend_site',site=pin)
    # Authenticate every byte before planting any software breakpoint.
    for kind,a in sites:Hook(a,kind)
    receipt=dict(server=server,sites=pins,ready=True,transaction_join=False,missing_fact='reply delivery and client consumption remain separately unproved')
    publish_json_once(out/'backend-ready.json',receipt)
    emit('backend_ready',**receipt)
    return summary


def run():
    import gdb
    c=json.loads(os.environ['XSIM_RECEIVER_CONFIG']);out=Path(c['directory'])
    inf=gdb.selected_inferior();proc=Path('/proc',str(inf.pid))
    stat=(proc/'stat').read_text()
    if stat[stat.rindex(')')+2:].split()[19]!=c['starttime']:raise ValueError('server birth changed')
    if hashlib.sha256((proc/'exe').read_bytes()).hexdigest()!=c['sha256']:raise ValueError('server image changed')
    stream=(out/'events.jsonl').open('x');breaks=[];pending={};failures=[];timer=None;events=0;costs={};tracked=set();zero_receives={};copyin_ordinal=0;focus=False;rpc_spaces=set();right_hooks=[]
    def emit(kind,**fields):
        nonlocal events
        events+=1
        stream.write(json.dumps(dict(kind=kind,unix=time.time(),thread=list(gdb.selected_thread().ptid) if gdb.selected_thread() else None,**fields))+'\n');stream.flush()
    call_type=None;backend_summary=None
    def ptr(a,t):return gdb.Value(a).cast(gdb.lookup_type('struct '+t).pointer())
    def reg(n):return int(gdb.parse_and_eval('$'+n))
    def task(space):
        t=space['is_task'];audit=[int(t['audit_token']['val'][i]) for i in range(8)]
        offset=int(gdb.Value(0).cast(gdb.lookup_type('dtape_task_t').pointer())['xnu_task'].address)
        dt=gdb.Value(int(t)-offset).cast(gdb.lookup_type('dtape_task_t').pointer())
        process=dt['context'].cast(gdb.lookup_type('DarlingServer::Process').pointer())
        if int(process['_dtapeTask'])!=int(dt) or int(process['_nspid'])!=audit[5]:raise ValueError('task/process identity mismatch')
        pid=int(process['_pid']);p=Path('/proc',str(pid))
        try:identity=dict(stat=(p/'stat').read_text(),status=(p/'status').read_text(),pid_namespace=os.readlink(p/'ns/pid'),exe=os.readlink(p/'exe'),exe_sha256=hashlib.sha256((p/'exe').read_bytes()).hexdigest(),cmdline=(p/'cmdline').read_bytes().hex(),maps=(p/'maps').read_text())
        except OSError as e:identity=dict(error=str(e))
        return dict(space=int(space),task=int(t),audit=audit,linux_pid=pid,server_process=int(process),dtape_task=int(dt),process=identity)
    def entry(space,name):
        index=name>>8
        if index>=int(space['is_table_size']):return dict(name=name,index=index,error='outside table')
        e=space['is_table'][index]
        return dict(name=name,index=index,object=int(e['ie_object']),bits=int(e['ie_bits']),generation=int(e['ie_bits'])>>24,name_generation=name&255,right_type=(int(e['ie_bits'])>>16)&31,raw=str(e))
    def membership(queue):
        q=ptr(queue,'ipc_mqueue');root=int(q['data']['port']['waitq']['waitq_set_id'])
        nodes=[];todo=[root] if root else [];seen=set()
        while todo:
            ident=todo.pop()
            if ident in seen or len(nodes)>=64:raise ValueError('membership tree bound/cycle')
            seen.add(ident);table=gdb.parse_and_eval('g_wqlinktable')
            index=ident&((1<<18)-1)
            if index>=int(table['nelem']):raise ValueError('membership index outside table')
            offset=index*int(table['elem_sz'])
            address=int(table['table'][offset>>int(table['slab_shift'])])+(offset&int(table['slab_msk']))
            link=ptr(address,'waitq_link');actual=int(link['wqte']['lt_id']['id']);bits=int(link['wqte']['lt_bits'])
            row=dict(id=ident,address=address,actual_id=actual,bits=bits,raw=str(link.dereference()))
            nodes.append(row)
            if actual!=ident or not bits&(1<<31):row['stale']=True;continue
            kind=(bits>>29)&3
            if kind==1:
                wqs=link['wql_wqs']['wql_set'];row.update(set=int(wqs),set_id=int(wqs['wqset_id']))
            elif kind==2:todo.extend(int(link['wql_link'][n]) for n in ['left_setid','right_setid'] if int(link['wql_link'][n]))
        return dict(queue=queue,root=root,nodes=nodes,raw=str(q.dereference()))
    def owner_sets(space):
        rows=[]
        if int(space['is_table_size'])>65536:raise ValueError('right table bound')
        for i in range(int(space['is_table_size'])):
            e=space['is_table'][i];bits=int(e['ie_bits'])
            if ((bits>>16)&31)==8:
                name=(i<<8)|(bits>>24);ps=ptr(int(e['ie_object']),'ipc_pset')
                rows.append(dict(right=entry(space,name),queue=int(ps['ips_messages'].address),raw=str(ps.dereference())))
        return rows
    def receive_state(thread):
        return dict(thread=int(thread),task=task(thread['task']['itk_space']),saved=str(thread['saved']['receive']))
    class BP(gdb.Breakpoint):
        def __init__(self,site,kind,context=None):
            super().__init__(site,internal=True);self.kind=kind;self.context=context;breaks.append(self)
        def stop(self):
            started=time.monotonic()
            try:return self.capture()
            finally:
                row=costs.setdefault(self.kind,dict(stops=0,callback_seconds=0.0,max_callback_seconds=0.0))
                elapsed=time.monotonic()-started;row["stops"]+=1;row["callback_seconds"]+=elapsed;row["max_callback_seconds"]=max(row["max_callback_seconds"],elapsed)
        def capture(self):
            nonlocal focus, copyin_ordinal
            try:
                key=tuple(gdb.selected_thread().ptid)
                if self.kind.startswith('rpc_'):
                    call=gdb.Value(reg('rdi')).cast(call_type.pointer())
                    thread=call['_thread']['_M_ptr'];process=thread['_process']['_M_ptr'];pid=int(process['_pid'])
                    proc=Path('/proc',str(pid));argv=(proc/'cmdline').read_bytes().split(b'\0')[0]
                    if argv!=b'launchd_sim_trampoline_tank' and not argv.endswith(b'/sbin/launchd_sim') and not argv.endswith(c.get('rpc_suffix','/not-selected').encode()):return False
                    raw=(proc/'stat').read_text()
                    space=process['_dtapeTask']['xnu_task']['itk_space']
                    if c.get('right_history') and int(space) not in rpc_spaces:
                        rpc_spaces.add(int(space))
                        condition=' || '.join('$rdi == %d'%value for value in sorted(rpc_spaces))
                        for hook in right_hooks:hook.condition=condition
                        emit('right_hook_scope',spaces=sorted(rpc_spaces),condition=condition)
                    body=call['_body'];name=int(body['rcv_name'])
                    extra={}
                    if c.get('right_history'):
                        extra['receive_space']=int(space)
                        extra['receive_right']=entry(space,name)
                        e=extra['receive_right']
                        if e.get('object') and e.get('right_type',0)&2:
                            port=ptr(e['object'],'ipc_port')
                            extra['receive_queue']=membership(int(port['ip_messages'].address))
                        if self.kind=='rpc_reply' and reg('rsi')==0 and int(body['rcv_size']):
                            address=int(body['rcv_msg']) or int(body['msg'])
                            try:
                                with (proc/'mem').open('rb',buffering=0) as memory:
                                    memory.seek(address);extra['received_mach_bytes']=memory.read(min(int(body['rcv_size']),512)).hex()
                            except OSError as error:extra['received_read_error']=str(error)
                    emit(self.kind,call=int(call),header=str(call['_header']),body=str(body),body_bytes=bytes(inf.read_memory(int(body.address),body.type.sizeof)).hex(),pid=pid,birth=raw[raw.rindex(')')+2:].split()[19],guest_pid=int(process['_nspid']),guest_tid=int(thread['_nstid']),server_thread=int(thread),pid_namespace=os.readlink(proc/'ns/pid'),cmdline=argv.decode(errors='replace'),result=reg('rsi') if self.kind=='rpc_reply' else None,**extra)
                    return False
                if self.kind in ('port_alloc','right_copyout','right_copyin'):
                    space=ptr(reg('rdi'),'ipc_space')
                    if not int(space['is_task']):return False
                    t=space['is_task']
                    offset=int(gdb.Value(0).cast(gdb.lookup_type('dtape_task_t').pointer())['xnu_task'].address)
                    dt=gdb.Value(int(t)-offset).cast(gdb.lookup_type('dtape_task_t').pointer())
                    process=dt['context'].cast(gdb.lookup_type('DarlingServer::Process').pointer())
                    pid=int(process['_pid'])
                    try:argv=Path('/proc',str(pid),'cmdline').read_bytes().split(b'\0')[0]
                    except OSError:return False
                    if argv!=b'launchd_sim_trampoline_tank' and not argv.endswith(b'/sbin/launchd_sim') and not argv.endswith(c.get('rpc_suffix','/not-selected').encode()):return False
                    record=dict(task=task(space),args={n:reg(n) for n in ['rdi','rsi','rdx','rcx','r8','r9']},backtrace=gdb.execute('bt 12',to_string=True))
                    if self.kind=='right_copyin':record['right']=entry(space,reg('rsi'))
                    if self.kind=='right_copyout':record['name_pointer']=int.from_bytes(bytes(inf.read_memory(reg('rsp')+8,8)),'little')
                    emit(self.kind,entry=record)
                    ret=int.from_bytes(bytes(inf.read_memory(reg('rsp'),8)),'little')
                    BP('*%d'%ret,self.kind+'_return',(key,reg('rsp')+8,record))
                    return False
                if self.context:
                    k,rsp,record=self.context
                    if key!=k or reg('rsp')!=rsp:return False
                    extra={}
                    if self.kind in ('port_alloc_return','right_copyout_return','right_copyin_return') and reg('rax')==0:
                        space=ptr(record['args']['rdi'],'ipc_space')
                        if self.kind=='port_alloc_return':
                            name=int.from_bytes(bytes(inf.read_memory(record['args']['rdx'],4)),'little')
                            extra['right_after']=entry(space,name)
                        elif self.kind=='right_copyin_return':
                            extra['right_after']=entry(space,record['args']['rsi'])
                        else:
                            # Seventh SysV argument is the output name pointer on stack.
                            name=int.from_bytes(bytes(inf.read_memory(record['name_pointer'],4)),'little')
                            extra['right_after']=entry(space,name)
                    if self.kind in ('receive_return','select_return'):
                        extra['state_after']=receive_state(ptr(record['state']['thread'],'thread'))
                        if self.kind=='select_return':extra['queue_after']=membership(record['queue'])
                    if self.kind in ('add_return','remove_return'):
                        extra['membership_after']=membership(record['queue'])
                    if self.kind=='send_return':
                        port=ptr(record['port'],'ipc_port');extra['queue_after']=str(port['ip_messages']);extra['membership_after']=membership(int(port['ip_messages'].address))
                    if self.kind=='copyout_return' and record['id']==705 and reg('rax')==0 and c.get('retained_schema'):
                        space=ptr(record['task']['space'],'ipc_space')
                        def offset(typ,field):return int(gdb.Value(0).cast(gdb.lookup_type('struct '+typ).pointer())[field].address)
                        header=ptr(record['kmsg'],'ipc_kmsg')['ikm_header']
                        body_size=record['size']-header.dereference().type.sizeof
                        if body_size<0:raise ValueError('selected705 body extent')
                        body_hex=bytes(inf.read_memory(int(header)+header.dereference().type.sizeof,body_size)).hex() if body_size else ''
                        schema=dict(reply_name=int(header['msgh_remote_port']),body_hex=body_hex,owner=task(space),server_pid=inf.pid,server_birth=c['starttime'],server_sha256=c['sha256'],
                                    selection=record,table_pointer=int(space['is_table'].address),table_size=int(space['is_table_size'].address),
                                    entry_size=gdb.lookup_type('struct ipc_entry').sizeof,object_offset=offset('ipc_entry','ie_object'),
                                    bits_offset=offset('ipc_entry','ie_bits'),active_offset=offset('ipc_object','io_bits'))
                        target=Path(c['retained_schema']);temp=target.with_suffix('.tmp');temp.write_text(json.dumps(schema));temp.replace(target)
                    extra['return_backtrace']=gdb.execute('bt 24',to_string=True)
                    emit(self.kind,result=None if self.kind=='select_return' else reg('rax'),raw_rax=reg('rax'),entry=record,**extra);self.enabled=False;return False
                if self.kind in ('receive','select','add','remove'):
                    if not route_matches(reg('rdi'),reg('rsi') if self.kind=='select' else 0,tracked):return False
                    if self.kind in ('receive','select'):
                        route=(self.kind,reg('rdi'),reg('rsi') if self.kind=='select' else 0)
                        if not retain_queue_event(route,zero_receives,focus):
                            if zero_receives[route]==5:emit('queue_event_suppressed',route=route,retained=4,until_message='next 404 or 705 send')
                            return False
                    record=dict(backtrace=gdb.execute('bt 24',to_string=True),args={n:reg(n) for n in ['rdi','rsi','rdx','rcx','r8','r9']},queue=reg('rdi'),membership=membership(reg('rdi')))
                    if self.kind in ('receive','select'):
                        thread=ptr(reg('r9') if self.kind=='receive' else reg('r8'),'thread')
                        record['state']=receive_state(thread)
                        record['sets']=owner_sets(thread['task']['itk_space'])
                    emit(self.kind,entry=record)
                    ret=int.from_bytes(bytes(inf.read_memory(reg('rsp'),8)),'little')
                    BP('*%d'%ret,self.kind+'_return',(key,reg('rsp')+8,record))
                    if events>=2000:raise RuntimeError('event ceiling')
                    return False
                k=ptr(reg('rsi') if self.kind=='send' else reg('rdi'),'ipc_kmsg');h=k['ikm_header']
                mid=int(h['msgh_id'])
                if mid not in MESSAGE_IDS:return False
                if mid==705:focus=True
                size=int(h['msgh_size'])
                record=dict(kmsg=int(k),id=mid,header=str(h.dereference()),size=size,bytes=bytes(inf.read_memory(int(h),min(max(size,24),4096))).hex())
                if self.kind in ('copyin','copyout'):
                    space=ptr(reg('rsi'),'ipc_space');record['task']=task(space)
                    if self.kind=='copyin':
                        name=int(h['msgh_remote_port']);record['right']=entry(space,name)
                        copyin_ordinal+=1;record['copyin_ordinal']=copyin_ordinal;pending[int(k)]=record
                    else:record['send_join']=pending.get(int(k))
                else:
                    port=h['msgh_remote_port'].cast(gdb.lookup_type('struct ipc_port').pointer())
                    space=port['data']['receiver'];name=int(port['ip_messages']['data']['port']['receiver_name'])
                    record.update(membership=membership(int(port['ip_messages'].address)),sets=owner_sets(space),port=int(port),object=str(port['ip_object']),queue=str(port['ip_messages']),receiver=task(space),receiver_right=entry(space,name),copyin=pending.get(int(k)))
                sender=record.get('copyin',{}).get('task',{}).get('process',{})
                argv0=bytes.fromhex(sender.get('cmdline','')).split(b'\0')[0]
                if self.kind=='send' and argv0.endswith(c.get('helper_suffix','/bootstrap-runtime-launch').encode()):
                    tracked.clear();zero_receives.clear()
                    tracked.add(int(port['ip_messages'].address))
                    tracked.update(node['set'] for node in record['membership']['nodes'] if 'set' in node)
                emit(self.kind,entry=record)
                if True:
                    ret=int.from_bytes(bytes(inf.read_memory(reg('rsp'),8)),'little')
                    BP('*%d'%ret,self.kind+'_return',(key,reg('rsp')+8,record))
                if events>=2000:raise RuntimeError('event ceiling')
            except Exception as e:failures.append(str(e));emit('error',error=str(e));return True
            return False
    for cmd in ['set pagination off','set confirm off','set print thread-events off','handle all nostop noprint pass','handle SIGTRAP stop print nopass','handle SIGSEGV SIGBUS SIGILL stop print pass','handle SIGINT stop print nopass']:gdb.execute(cmd,to_string=True)
    try:
        sites=[('copyin','ipc_kmsg_copyin'),('send','ipc_mqueue_send'),('copyout','ipc_kmsg_copyout'),('receive','ipc_mqueue_receive_on_thread'),('select','ipc_mqueue_select_on_thread'),('add','ipc_mqueue_add'),('remove','ipc_mqueue_remove')]
        if c.get('minimal_rpc'):
            gdb.execute('set language c++',to_string=True)
            call_type=gdb.lookup_type('DarlingServer::Call::MachMsgOverwrite')
            sites=sites[:3]+[('rpc_entry','DarlingServer::Call::MachMsgOverwrite::processCall()'),('rpc_reply','DarlingServer::Call::MachMsgOverwrite::_sendReply(int)')]
        if c.get('right_history'):
            sites += [('port_alloc','ipc_port_alloc'),('right_copyout','ipc_object_copyout'),('right_copyin','ipc_right_copyin')]
        if c.get('backend_only'):sites=[]
        for kind,name in sites:
            address=int(gdb.parse_and_eval("&'"+name+"'" if '::' in name else '&'+name));emit('site',name=name,address=address,bytes=bytes(inf.read_memory(address,16)).hex());hook=BP('*%d'%address,kind)
            if kind in ('port_alloc','right_copyout','right_copyin'):
                hook.condition='0';right_hooks.append(hook)
        for typ in ([] if c.get('backend_only') else ['struct ipc_mqueue','struct ipc_pset','struct waitq_link','struct link_table','struct ipc_entry','struct thread']):
            emit('debug_type',name=typ,layout=gdb.execute('ptype /o '+typ,to_string=True))
        emit('scope',message_ids=list(MESSAGE_IDS),queue_filter='authenticated selected destination or membership set, independent of argv',unselected_kmsg_reuse_observed=False)
        emit('identity',stat=stat,maps=(proc/'maps').read_text(),sha256=c['sha256'])
        if (out.parent/'selected-backend.json').exists():backend_summary=install_selected_backend(c,emit,breaks,failures)
        (out/'armed').touch()
        if c.get('fixture_go'):Path(c['fixture_go']).touch()
        timer=subprocess.Popen(['python3',str(Path(__file__).resolve()),'--interrupt',str(os.getpid()),str(c['seconds'])])
        resume='continue'
        while inf.pid:
            gdb.execute(resume)
            if not inf.pid:break
            sig=int(gdb.parse_and_eval('$_siginfo.si_signo'));emit('signal',signal=sig)
            if failures or sig!=5:break
            resume='signal SIGTRAP'
    except BaseException as e:emit('error',error=repr(e))
    finally:
        if timer:timer.terminate();timer.wait()
        if backend_summary:backend_summary()
        for bp in breaks:
            if bp.is_valid():bp.delete()
        emit('observer_costs',costs=costs,measurement='Python breakpoint callback wall time; excludes GDB trap, scheduling and resume costs')
        if inf.pid:emit('detach',result=gdb.execute('detach',to_string=True))
        stream.close()

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--interrupt':time.sleep(float(sys.argv[3]));os.kill(int(sys.argv[2]),2)
    else:run()
