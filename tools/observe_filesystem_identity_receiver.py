"""Bounded read-only server copy-in, queue and copy-out identity observer."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


MESSAGE_IDS = (404, 418, 504, 518, 704, 705, 804, 805)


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
                    call=gdb.Value(reg('rdi')).cast(gdb.lookup_type('DarlingServer::Call::MachMsgOverwrite').pointer())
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
            sites=sites[:3]+[('rpc_entry','DarlingServer::Call::MachMsgOverwrite::processCall()'),('rpc_reply','DarlingServer::Call::MachMsgOverwrite::_sendReply(int)')]
        if c.get('right_history'):
            sites += [('port_alloc','ipc_port_alloc'),('right_copyout','ipc_object_copyout'),('right_copyin','ipc_right_copyin')]
        for kind,name in sites:
            address=int(gdb.parse_and_eval("&'"+name+"'" if '::' in name else '&'+name));emit('site',name=name,address=address,bytes=bytes(inf.read_memory(address,16)).hex());hook=BP('*%d'%address,kind)
            if kind in ('port_alloc','right_copyout','right_copyin'):
                hook.condition='0';right_hooks.append(hook)
        for typ in ['struct ipc_mqueue','struct ipc_pset','struct waitq_link','struct link_table','struct ipc_entry','struct thread']:
            emit('debug_type',name=typ,layout=gdb.execute('ptype /o '+typ,to_string=True))
        emit('scope',message_ids=list(MESSAGE_IDS),queue_filter='authenticated selected destination or membership set, independent of argv',unselected_kmsg_reuse_observed=False)
        emit('identity',stat=stat,maps=(proc/'maps').read_text(),sha256=c['sha256'])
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
        for bp in breaks:
            if bp.is_valid():bp.delete()
        emit('observer_costs',costs=costs,measurement='Python breakpoint callback wall time; excludes GDB trap, scheduling and resume costs')
        if inf.pid:emit('detach',result=gdb.execute('detach',to_string=True))
        stream.close()

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--interrupt':time.sleep(float(sys.argv[3]));os.kill(int(sys.argv[2]),2)
    else:run()
