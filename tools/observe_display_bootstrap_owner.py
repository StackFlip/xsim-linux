"""Read-only queue-boundary evidence with independently retained fields."""
from pathlib import Path


def receive_valid(bits, name, space_bits, table_size, entry_bits, entry_object, port):
    return bool(bits & 0x80000000 and name and not space_bits & 0x40000000
                and 0 < name >> 8 < table_size
                and entry_bits & 0xff000000 == (name & 0xff) << 24
                and entry_bits & 0x20000 and entry_object == port)


def snapshot(kind, first, second, trigger=None, message_ids=None):
    import gdb
    if trigger and not list(Path(trigger).glob('*/authentication.json')):
        return None
    result = dict(kind=kind, first=first, second=second, errors={}, receiver_valid=False)
    def field(name, fn):
        try:
            result[name] = fn()
            return result[name]
        except Exception as error:
            result['errors'][name] = repr(error)
            return None
    def ptr(address, name):
        return gdb.Value(address).cast(gdb.lookup_type(name).pointer())
    try:
        return collect(kind, first, second, result, field, ptr, gdb, message_ids)
    except Exception as error:
        result["errors"]["dependent_read"] = repr(error)
        return result


def transferred_port(raw):
    data=bytes.fromhex(raw)
    if len(data)!=52 or not int.from_bytes(data[:4],'little') & 0x80000000: return None
    if int.from_bytes(data[28:32],'little') not in (518,504): return None
    if int.from_bytes(data[32:36],'little')!=1 or data[46]!=17 or data[47]!=0: return None
    return int.from_bytes(data[36:44],'little')


def transferred_receiver(address, ptr):
    port=ptr(address,'struct ipc_port')
    bits=int(port['ip_object']['io_bits'])
    name=int(port['ip_messages']['data']['port']['receiver_name'])
    row=dict(port=address,bits=bits,name=name,receiver_valid=False)
    if not bits & 0x80000000 or not name: return row
    space=port['data']['receiver']
    sb=int(space['is_bits']);size=int(space['is_table_size'])
    if sb & 0x40000000 or not 0 < name >> 8 < size: return row
    entry=space['is_table'][name >> 8]
    row['receiver_valid']=receive_valid(bits,name,sb,size,int(entry['ie_bits']),int(entry['ie_object']),address)
    if row['receiver_valid']:
        row.update(receiver_task=int(space['is_task']),receiver_audit=str(space['is_task']['audit_token']))
    return row

def collect(kind, first, second, result, field, ptr, gdb, message_ids=None):
    k = field('kmsg_pointer', lambda: ptr(first if kind == 'copyin' else second, 'struct ipc_kmsg'))
    if k is None: return result
    # GDB values are not JSON data. Keep the numeric address in the receipt.
    result['kmsg_pointer'] = first if kind == 'copyin' else second
    h = field('header_address', lambda: int(k['ikm_header']))
    if h is None: return result
    header = k['ikm_header']
    mid = field('message_id', lambda: int(header['msgh_id']))
    if mid is None: return result
    if mid not in (message_ids if message_ids is not None else (0x400000cf, 0x20000000)): return None
    field('header', lambda: str(header.dereference()))
    field('header_bytes', lambda: bytes(gdb.selected_inferior().read_memory(h, min(int(header['msgh_size']),4096))).hex())
    if kind == 'copyin':
        space = ptr(second, 'struct ipc_space')
        field('sender_audit', lambda: str(space['is_task']['audit_token']))
        field('name', lambda: int(header['msgh_remote_port']))
        return result
    transferred=transferred_port(result.get('header_bytes',''))
    if transferred:
        field('transferred_receiver',lambda: transferred_receiver(transferred,ptr))
    address = field('port', lambda: int(header['msgh_remote_port']))
    if address is None: return result
    port = ptr(address, 'struct ipc_port')
    bits = field('port_bits', lambda: int(port['ip_object']['io_bits']))
    queue = field('queue', lambda: int(port['ip_messages'].address))
    field('actual_queue_matches', lambda: queue == first)
    field('queue_state', lambda: str(port['ip_messages']))
    field('receiver_union_raw', lambda: int(port['data']['receiver']))
    name = field('receiver_name', lambda: int(port['ip_messages']['data']['port']['receiver_name']))
    if bits is None or not bits & 0x80000000 or not name:
        result['receiver_reason'] = 'inactive, unavailable or unnamed port; union not interpreted'
        return result
    space = port['data']['receiver']
    sb = field('space_bits', lambda: int(space['is_bits']))
    size = field('table_size', lambda: int(space['is_table_size']))
    if sb is None or sb & 0x40000000 or size is None or not 0 < name >> 8 < size:
        result['receiver_reason'] = 'inactive, unavailable or out-of-range receive space'
        return result
    entry = space['is_table'][name >> 8]
    eb = field('entry_bits', lambda: int(entry['ie_bits']))
    eo = field('entry_object', lambda: int(entry['ie_object']))
    if eb is None or eo is None: return result
    result['receiver_valid'] = receive_valid(bits,name,sb,size,eb,eo,address)
    if result['receiver_valid']:
        field('receiver_audit', lambda: str(space['is_task']['audit_token']))
        field('receiver_task', lambda: int(space['is_task']))
    result['scope'] = 'all-stop current table validation; no claim of space lock or consumption'
    return result


def extend(script):
    script = script.replace('def memory(a, n):', 'from tools.observe_display_bootstrap_owner import snapshot, transaction_snapshot, copyout_snapshot, fill_return_snapshot\ndef memory(a, n):')
    script = script.replace('word=word, string=string,', 'fill_return_snapshot=fill_return_snapshot, copyout_snapshot=copyout_snapshot, transaction_snapshot=transaction_snapshot, owner_snapshot=snapshot, word=word, string=string,')
    return script.replace("            if spec.get('remember'): saved[self.role]", "            if spec.get('skip_empty') and values.get('owner') is None: return False\n            if spec.get('remember'): saved[self.role]")


def config(trigger):
    from tools.observe_display_identity_backend import SERVER_SHA
    stages = {kind:dict(vm=address, once=False, skip_empty=True,
              capture=dict(owner='owner_snapshot(%r,rdi,rsi,%r)' % (kind,str(trigger))))
              for kind,address in [('copyin',0x188fa0),('send',0x18d620)]}
    return dict(image='/usr/bin/darlingserver',sha256=SERVER_SHA,text_vm=0,fat_offset=0,
                bootstrap_owner=True,initial=list(stages),stages=stages,max_events=512)


def host_context_config():
    """Retain real host context RPC and subsequent bootstrap lookups."""
    c = config(None)
    for kind, stage in c['stages'].items():
        stage['capture']['owner'] = 'owner_snapshot(%r,rdi,rsi,None,(418,518,404,504))' % kind
    return c


def task_process(task, ptr, gdb):
    """Read the actual enclosing dtape task and its reciprocal Process link."""
    offset = int(gdb.Value(0).cast(gdb.lookup_type('struct dtape_task').pointer())['xnu_task'].address)
    dt = ptr(int(task)-offset, 'struct dtape_task')
    process = ptr(int(dt['context']), 'DarlingServer::Process')
    pid = int(process['_pid'])
    raw = Path('/proc/%d/stat' % pid).read_text()
    return dict(task=int(task), dtape=int(dt), context=int(dt['context']),
        process_pid=pid, process_nspid=int(process['_nspid']),
        saved_pid=int(dt['saved_pid']), reciprocal=int(process['_dtapeTask']) == int(dt),
        birth=raw[raw.rindex(')')+2:].split()[19],
        pid_namespace=Path('/proc/%d/ns/pid' % pid).readlink().as_posix(),
        audit=[int(task['audit_token']['val'][i]) for i in range(8)])


_transaction = None


def call_context(gdb):
    """Read TLS and owned smart pointers; never call inferior accessors."""
    thread = gdb.parse_and_eval('currentThreadVar')['_M_ptr']
    call = thread['_activeCall']['_M_ptr']
    typed = call.cast(gdb.lookup_type('DarlingServer::Call::MachMsgOverwrite').pointer())
    body = typed['_body']
    process = thread['_process']['_M_ptr']
    pid = int(process['_pid'])
    raw = Path('/proc/%d/stat' % pid).read_text()
    return dict(thread=int(thread), call=int(call), call_thread=int(call['_thread']['_M_ptr']),
        tid=int(thread['_tid']), pid=pid, birth=raw[raw.rindex(')')+2:].split()[19],
        pid_namespace=Path('/proc/%d/ns/pid' % pid).readlink().as_posix(),
        body={key:int(body[key]) for key in ('msg','option','send_size','rcv_size','rcv_name','rcv_msg')})


def delivery_context(gdb):
    """Retain the executed TLS context even for a kernel worker with no procfs PID."""
    thread=gdb.parse_and_eval('currentThreadVar')['_M_ptr']
    row=dict(thread=int(thread),tid=int(thread['_tid']),
        call=int(thread['_activeCall']['_M_ptr']),errors={})
    for key,read in [('process',lambda:int(thread['_process']['_M_ptr'])),
                     ('pid',lambda:int(thread['_process']['_M_ptr']['_pid'])),
                     ('impersonating',lambda:int(thread['_impersonating']['_M_ptr']))]:
        try: row[key]=read()
        except Exception as error: row['errors'][key]=repr(error)
    return row


def impersonated_owner(gdb):
    """Read the real receiver owner; a worker PID is never a procfs identity."""
    worker=gdb.parse_and_eval('currentThreadVar')['_M_ptr']
    thread=worker['_impersonating']['_M_ptr']
    if not int(thread): raise ValueError('delivery has no impersonated owner')
    process=thread['_process']['_M_ptr']; pid=int(process['_pid']); tid=int(thread['_tid'])
    if pid <= 0 or tid <= 0: raise ValueError('impersonated owner has no Linux identity')
    raw=Path('/proc/%d/stat'%pid).read_text()
    traw=Path('/proc/%d/task/%d/stat'%(pid,tid)).read_text()
    call=thread['_activeCall']['_M_ptr']
    dt=process['_dtapeTask']
    row=dict(worker=int(worker),thread=int(thread),process=int(process),pid=pid,tid=tid,
        birth=raw[raw.rindex(')')+2:].split()[19],
        thread_birth=traw[traw.rindex(')')+2:].split()[19],
        pid_namespace=Path('/proc/%d/ns/pid'%pid).readlink().as_posix(),
        dtape=int(dt),process_reciprocal=int(dt['context'])==int(process),call=int(call))
    if not row['process_reciprocal']: raise ValueError('wrong reciprocal Process owner')
    if int(call):
        row.update(call_thread=int(call['_thread']['_M_ptr']),call_type=str(call.dynamic_type))
        if row['call_thread']!=int(thread): raise ValueError('wrong reciprocal Call owner')
    return row


def fill_activation(gdb, destination, size, owner):
    """Find the selected copyout's live enclosing receive operation, bounded to 24 frames.

    A missing frame or unreadable field is a recorded measurement gap that leaves
    the backend running; only an actual different channel task owner refuses.
    """
    try:
        frame=gdb.newest_frame()
        for _ in range(24):
            if frame is None or frame.name()=='dtape_kqchan_mach_port_fill': break
            frame=frame.older()
        if frame is None or frame.name()!='dtape_kqchan_mach_port_fill':
            return dict(error='selected copyout has no active channel fill within 24 frames')
        channel=frame.read_var('kqchan');reply=frame.read_var('reply')
        start=int(frame.read_var('default_buffer'));capacity=int(frame.read_var('default_buffer_size'))
        ext=[int(channel['knote']['kn_kevent']['kei_ext'][n]) for n in range(2)]
        task=int(channel['task']);context=int(channel['task']['context'])
        row=dict(channel=int(channel),reply=int(reply),task=task,
            default_buffer=start,capacity=capacity,kn_ext=ext,
            return_pc=int(frame.older().pc()),cfa=int(frame.read_register('rbp'))+16)
    except Exception as error:
        return dict(error=repr(error))
    if task!=owner['dtape'] or context!=owner['process']:
        raise ValueError('fill has wrong task owner')
    row['contained']=any(a and a<=destination and destination+size<=a+n for a,n in [(start,capacity),tuple(ext)])
    return row


def fill_return_snapshot(status):
    """Read the actual reply at the single fill call's return (0x130496).

    The selected fill is the same worker returning to the recorded frame address.
    Up to four later fills for the same impersonated Thread keep their reply
    extents, so a later refill of the copied buffer stays visible.
    """
    import gdb
    t=_transaction
    if not t or 'copyout_status' not in t: return None
    worker=gdb.parse_and_eval('currentThreadVar')['_M_ptr']
    selected=not t.get('fill_retired')
    if selected:
        rsp=int(gdb.parse_and_eval('$rsp'))
        if int(worker)!=t['worker'] or rsp!=t['fill'].get('cfa'): return None
        owner=impersonated_owner(gdb)
        if owner!=t['receiver_owner']: raise ValueError('fill return changed receiver owner or thread')
    else:
        if int(worker['_impersonating']['_M_ptr'])!=t['receiver_owner']['thread']: return None
        if len(t['owner_fills'])>=4: return None
        owner=impersonated_owner(gdb)
        if any(owner[k]!=t['receiver_owner'][k] for k in ('pid','tid','birth','thread_birth')): return None
    reply=gdb.selected_frame().read_var('reply');kev=reply['kev']
    row=dict(kind='fill_return' if selected else 'owner_fill',status=status & 0xff,owner=owner,
        reply=int(reply),reply_header=str(reply['header']),
        event={name:int(kev[name]) for name in ('ident','filter','flags','fflags','data','udata')},
        ext=[int(kev['ext'][n]) for n in range(4)],kmsg_live=t['live'])
    if selected:
        t['fill_retired']=True
        row.update(fill=dict(t['fill']),reply_matches_fill=int(reply)==t['fill'].get('reply'),
            scope='selected fill reply; the client-side receive is measured separately')
    else:
        t['owner_fills'].append(dict(ext=row['ext'],status=row['status']))
        row['scope']='later fill for the same impersonated Thread; a refill candidate only'
    return row


def copyout_snapshot(kind, first, second, size):
    import gdb
    global _transaction
    t=_transaction
    if not t or not t['live'] or not t.get('put'): return None
    context=delivery_context(gdb)
    if context['thread']!=t['worker']: return None
    owner=impersonated_owner(gdb)
    if owner!=t['receiver_owner']: raise ValueError('delivery owner changed during copyout')
    if kind=='copyout':
        if second!=t['destination']: return None
        t['copyout']=dict(source=first,destination=second,size=size)
        try: t['copyout']['source_bytes']=bytes(gdb.selected_inferior().read_memory(first,min(size,4096))).hex()
        except Exception as error: t['copyout']['source_error']=repr(error)
        t['fill']=fill_activation(gdb,second,size,owner)
        # Without the enclosing fill there is no selected reply to wait for.
        t['fill_retired']='error' in t['fill'];t['owner_fills']=[]
        return dict(kind=kind,owner=owner,copyout=dict(t['copyout']),fill=dict(t['fill']),lifetime=dict(t))
    if not t.get('copyout'): return None
    t['copyout_status']=first & 0xffffffff
    return dict(kind=kind,status=first & 0xffffffff,owner=owner,
        copyout=dict(t['copyout']),lifetime=dict(t),
        scope='executed copyout return; original receiver invocation and reply remain unjoined')


# Original iOS 26.5 x86_64 libdispatch receive handoff (fat offset 0x4000):
# _dispatch_mach_merge_msg calls _dispatch_mach_msg_create_recv at 0x1b859 with
# rdi=received header and rsi=size; 0x1b85e returns the dispatch_mach_msg in rax.
# A default destructor (dword +0x48 == 0) copies the header inline at +0x58.
# _dispatch_mach_msg_dispose at 0x1f7e5 ends that object lifetime.
DISPATCH_IMAGE=dict(image='/RuntimeRoot/usr/lib/system/libdispatch.dylib',
    sha256='c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459',text_vm=0,fat_offset=16384)


def dispatch_handoff_stages(trigger):
    name=b'com.apple.diagnosticd'.hex()
    return dict(
        diagnostic_merge=dict(image='dispatch',vm=0x1b859,remember=True,
            accept='(word(rdi+16) >> 32) == 0x40000324 and selected_send_ready() and domain_ready(%r) and %r in mach_message(rdi).get("bytes","")' % (str(trigger),name),
            capture=dict(hdr='rdi',size='rsi & 0xffffffff',flags='r8 & 0xffffffff',unote='r14',channel='rbx',
                         wire='mach_message(rdi)',birth='thread_birth()'),
            static_add=['diagnostic_created']),
        diagnostic_created=dict(image='dispatch',vm=0x1b85e,remember=True,
            accept='thread_birth() == saved["diagnostic_merge"]["birth"] and r15 == saved["diagnostic_merge"]["hdr"]',
            capture=dict(dmsg='rax',hdr='r15',channel='rbx',destructor='word(rax+0x48) & 0xffffffff',
                         inline='mach_message(rax+0x58)',birth='thread_birth()'),
            static_add=['diagnostic_dispose']),
        diagnostic_dispose=dict(image='dispatch',vm=0x1f7e5,
            accept='rdi == saved["diagnostic_created"]["dmsg"]',
            capture=dict(dmsg='rdi',destructor='word(rdi+0x48) & 0xffffffff',birth='thread_birth()')))


def handoff_join(backend, receiver):
    """Join the selected copyout to one handler only through measured lifetimes.

    Each edge names the boundary it uses; the first failing edge is the result.
    Equal bytes are a filter. Ordering uses only stops that hold the causally
    later thread: a client merge cannot precede the fill reply it consumes, and
    a later fill for the same Thread cannot precede its own preceding merge.
    """
    # Backend rows carry the snapshot kind inside the stage role's capture.
    backend=[dict(r,kind=r['owner']['kind']) for r in backend if isinstance(r.get('owner'),dict) and r['owner'].get('kind')]
    def one(rows, kind):
        found=[r for r in rows if r.get('kind')==kind]
        return found[0] if len(found)==1 else None
    edges=[]
    def edge(name, ok, **detail):
        edges.append(dict(edge=name,passed=bool(ok),**detail))
        return bool(ok)
    def result():
        failed=next((e['edge'] for e in edges if not e['passed']),None)
        return dict(joined=failed is None,missing_edge=failed,edges=edges)
    copy=one(backend,'copyout');done=one(backend,'copyout_return')
    if not edge('selected_copyout',copy and done and done['owner']['status']==0): return result()
    owner=copy['owner']['owner'];target=copy['owner']['copyout']
    destination,size=target['destination'],target['size']
    fill=one(backend,'fill_return')
    edge('selected_fill_reply',fill and fill['owner']['ext'][0]==destination,
         ext=fill['owner']['ext'] if fill else None)
    merges=[r for r in receiver if r.get('kind')=='diagnostic_merge']
    merge=merges[0] if len(merges)==1 else None
    if not edge('single_merge',merge,count=len(merges)): return result()
    birth=merge['birth']
    edge('merge_owner_thread',merge['thread'][:2]==[owner['pid'],owner['tid']] and
         birth.get('start_ticks')==owner['thread_birth'],merge_thread=merge['thread'],owner_tid=owner['tid'])
    edge('merge_reads_copyout_destination',merge['hdr']==destination,hdr=merge['hdr'],destination=destination)
    after=(fill or done)['monotonic_ns']
    edge('merge_after_selected_reply',merge['monotonic_ns']>after)
    wire=merge['wire'].get('bytes','');copied=target.get('source_bytes','')
    edge('merged_bytes_filter',wire and copied.startswith(wire))
    later=[r for r in backend if r.get('kind')=='owner_fill']
    refill=[r for r in later if r['monotonic_ns']<merge['monotonic_ns'] and
            r['owner']['ext'][0]<destination+size and destination<r['owner']['ext'][0]+max(r['owner']['ext'][1],1)]
    covered=len(later)<4 or later[-1]['monotonic_ns']>merge['monotonic_ns']
    edge('no_refill_before_merge',not refill and covered,later_fills=len(later),refills=len(refill))
    created=one(receiver,'diagnostic_created')
    if not edge('message_object_created',created and created['birth']==birth and created['hdr']==merge['hdr']
                and created['destructor']==0 and created['dmsg']): return result()
    dmsg=created['dmsg']
    receive=one(receiver,'diagnostic_receive')
    if not edge('handler_receives_object',receive and receive['dispatch_message']==dmsg and
                receive['wire'].get('address')==dmsg+0x58 and receive['monotonic_ns']>created['monotonic_ns'],
                dispatch_message=receive and receive['dispatch_message'],dmsg=dmsg): return result()
    disposed=[r for r in receiver if r.get('kind')=='diagnostic_dispose' and r['dmsg']==dmsg
              and r['monotonic_ns']<receive['monotonic_ns']]
    edge('object_live_until_handler',not disposed)
    decoded=one(receiver,'diagnostic_decoded');error=one(receiver,'diagnostic_backend_error')
    edge('handler_decodes_selected_routine',decoded and decoded['routine']==804 and
         decoded['birth']==receive['receiver_birth'])
    edge('handler_sets_error',error and error['error'] & 0xffffffff==3)
    return result()


def selected_call(context, selected):
    return (context['pid'],context['birth'],context['pid_namespace'],context['tid'],
            context['body']['msg'],context['body']['send_size'],context['call_thread']) == (
        selected['pid'],selected['birth'],selected['pid_namespace'],selected['thread'][1],
        selected['selected']['message'],selected['selected']['send_size'],context['thread'])


def transaction_snapshot(kind, first, second, selection, destination=0):
    """Follow one Call-owned live message until its executed free boundary.

    A copyin is an initialized live object boundary. The free site stays armed
    throughout, so an address reused after retirement can never extend this life.
    Put is a delivery attempt, not proof of successful copyout or user consumption.
    """
    import json
    import gdb
    global _transaction
    try:
        selected = json.loads(Path(selection).read_text())
    except (OSError, ValueError):
        return None
    pointer = second if kind in ('send','dequeue') else first
    if kind == 'copyin':
        row = snapshot(kind, first, second, message_ids=(0x40000324,))
        if row is None or b'com.apple.diagnosticd\0' not in bytes.fromhex(row.get('header_bytes','')):
            return None
        context = call_context(gdb)
        if not selected_call(context, selected): return None
        if _transaction is not None: raise ValueError('ambiguous selected Call occurrence')
        _transaction = dict(pointer=pointer, call=context['call'], live=True, sent=False, put=False)
        row.update(call_context=context, selected_receipt=selected)
    else:
        if _transaction is None or not _transaction['live'] or pointer != _transaction['pointer']: return None
        row = dict(kind=kind,kmsg_pointer=pointer,errors={})
        if kind == 'send':
            row = snapshot(kind,first,second,message_ids=(0x40000324,))
            if row is None: raise ValueError('selected live message changed before send')
            context = call_context(gdb)
            if context['call'] != _transaction['call'] or not selected_call(context,selected):
                raise ValueError('selected send has wrong Call or birth')
            row['call_context']=context
            _transaction['sent']=True
        elif kind == 'dequeue':
            row['queue']=first
            _transaction['dequeue']=True
        elif kind == 'put':
            header=gdb.Value(pointer).cast(gdb.lookup_type('struct ipc_kmsg').pointer())['ikm_header']
            row.update(delivery_context=delivery_context(gdb),destination=destination,
                header_bytes=bytes(gdb.selected_inferior().read_memory(int(header),min(int(header['msgh_size']),4096))).hex())
            _transaction.update(put=True,destination=destination,worker=row['delivery_context']['thread'],receiver_owner=impersonated_owner(gdb))
            row['receiver_owner']=_transaction['receiver_owner']
        elif kind == 'free':
            _transaction['live']=False
        row['lifetime']=dict(_transaction)
    row['scope']='Call-owned request lifetime; put is a delivery attempt; dequeue and serialized reply remain unproved'
    return row


def transaction_config(selection):
    from tools.observe_display_identity_backend import SERVER_SHA
    stages={}
    for kind,address in [('copyin',0x188fa0),('send',0x18d620),('put',0x185a30),('free',0x183b00),('dequeue',0x1840c0)]:
        stages[kind]=dict(vm=address,once=True,skip_empty=True,
            capture=dict(owner='transaction_snapshot(%r,rdi,rsi,%r,rdx)' % (kind,str(selection))))
    stages['copyin']['static_add']=['send','free']
    stages['send']['static_add']=['dequeue','put']
    stages['put']['remove']=['dequeue']
    stages['put']['static_add']=['copyout']
    stages['copyout']=dict(vm=0x13d1a0,skip_empty=True,remember=True,
        capture=dict(owner="copyout_snapshot('copyout',rdi,rsi,rdx)"),
        next_address='word(rsp)',add=['copyout_return'])
    stages['copyout_return']=dict(skip_empty=True,
        capture=dict(owner="copyout_snapshot('copyout_return',rax,0,0)"),static_add=['fill_return'])
    # The single dtape_kqchan_mach_port_fill call returns here in Kqchan::MachPort::_read.
    stages['fill_return']=dict(vm=0x130496,once=False,skip_empty=True,capture=dict(owner='fill_return_snapshot(rax)'))
    stages['free']['once']=False
    return dict(image='/usr/bin/darlingserver',sha256=SERVER_SHA,text_vm=0,fat_offset=0,
        bootstrap_owner=True,initial=['copyin'],stages=stages,max_events=32)
