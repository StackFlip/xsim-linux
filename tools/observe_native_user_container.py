"""Stage one lsd debugger from userContainerURL through its current RPCs."""
from copy import deepcopy
from tools.observe_native_launchctl_reply import configure as transport_config

HELPERS = r'''
def directory_response(request,r,public):
    expected=request['entry_rsp']+(8 if public else 0)
    if request['lifetime']!=user_key() or r['rsp']!=expected:
        raise ValueError('directory return lifetime/stack mismatch')
    if public and r['rip']!=request['return_address']:
        raise ValueError('directory return PC mismatch')
    result=attr_result(request,r['rax'])
    if public:
        v=r['rax'] & 0xffffffff
        result['public_signed32']=v-0x100000000 if v & 0x80000000 else v
    return result

def directory_request(kind,r):
    owner=user_owners.get(user_key())
    if not owner or r['rsp']>=owner['rsp']:
        raise ValueError('lower attribute call outside selected directory lifetime/stack')
    return dict(attr_request(kind,r),directory_owner=owner,lifetime=user_key(),frames=user_chain(r))
outer_calls={}
def outer_begin(r):
    entry=dict(lifetime=user_key(),rsp=r['rsp'],receiver=r['rdi'],selector=string(r['rsi']),site=r['rip'],return_pc=r['rip']+6)
    outer_calls[user_key()]=entry
    return entry
def outer_end(r):
    entry=outer_calls.pop(user_key(),None)
    return dict(entry=entry,lifetime_matches=bool(entry and entry['lifetime']==user_key()),stack_matches=bool(entry and entry['rsp']==r['rsp']),raw_result=r['rax'])
user_pending={}
user_last_send={}
user_last_return={}
user_sequence=0
user_owner=None
user_owners={}
def owner_begin(r,size=5):
    global user_owner
    user_owner=dict(lifetime=user_key(),rsp=r['rsp'],arguments={n:r[n] for n in ('rdi','rsi','rdx','rcx')},return_pc=r['rip']+size,site=r['rip'],frames=user_chain(r))
    user_owners[user_key()]=user_owner
    return user_owner
def owner_end(r):
    global user_owner
    entry=user_owners.pop(user_key(),None);user_owner=None
    return dict(entry=entry,lifetime_matches=bool(entry and entry['lifetime']==user_key()),stack_matches=bool(entry and entry['rsp']==r['rsp']),raw_result=r['rax'])
# Keep the System-path owner independent of any nested caller bookkeeping.
system_owners={}
issuer_pending={}
def system_begin(r):
    entry=owner_begin(r)
    system_owners[user_key()]=entry
    return entry
def system_end(r):
    entry=system_owners.pop(user_key(),None)
    if not entry or entry['rsp']!=r['rsp'] or entry['return_pc']!=r['rip']:
        raise ValueError('System-path owner lifetime/stack/return mismatch')
    return dict(entry=entry,raw_result=r['rax'],lifetime_matches=True,stack_matches=True)
def issuer_begin(r):
    key=user_key();owner=system_owners.get(key)
    if not owner or r['rsp']>=owner['rsp']:
        raise ValueError('issuer outside selected System-path lifetime/stack')
    if key in issuer_pending:raise ValueError('reused issuer stack')
    request=dict(message=r['rdi'],options=r['rsi'] & 0xffffffff,send_size=r['rdx'] & 0xffffffff,
        receive_size=r['rcx'] & 0xffffffff,receive_port=r['r8'] & 0xffffffff,
        timeout=r['r9'] & 0xffffffff,priority=word(r['rsp']) & 0xffffffff,
        receive_address=word(r['rsp']+8) or r['rdi'])
    payload=packet(memory,request['message'],request['send_size']) if request['options'] & 1 else None
    complete=bool(payload and 24<=payload['size']<=request['send_size'] and len(bytes.fromhex(payload['hex']))>=payload['size'])
    entry=dict(lifetime=key,owner=owner,rsp=r['rsp'],return_pc=r['rip']+5,
        public_rsp=r['rbp']+8,public_caller=word(r['rbp']+8),request=request,
        packet=payload,complete_header_extent=complete,abi='installed _mach_msg_overwrite_trap_impl -> _dserver_rpc_mach_msg_overwrite SysV arguments')
    issuer_pending[key]=entry
    return entry
def issuer_return(r,public=False):
    key=user_key();entry=issuer_pending.get(key);owner=system_owners.get(key)
    if not entry or entry['lifetime']!=key or owner is not entry['owner']:
        raise ValueError('issuer missing selected owner/lifetime')
    if r['rsp']!=(entry['public_rsp'] if public else entry['rsp']):
        raise ValueError('issuer stale/reused return stack')
    if not public and r['rip']!=entry['return_pc']:raise ValueError('issuer raw return PC mismatch')
    if public and word(r['rsp'])!=entry['public_caller']:raise ValueError('issuer public caller mismatch')
    result=dict(entry=entry,raw_result=r['rax'],signed32=(r['rax'] & 0xffffffff)-0x100000000 if r['rax'] & 0x80000000 else r['rax'] & 0xffffffff,public=public)
    if public:issuer_pending.pop(key)
    else:entry['raw_return']=r['rax']
    return result
# RPC envelopes are transport records, never Mach headers.
explicit_pending={}
higher_pending={}
def bounded_explicit(address,size):
    cap=min(size,65536)
    maps=pathlib.Path('/proc/%d/maps'%pid).read_text().splitlines()
    end=next((int(x.split()[0].split('-')[1],16) for x in maps if 'r' in x.split()[1] and int(x.split()[0].split('-')[0],16)<=address<int(x.split()[0].split('-')[1],16)),address)
    raw=memory(address,min(cap,end-address)) if address and cap else b''
    return dict(address=address,requested=size,captured=len(raw),hex=raw.hex(),complete=len(raw)==size)
def explicit_begin(r):
    key=user_key();owner=system_owners.get(key)
    if not owner or r['rsp']>=owner['rsp']:raise ValueError('explicit outside selected System owner')
    if key in explicit_pending:raise ValueError('explicit reused stack')
    request=dict(fd=r['rdi'] & 0xffffffff,message=r['rsi'],options=r['rdx'] & 0xffffffff,send_size=r['rcx'] & 0xffffffff,receive_size=r['r8'] & 0xffffffff,receive_port=r['r9'] & 0xffffffff,timeout=word(r['rsp']+8) & 0xffffffff,priority=word(r['rsp']+16) & 0xffffffff,receive_address=word(r['rsp']+24))
    entry=dict(lifetime=key,owner=owner,rsp=r['rsp'],caller=word(r['rsp']),request=request,mach=bounded_explicit(request['message'],request['send_size']) if request['options'] & 1 else None)
    explicit_pending[key]=entry
    return entry
def explicit_owner(r):
    key=user_key();e=explicit_pending.get(key)
    if not e or e['lifetime']!=key or system_owners.get(key) is not e['owner']:raise ValueError('explicit missing owner/lifetime')
    return e
def explicit_send(r):
    e=explicit_owner(r)
    if r['rsp']>=e['rsp'] or 'send_rsp' in e:raise ValueError('explicit send stale/reused stack')
    header=bounded_explicit(r['rsi'],56)
    if not header['complete']:raise ValueError('truncated Linux msghdr')
    h=bytes.fromhex(header['hex']);iov=int.from_bytes(h[16:24],'little');count=int.from_bytes(h[24:32],'little')
    if count!=1:raise ValueError('explicit iovec count differs')
    vector=bounded_explicit(iov,16)
    if not vector['complete']:raise ValueError('truncated explicit iovec')
    v=bytes.fromhex(vector['hex']);base=int.from_bytes(v[:8],'little');length=int.from_bytes(v[8:],'little')
    if length!=56:raise ValueError('explicit envelope is not 56 bytes')
    record=bounded_explicit(base,56)
    if not record['complete']:raise ValueError('truncated explicit envelope')
    raw=bytes.fromhex(record['hex'])
    def f(a,n=4):return int.from_bytes(raw[a:a+n],'little')
    request=dict(fd=r['rdi'] & 0xffffffff,message=f(16,8),options=f(24),send_size=f(28),receive_size=f(32),receive_port=f(36),timeout=f(40),priority=f(44),receive_address=f(48,8))
    if f(0)!=0x26 or f(12)!=2 or request!=e['request']:raise ValueError('explicit record/entry ABI differs')
    mach=bounded_explicit(request['message'],request['send_size']) if request['options'] & 1 else None
    e.update(send_rsp=r['rsp'],send_pc=r['rip']+5)
    return dict(entry=e,msghdr=header,iovec=vector,envelope=record,request=request,pid32=f(4),tid32=f(8),mach=mach,mach_equals_entry=mach==e['mach'],interpretation='56-byte RPC envelope and separate pointed Mach bytes; no normalization assumed')
def explicit_send_return(r):
    e=explicit_owner(r)
    if r['rsp']!=e.get('send_rsp') or r['rip']!=e.get('send_pc'):raise ValueError('explicit send return stale stack/PC')
    raw=r['rax'] & 0xffffffffffffffff
    return dict(entry=e,linux_send_signed64=raw-0x10000000000000000 if raw & 0x8000000000000000 else raw)
def explicit_return(r):
    e=explicit_owner(r)
    if r['rsp']!=e['rsp']+8 or r['rip']!=e['caller']:raise ValueError('explicit RPC return stale stack/PC')
    explicit_pending.pop(user_key())
    return dict(entry=e,rpc_status32=r['rax'] & 0xffffffff)
def higher_begin(r):
    key=user_key();owner=system_owners.get(key)
    if not owner or r['rsp']>=owner['rsp']:raise ValueError('higher API outside selected System owner')
    if key in higher_pending:raise ValueError('higher API reused stack')
    e=dict(lifetime=key,owner=owner,rsp=r['rsp'],caller=word(r['rsp']),message=r['rdi'],options=r['rsi'] & 0xffffffff,send_size=r['rdx'] & 0xffffffff)
    higher_pending[key]=e
    return e
def higher_return(r):
    key=user_key();e=higher_pending.get(key)
    if not e or e['lifetime']!=key or system_owners.get(key) is not e['owner']:raise ValueError('higher API missing owner/lifetime')
    if r['rsp']!=e['rsp'] or word(r['rsp'])!=e['caller']:raise ValueError('higher API stale stack/caller')
    higher_pending.pop(key)
    return dict(entry=e,higher_api_status32=r['rax'] & 0xffffffff)

def user_frames():
    # GDB unwinds are candidates, never an assertion of a valid caller chain.
    rows=[]; maps=pathlib.Path('/proc/%d/maps'%pid).read_text()
    try:
        frame=gdb.newest_frame()
        for _ in range(24):
            if frame is None:break
            pc=int(frame.pc())
            mapping=next((line for line in maps.splitlines() if int(line.split()[0].split('-')[0],16)<=pc<int(line.split()[0].split('-')[1],16)),None)
            rows.append(dict(pc=pc,mapping=mapping,live_bytes=opaque(pc,32),name=frame.name()))
            frame=frame.older()
        return dict(candidates=rows,interpretation='unvalidated GDB unwind candidates')
    except Exception as error:return dict(candidates=rows,error=repr(error),interpretation='partial unvalidated GDB unwind')
def user_chain(r):
    maps=pathlib.Path('/proc/%d/maps'%pid).read_text().splitlines()
    def mapped(a,n,permission):
        return next((line for line in maps if permission in line.split()[1] and int(line.split()[0].split('-')[0],16)<=a and a+n<=int(line.split()[0].split('-')[1],16)),None)
    rows=[];fp=r['rbp'];seen=set()
    for _ in range(24):
        stack_map=mapped(fp,16,'r')
        if fp in seen or not stack_map or fp<r['rsp'] or fp-r['rsp']>8*1024*1024:break
        seen.add(fp);raw=memory(fp,16)
        if len(raw)!=16:break
        parent=int.from_bytes(raw[:8],'little');pc=int.from_bytes(raw[8:],'little')
        rows.append(dict(fp=fp,raw=raw.hex(),parent=parent,return_pc=pc,stack_mapping=stack_map,
            return_mapping=mapped(pc,1,'x'),preceding_bytes=opaque(pc-16,32) if pc>=16 and mapped(pc,1,'x') else None))
        if parent<=fp:break
        fp=parent
    return dict(candidates=rows,interpretation='raw frame-pointer candidates; caller semantics unvalidated')
def user_tasks():
    rows=[]
    for path in sorted(pathlib.Path('/proc/%d/task'%pid).glob('*')):
        row=dict(tid=int(path.name))
        for name in ('stat','syscall','status'):
            try:row[name]=(path/name).read_text()
            except OSError as error:row[name+'_error']=repr(error)
        rows.append(row)
    return rows

def user_key():
    tid=gdb.selected_thread().ptid[1]
    def birth(path):
        raw=pathlib.Path(path).read_text()
        return raw[raw.rindex(')')+2:].split()[19]
    return (pid,birth('/proc/%d/stat'%pid),tid,birth('/proc/%d/task/%d/stat'%(pid,tid)))
def user_aux_request(address,size):
    if size!=96:return None
    raw=memory(address,96)
    def field(off,n=4):return int.from_bytes(raw[off:off+n],'little')
    if field(20)!=716207:return None
    message=field(32,8);option=field(40);send=field(44);receive=field(48)
    return dict(message=message,options=option,send_size=send,receive_size=receive,receive_port=field(52),receive_address=field(64,8) or message,
        packet=packet(memory,message,send) if option & 1 else None,abi='native/mach_msg_aux.c packed request')
def user_enter(r):
    global user_sequence
    key=user_key();user_sequence+=1
    entry=dict(auxiliary=user_aux_request(r['rdi'],r['rdx']) if r['rsi'] & 1 else None,sequence=user_sequence,selected_issuer=issuer_pending.get(key),system_owner=system_owners.get(key),outer_call=outer_calls.get(key),preceding_send=user_last_send.get(key),preceding_return=user_last_return.get(key),original_call=user_owners.get(key),lifetime=key,options=r['rsi'],send_size=r['rdx'],receive_size=r['rcx'],
        receive_port=r['r8'],receive_address=word(r['rsp']+16) or r['rdi'],
        caller=word(r['rsp']),caller_code=opaque(word(r['rsp']),32),entry_rsp=r['rsp'],frames=user_frames(),frame_pointers=user_chain(r),
        packet=packet(memory,r['rdi'],r['rdx']) if r['rsi'] & 1 else None,
        backtrace=gdb.execute('bt 32',to_string=True))
    if r['rsi'] & 1:
        user_last_send[key]={n:entry[n] for n in ('sequence','lifetime','options','send_size','receive_size','receive_port','packet','original_call','outer_call')}
    user_pending[key]=entry
    return entry
def user_leave(r):
    entry=user_pending.pop(user_key(),None)
    response=packet(memory,entry['receive_address'],entry['receive_size']) if entry and r['rax']==0 and entry['options'] & 2 else None
    auxiliary=entry.get('auxiliary') if entry else None
    auxiliary_response=None
    if auxiliary and response and response['id']==716307:
        raw=bytes.fromhex(response['hex'])
        if len(raw)>=40 and int.from_bytes(raw[32:40],'little')==0 and auxiliary['options'] & 2:
            auxiliary_response=packet(memory,auxiliary['receive_address'],auxiliary['receive_size'])
    user_last_return[user_key()]=dict(sequence=entry['sequence'] if entry else None,raw_result=r['rax'],response=response)
    return dict(entry=entry,raw_result=r['rax'],response=response,auxiliary_response=auxiliary_response,backtrace=gdb.execute('bt 32',to_string=True))
def user_wait():
    # Breakpoint.stop can run before sibling threads have stopped. Keep the
    # operation event even when this optional diagnostic cannot inspect them.
    try:backtrace=gdb.execute('thread apply all bt 32',to_string=True)
    except gdb.error as error:backtrace=dict(unavailable=str(error))
    return dict(tasks=user_tasks(),frames=user_frames(),pending=list(user_pending.values()),backtrace=backtrace)
'''

def configure(original,kernel):
    config=deepcopy(original);transport=transport_config(kernel)
    config['initial']=['user_entry'];config['max_events']=12000
    stages=config['stages']
    for name,source,helper in [('user_rpc_entry','entry','user_enter(r)'),('user_rpc_return','return','user_leave(r)')]:
        stages[name]=dict(transport['stages'][source],image='provider',selected_only=True,capture=dict(transport=helper))
    for name,source in [('readiness_rpc_entry','user_rpc_entry'),('readiness_rpc_return','user_rpc_return')]:
        stages[name]=deepcopy(stages[source]);stages[name]['selected_only']=False
    stages['user_entry'].setdefault('remove',[]).extend(['readiness_rpc_entry','readiness_rpc_return','owner_call','owner_return','continuation_call','continuation_return'])
    stages['user_entry']['capture']['backtrace']='user_wait()'
    stages['user_entry']['static_add']=['user_rpc_entry','user_rpc_return','user_path']
    stages['user_outer_return']['capture']['backtrace']='user_wait()'
    stages['user_outer_return']['remove']=['user_path','user_rpc_entry','user_rpc_return']
    stages['user_outer_return']['static_add']=['call']
    return config

def stage_readiness(config,image):
    """Observe original LC_MAIN before arming the dependent CoreServices site."""
    import hashlib,struct
    from pathlib import Path
    from xsim.macho import MachO
    result=deepcopy(config)
    raw=Path(image).read_bytes();m=MachO(raw)
    commands=[(o,n) for k,o,n in m.commands if k==0x80000028]
    if len(commands)!=1 or commands[0][1]!=24:raise ValueError('unique lsd LC_MAIN required')
    text=next(s for s in m.segments if s.name=='__TEXT')
    entry=text.address+struct.unpack_from('<Q',m.data,commands[0][0]+8)[0]
    result.setdefault('images',{})['user_core_services']={k:result[k] for k in ('image','sha256','text_vm','fat_offset')}
    for spec in result['stages'].values():
        if 'image' not in spec:spec['image']='user_core_services'
    # Resolve dependencies at actual entry. They need not exist at attach time.
    for spec in result['images'].values():
        spec['image']=spec['image'].split('/RuntimeRoot')[-1]
    result.update(image=str(image),sha256=hashlib.sha256(raw).hexdigest(),text_vm=text.address,
                  fat_offset=raw.find(m.data[:32]),initial=['lsd_entry'])
    result['stages']['lsd_entry']=dict(vm=entry,capture=dict(caller='word(rsp)',backtrace='user_wait()'),static_add=['user_entry','readiness_rpc_entry','readiness_rpc_return'])
    return stage_system_path(result,Path(image).parents[2]/'System/Library/Frameworks/CoreServices.framework/CoreServices')

def stage_current_owner(config,image):
    # R5 measured candidate motivates this executed call/return witness.
    # Never infer its ownership from the retained frame walk.
    import hashlib
    from xsim.macho import MachO
    raw=image.read_bytes();m=MachO(raw)
    vm=0x289ef;offset=m.file_offset(vm)
    if m.data[offset:offset+5]!=bytes.fromhex('e8cc040000'):
        raise ValueError('measured original libxpc call bytes differ')
    text=next(s for s in m.segments if s.name=='__TEXT')
    config['images']['owner_xpc']=dict(image='/usr/lib/system/libxpc.dylib',sha256=hashlib.sha256(raw).hexdigest(),text_vm=text.address,fat_offset=raw.find(m.data[:32]))
    config['stages']['owner_call']=dict(vm=vm,image='owner_xpc',select_thread=True,capture=dict(owner='owner_begin(r)'),static_add=['owner_return'])
    config['stages']['owner_return']=dict(vm=vm+5,image='owner_xpc',selected_only=True,capture=dict(owner='owner_end(r)'),static_add=['owner_call'])
    config['stages']['lsd_entry']['static_add'].append('owner_call')
    return stage_continuation(config,image)

def stage_continuation(config,image):
    """After R5's executed return, measure the pending receive's original caller.

    The frame candidate only chooses this site. Execution and checked mapped
    bytes establish the caller; transport captures retain current work meanwhile.
    """
    import hashlib
    from xsim.macho import MachO
    raw=image.read_bytes();m=MachO(raw);vm=0x237ef
    if m.data[m.file_offset(vm):m.file_offset(vm)+5]!=bytes.fromhex('e8860a0000'):
        raise ValueError('measured next libxpc call bytes differ')
    config['images']['continuation_xpc']=dict(image='/usr/lib/system/libxpc.dylib',
        sha256=hashlib.sha256(raw).hexdigest(),text_vm=0,fat_offset=raw.find(m.data[:32]))
    stages=config['stages']
    stages['owner_return']['static_add']=['continuation_call']
    stages['continuation_call']=dict(vm=vm,image='continuation_xpc',select_thread=True,
        capture=dict(owner='owner_begin(r)',argument_bytes='opaque(rdi,128)'),
        static_add=['continuation_return'])
    stages['continuation_return']=dict(vm=vm+5,image='continuation_xpc',selected_only=True,
        capture=dict(owner='owner_end(r)'),static_add=['continuation_call'])
    return config

def stage_system_path(config,image):
    """Test the R6 stack candidate by execution, then follow its actual consumers."""
    from xsim.macho import MachO
    raw=image.read_bytes();m=MachO(raw)
    # One replaceable site plus user entry and both unfiltered transport sites.
    sites={'system_path_call':(0xc0f99,'e822da1000'),
           'system_path_return':(0xc0f9e,'4885c0'),
           'path_copy_call':(0xc0fbd,'e896d81000'),
           'path_copy_return':(0xc0fc2,'4c89f7'),
           'url_object_call':(0xc0feb,'ff15ef201b00'),
           'url_object_return':(0xc0ff1,'488b0d68161b00'),
           'system_path_error':(0xc101f,'488bbdb8fbffff')}
    stages=config['stages']
    for name,(vm,expected) in sites.items():
        offset=m.file_offset(vm)
        if m.data[offset:offset+len(bytes.fromhex(expected))]!=bytes.fromhex(expected):
            raise ValueError('original system path site bytes differ: '+name)
        stages[name]=dict(vm=vm,image='user_core_services',selected_only=name!='system_path_call')
    stages['lsd_entry']['static_add'].append('system_path_call')
    stages['system_path_call'].update(select_thread=True,capture=dict(owner='owner_begin(r)',identifier='string(rdi)',error_before='opaque(rsi,8)'),static_add=['system_path_return'])
    stages['system_path_return'].update(capture=dict(owner='owner_end(r)',path='string(rax)'),next_stage="'path_copy_call' if rax else 'system_path_error'")
    stages['path_copy_call'].update(capture=dict(owner='owner_begin(r)',source='string(rsi)',destination='opaque(rdi,1024)'),static_add=['path_copy_return'])
    stages['path_copy_return'].update(capture=dict(owner='owner_end(r)',copied_path='string(rbx)'),static_add=['url_object_call'])
    stages['url_object_call'].update(capture=dict(owner='owner_begin(r,6)',receiver='opaque(rdi,64)',selector='string(rsi)',path='string(rdx)'),static_add=['url_object_return'])
    stages['url_object_return'].update(capture=dict(owner='owner_end(r)',object='opaque(rax,128)',backtrace='user_wait()'))
    stages['system_path_error'].update(capture=dict(error_slot='opaque(rbp-0x448,8)',backtrace='user_wait()'))
    stages['user_entry'].setdefault('remove',[]).extend(sites)
    return stage_url_consumer(config,image)

def stage_url_consumer(config,image):
    """Follow the executed base URL into its block caller and full directory call."""
    from xsim.macho import MachO
    m=MachO(image.read_bytes());stages=config["stages"]
    sites={
        "base_url_consumer":(0xc149e,"4889c7"),
        "append_url_call":(0xc14bf,"ff151b1c1b00"),
        "append_url_return":(0xc14c5,"4889c7"),
        "directory_call":(0xc1519,"41ffd7"),
        "directory_return":(0xc151c,"4c89f7"),
        "defaults_system_call":(0x16ff9b,"ff153f311000"),
        "defaults_system_return":(0x16ffa1,"4889c7"),
        "actual_path_call":(0x16ffb6,"ff1524311000"),
        "actual_path_return":(0x16ffbc,"4889c7"),
        "actual_exists_call":(0x16ffff,"ff15db301000"),
        "actual_exists_return":(0x170005,"4189c5"),
        "after_exists_call":(0x17000b,"ff150f311000"),
        "after_exists_return":(0x170011,"4584ed"),
        "after_true_call":(0x1700c7,"ff1513301000"),
        "after_true_return":(0x1700cd,"4889c7"),
        "post_default_retain_call":(0x1700d0,"e869ec0500"),
        "post_default_retain_return":(0x1700d5,"488985c8feffff"),
        "shared_defaults_call":(0x1700dc,"e84b0df5ff"),
        "shared_defaults_return":(0x1700e1,"488b1d40a51300"),
        "post_default_message_call":(0x1700ee,"ff15ec2f1000"),
        "post_default_message_return":(0x1700f4,"4889c7"),
        "post_default_array_call":(0x17010d,"ff15cd2f1000"),
        "post_default_array_return":(0x170113,"4889c7"),
        "post_default_contents_call":(0x170143,"ff15972f1000"),
        "post_default_contents_return":(0x170149,"4889c7"),
        "post_contents_retain_call":(0x17014c,"e8edeb0500"),
        "post_contents_retain_return":(0x170151,"488985e0feffff"),
        "defaults_branch_call":(0x1706ce,"ff150c2a1000"),
        "defaults_branch_return":(0x1706d4,"84c0"),
        "defaults_user_call":(0x1706e7,"ff15f3291000")}
    for name,(vm,expected) in sites.items():
        offset=m.file_offset(vm)
        if m.data[offset:offset+len(bytes.fromhex(expected))]!=bytes.fromhex(expected):
            raise ValueError("original URL consumer site bytes differ: "+name)
        stages[name]=dict(vm=vm,image="user_core_services",selected_only=False)
    # Keep four hardware sites: replace the internal path candidate with its
    # preceding external call, then restore it when that call executes.
    if 'lsd_entry' in stages:
        stages['lsd_entry']['static_add']=[('defaults_system_call' if n=='system_path_call' else n) for n in stages['lsd_entry']['static_add'] if n not in ('readiness_rpc_entry','readiness_rpc_return')]
    stages['defaults_system_call'].update(capture=dict(outer='outer_begin(r)'),static_add=['system_path_call','readiness_rpc_entry','readiness_rpc_return'])
    stages["url_object_return"]["remember"]=True
    stages["url_object_return"]["static_add"]=["base_url_consumer"]
    stages["base_url_consumer"].update(capture=dict(value="rax",initializer="saved['url_object_return']['registers']['rax']",frames="user_chain(r)"),static_add=["append_url_call"])
    stages["append_url_call"].update(capture=dict(owner="owner_begin(r,6)",receiver="opaque(rdi,128)",selector="string(rsi)",component="opaque(rdx,128)"),static_add=["append_url_return"])
    stages["append_url_return"].update(remember=True,capture=dict(owner="owner_end(r)",object="opaque(rax,128)"),static_add=["directory_call"])
    stages["directory_call"].update(capture=dict(owner="owner_begin(r,3)",receiver="opaque(rdi,128)",selector="string(rsi)",url="opaque(rdx,128)",appended="saved['append_url_return']['registers']['rax']",intermediates="rcx",attributes="r8",error_pointer="r9"),static_add=["directory_return"])
    stages["directory_return"].update(capture=dict(owner="owner_end(r)",boolean="rax & 255",backtrace="user_wait()"),static_add=["defaults_system_return"])
    stages["defaults_system_return"].update(remember=True,capture=dict(outer="outer_end(r)",value="rax",object="opaque(rax,128)",frames="user_chain(r)"),static_add=["actual_path_call"])
    stages["actual_path_call"].update(capture=dict(owner="owner_begin(r,6)",receiver="opaque(rdi,128)",selector="string(rsi)"),static_add=["actual_path_return"])
    stages["actual_path_return"].update(remember=True,capture=dict(owner="owner_end(r)",object="opaque(rax,128)"),static_add=["actual_exists_call"])
    stages["actual_exists_call"].update(capture=dict(owner="owner_begin(r,6)",receiver="opaque(rdi,128)",selector="string(rsi)",path="opaque(rdx,256)",path_result="saved['actual_path_return']['registers']['rax']"),static_add=["actual_exists_return"])
    stages["actual_exists_return"].update(capture=dict(owner="owner_end(r)",boolean="rax & 255",backtrace="user_wait()"),static_add=["after_exists_call"])
    stages["after_exists_call"].update(capture=dict(owner="owner_begin(r,6)",receiver="rdi",target="word(rip+6+0x10310f)"),static_add=["after_exists_return"])
    stages["after_exists_return"].update(capture=dict(owner="owner_end(r)",exists_boolean="r13 & 255"),static_add=["after_true_call"])
    stages["after_true_call"].update(capture=dict(owner="owner_begin(r,6)",receiver="rdi",selector="string(rsi)"),static_add=["after_true_return"])
    stages["after_true_return"].update(capture=dict(owner="owner_end(r)",object="opaque(rax,128)"),static_add=["post_default_retain_call"])
    # Replace one caller site at a time; the two transport sites and user entry
    # keep the same four-site ceiling. Each executed call owns only its lifetime.
    for stem,size,following in [
        ("post_default_retain",5,"shared_defaults_call"),
        ("shared_defaults",5,"post_default_message_call"),
        ("post_default_message",6,"post_default_array_call"),
        ("post_default_array",6,"post_default_contents_call"),
        ("post_default_contents",6,"post_contents_retain_call"),
        ("post_contents_retain",5,"defaults_branch_call")]:
        args=dict(owner=f"owner_begin(r,{size})",receiver="rdi",argument="rdx")
        if size==6:
            displacement={"post_default_message":0x102fec,"post_default_array":0x102fcd,"post_default_contents":0x102f97}[stem]
            args.update(selector="string(rsi)",target=f"word(rip+6+{displacement})")
        stages[stem+"_call"].update(capture=args,static_add=[stem+"_return"])
        stages[stem+"_return"].update(capture=dict(owner="owner_end(r)",object="opaque(rax,128)"),static_add=[following])
    stages["defaults_branch_call"].update(capture=dict(owner="owner_begin(r,6)",selector="string(rsi)",receiver="rdi"),static_add=["defaults_branch_return"])
    stages["defaults_branch_return"].update(capture=dict(owner="owner_end(r)",boolean="rax & 255"),next_stage="'defaults_user_call' if not (rax & 255) else None")
    stages["defaults_user_call"].update(capture=dict(selector="string(rsi)",receiver="rdi"))
    stages["user_entry"].setdefault("remove",[]).extend(sites)
    return config

def stage_directory_producer(config,provider,candidate_pin=None):
    """Retire transport watches during one directory lifetime; rotate one lower site."""
    import hashlib,struct
    from xsim.macho import MachO
    from pathlib import Path
    provider=Path(provider);kernel=MachO.open(provider/'libsystem_kernel.dylib')
    path=provider/'libxsim_kernel_sim.dylib';raw=path.read_bytes();adapter=MachO(raw)
    def checked(m,vm,expected):
        data=bytes.fromhex(expected);off=m.file_offset(vm)
        if m.data[off:off+len(data)]!=data:raise ValueError('directory producer site bytes differ')
        return vm
    wrapper=kernel.symbols['_getattrlist']
    checked(kernel,wrapper,'b8dc000000e8')
    checked(kernel,wrapper+10,'483d01f0ffff720b')
    public=adapter.symbols['_xsim_sys_getattrlist'];at=adapter.symbols['_xsim_sys_getattrlistat']
    checked(adapter,public,'554889e54d89c14989c84889d14889f24889febffeffffff5de9')
    if candidate_pin is not None:
        return stage_candidate_directory(config, kernel, adapter, raw, wrapper, public, at, candidate_pin)
    # Derive the fullpath option test from this installed body's unique bytes.
    begin=adapter.file_offset(at);end=adapter.file_offset(public)
    pattern=bytes.fromhex('48f7c3daffffff0f85')
    body=adapter.data[begin:end]
    if body.count(pattern)!=1:raise ValueError('unique directory option branch required')
    branch=at+body.index(pattern)
    off=adapter.file_offset(branch)
    taken=branch+13+struct.unpack_from('<i',adapter.data,off+9)[0]
    text=next(x for x in adapter.segments if x.name=='__TEXT')
    config['images']['directory_sim']=dict(image=config['images']['adapter']['image'],sha256=hashlib.sha256(raw).hexdigest(),text_vm=text.address,fat_offset=raw.find(adapter.data[:32]))
    stages=config['stages']
    call=stages['post_default_contents_call']
    call.update(select_thread=True,scope=True,remove=['readiness_rpc_entry','readiness_rpc_return'],static_add=['post_default_contents_return','directory_public'])
    call['capture']['error_slot']='r9'
    ret=stages['post_default_contents_return']
    ret['static_add']=[]
    ret['remove']=['directory_'+n for n in ('public','sim','at','branch','taken','raw','cerror','errno_tls','errno_done','public_return')]
    ret['capture']['error_slot']="opaque(saved['post_default_contents_call']['error_slot'],8)"
    call['remember']=True
    def stage(name,vm,image,capture,following=None):
        stages['directory_'+name]=dict(vm=vm,image=image,selected_only=True,capture=capture)
        if following:stages['directory_'+name]['static_add']=['directory_'+following]
    stage('public',wrapper,'provider',dict(request="directory_request('getattrlist',r)"),'sim')
    stages['directory_public']['remember']=True
    stage('sim',public,'directory_sim',dict(request="directory_request('getattrlist',r)"),'at')
    stage('at',at,'directory_sim',dict(request="directory_request('getattrlistat',r)"),'branch')
    stages['directory_at']['remember']=True
    stage('branch',branch,'directory_sim',dict(options='rbx',bytes='opaque(rip,13)',request="saved['directory_at']['request']"),'taken')
    stage('taken',taken,'directory_sim',dict(raw_candidate='r14',bytes='opaque(rip,32)'),'raw')
    stage('raw',wrapper+10,'provider',dict(response="attr_result(saved['directory_public']['request'],rax)"),'cerror')
    stages['directory_raw'].update(next_address="saved['directory_public']['request']['return_address']",add=['directory_public_return'])
    cerror=config['derived_lower_sites']['cerror']
    stage('cerror',cerror,'provider',dict(errno_argument='rdi'),'errno_tls')
    stage('errno_tls',cerror+48,'provider',dict(pointer='word(rsp-0x28)',before='opaque(word(rsp-0x28),4)'),'errno_done')
    stages['directory_errno_tls']['remember']=True
    stage('errno_done',cerror+65,'provider',dict(tls_storage="opaque(saved['directory_errno_tls']['pointer'],4)"))
    stage('public_return',0,'provider',dict(response="attr_result(saved['directory_public']['request'],rax)",signed32='(rax & 0xffffffff)-0x100000000 if rax & 0x80000000 else rax & 0xffffffff',stack_matches="rsp==saved['directory_public']['request']['entry_rsp']+8"))
    config['directory_derived']=dict(public=wrapper,sim=public,at=at,branch=branch,taken=taken,adapter_sha256=hashlib.sha256(raw).hexdigest())
    return config


def stage_candidate_directory(config,kernel,adapter,raw,wrapper,public,at,pin):
    """Observe candidate returns directly, including success without cerror."""
    import hashlib
    expected='7f2e377bb69204491763cbc340899f355929dc4f0bb990afde6a0c0775b8754f'
    if pin!=expected or hashlib.sha256(raw).hexdigest()!=expected:
        raise ValueError('wrong candidate directory image pin')
    checks=[(at,'554889e54157415641554154534883ec58'),
            (public,'554889e54d89c14989c84889d14889f24889febffeffffff5de9')]
    for vm,h in checks:
        b=bytes.fromhex(h);off=adapter.file_offset(vm)
        if adapter.data[off:off+len(b)]!=b:
            raise ValueError('candidate directory site bytes differ')
    text=next(x for x in adapter.segments if x.name=='__TEXT')
    config['images']['directory_sim']=dict(image=config['images']['adapter']['image'],sha256=expected,
        text_vm=text.address,fat_offset=raw.find(adapter.data[:32]))
    s=config['stages']
    call=s['post_default_contents_call']
    call.update(select_thread=True,scope=True,remember=True,
        remove=['readiness_rpc_entry','readiness_rpc_return'],
        static_add=['post_default_contents_return','directory_public'])
    call['capture']['error_slot']='r9'
    names=['directory_public','directory_sim','directory_at','directory_raw','directory_public_return']
    s['post_default_contents_return'].update(remove=names,static_add=['post_contents_retain_call'])
    s['post_default_contents_return']['capture']['error_slot']="opaque(saved['post_default_contents_call']['error_slot'],8)"
    for name,vm,image,expr,following in [
        ('public',wrapper,'provider',dict(request="directory_request('getattrlist',r)"),'sim'),
        ('sim',public,'directory_sim',dict(request="directory_request('getattrlist',r)"),'at'),
        ('at',at,'directory_sim',dict(request="directory_request('getattrlistat',r)"),'raw'),
        ('raw',wrapper+10,'provider',dict(response="directory_response(saved['directory_public']['request'],r,False)"),None),
        ('public_return',0,'provider',dict(response="directory_response(saved['directory_public']['request'],r,True)"),None)]:
        s['directory_'+name]=dict(vm=vm,image=image,selected_only=True,capture=expr)
        if following:s['directory_'+name]['static_add']=['directory_'+following]
    s['directory_public']['remember']=True
    s['directory_at']['remember']=True
    s['directory_raw'].update(next_address="saved['directory_public']['request']['return_address']",add=['directory_public_return'])
    config['directory_derived']=dict(public=wrapper,sim=public,at=at,adapter_sha256=expected,route='candidate-direct-returns')
    return config

def stage_selected_issuer(config,kernel):
    """Rotate the sole issuer slot; retire user entry during the System bracket."""
    from xsim.macho import MachO
    m=MachO(kernel.read_bytes())
    call=0x68bfd;ret=0x68c02;public=0x68c98
    off=m.file_offset(call)
    if m.data[off:off+5]!=bytes.fromhex('e8ce090100') or call+5+int.from_bytes(m.data[off+1:off+5],'little',signed=True)!=m.symbols['_dserver_rpc_mach_msg_overwrite']:
        raise ValueError('installed immediate issuer call differs')
    if m.symbols['_mach_msg_overwrite_trap_impl']!=0x68bb0 or m.data[m.file_offset(public)]!=0xc3:
        raise ValueError('installed issuer public return differs')
    stages=config['stages']
    stages['system_path_call'].update(remove=['user_entry'],capture=dict(owner='system_begin(r)',identifier='string(rdi)',error_before='opaque(rsi,8)'),static_add=['system_path_return','issuer_call'])
    stages['system_path_return'].update(remove=['issuer_call','issuer_raw_return','issuer_public_return'],capture=dict(owner='system_end(r)',path='string(rax)'))
    # The inherited path continuation rotates the System return slot afterwards.
    stages['system_path_return']['static_add']=['user_entry']
    for name,vm,expr,following in [('issuer_call',call,'issuer_begin(r)','issuer_raw_return'),('issuer_raw_return',ret,'issuer_return(r)','issuer_public_return'),('issuer_public_return',public,'issuer_return(r,True)','issuer_call')]:
        stages[name]=dict(vm=vm,image='provider',selected_only=True,capture=dict(issuer=expr),static_add=[following])
    return config

def stage_explicit_send(config,kernel):
    """One rotating transport slot beside the selected System and higher returns."""
    from xsim.macho import MachO
    m=MachO(kernel.read_bytes());s=config['stages']
    expected={0x791c6:'e86516ffff',0x79641:'e8eaf9ffff',0x3e1e1:'e8',0x3e2b6:'c3'}
    if m.symbols['_mach_msg']!=0x3e1a0 or m.symbols['_dserver_rpc_explicit_mach_msg_overwrite']!=0x79030:raise ValueError('explicit/higher symbols differ')
    for vm,h in expected.items():
        off=m.file_offset(vm)
        if m.data[off:off+len(bytes.fromhex(h))]!=bytes.fromhex(h):raise ValueError('explicit/higher site bytes differ')
    s['system_path_call']['remove']+=['readiness_rpc_entry','readiness_rpc_return']
    s['system_path_call']['static_add']=['system_path_return','higher_entry','issuer_call']
    s['system_path_return']['remove']+=['higher_entry','higher_return','explicit_entry','explicit_send','explicit_send_return','explicit_return']
    s['higher_entry']=dict(vm=0x3e1a0,image='provider',selected_only=True,capture=dict(higher='higher_begin(r)'),remove=['issuer_call'],static_add=['higher_return','issuer_call'])
    s['higher_return']=dict(vm=0x3e2b6,image='provider',selected_only=True,capture=dict(higher='higher_return(r)'),remove=['issuer_call','explicit_entry'],static_add=['higher_entry'])
    s['issuer_call']['static_add']=['explicit_entry']
    for name,vm,expr,following in [('explicit_entry',0x79030,'explicit_begin(r)','explicit_send'),('explicit_send',0x791c6,'explicit_send(r)','explicit_send_return'),('explicit_send_return',0x791cb,'explicit_send_return(r)','explicit_return'),('explicit_return',0x79646,'explicit_return(r)','issuer_raw_return')]:
        s[name]=dict(vm=vm,image='provider',selected_only=True,capture=dict(explicit=expr),static_add=[following])
    return config

def render(config,source_root=None):
    from tools.observe_native_volume_attributes import render as volume_render
    script=volume_render(config,source_root)
    script=script.replace('def memory(a, n):',
        'from tools.observe_native_trampoline import packet\n'+HELPERS+'\ndef memory(a, n):')
    script=script.replace('word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist,',
        'word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist, user_aux_request=user_aux_request, user_enter=user_enter, user_leave=user_leave, user_wait=user_wait, user_key=user_key, owner_begin=owner_begin, owner_end=owner_end, user_chain=user_chain, directory_request=directory_request, directory_response=directory_response, outer_begin=outer_begin, outer_end=outer_end, system_begin=system_begin, system_end=system_end, issuer_begin=issuer_begin, issuer_return=issuer_return, explicit_begin=explicit_begin, explicit_send=explicit_send, explicit_send_return=explicit_send_return, explicit_return=explicit_return, higher_begin=higher_begin, higher_return=higher_return,')
    script=script.replace("    if gdb.selected_inferior().pid:\n","    if gdb.selected_inferior().pid:\n        state['final_user_wait']=user_wait()\n        state['end_unix']=time.time()\n        state['end_maps']=pathlib.Path('/proc/%d/maps'%pid).read_text()\n")
    script=script.replace("row = dict(kind=kind, unix_time=", "row = dict(lifetime=user_key(), kind=kind, unix_time=")
    # Stamp arming in the watcher's clock domain (CLOCK_MONOTONIC is shared).
    armed="json.dumps(dict(pid=pid,start_ticks=start,initial=CONFIG['initial']))"
    if armed not in script:raise ValueError('armed marker anchor missing')
    script=script.replace(armed,"json.dumps(dict(pid=pid,start_ticks=start,initial=CONFIG['initial'],unix=time.time(),monotonic_ns=time.monotonic_ns()))")
    return script.replace("state['elapsed_seconds']=time.monotonic()-started", "state['user_pending']=list(user_pending.values())\n    state['elapsed_seconds']=time.monotonic()-started")


def prepare_capture(controller,candidate_pin=None):
    """Finish expensive immutable configuration before launching the parent/helper."""
    import json
    from tools.observe_native_volume_attributes import configure as volume_config
    r=controller
    original=json.loads((r.DATA/'bootstrap-container-manager-startup-20261027-r1/capture/registration-config.json').read_text())
    config=configure(volume_config(original,r.PREPARED),r.FROZEN/'provider/libsystem_kernel.dylib')
    r.USER_CONFIG=stage_explicit_send(stage_selected_issuer(stage_directory_producer(stage_readiness(config,r.RT/'usr/libexec/lsd'),r.FROZEN/'provider',candidate_pin=candidate_pin),r.FROZEN/'provider/libsystem_kernel.dylib'),r.FROZEN/'provider/libsystem_kernel.dylib')
    r.USER_DEBUGGER=r.DATA/'bootstrap-sqlite-lock-20261024-r36/observer-development/host-gdb/gdb'
    assert r.sha(r.USER_DEBUGGER)=='fe31575e5f07065869db9d9b1e1b49892370a18dd8771d019443aa2fd59d2074'
    r.save('user-prepared',dict(config=r.USER_CONFIG,debugger_sha256=r.sha(r.USER_DEBUGGER)))

def start_capture(controller):
    """Arm the lsd watcher before the original parent launch."""
    import threading
    r=controller
    if hasattr(r,'USER_WATCH_THREAD'):raise RuntimeError('duplicate lsd watcher')
    r.USER_WATCH_STOP=threading.Event()
    r.USER_WATCH_READY=threading.Event()
    r.USER_WATCH_ERRORS=[]
    def watch():
        try:_capture_prepared(r,r.USER_WATCH_STOP,r.USER_WATCH_READY)
        except BaseException as error:
            if not r.USER_WATCH_STOP.is_set():r.USER_WATCH_ERRORS.append(repr(error))
            r.USER_WATCH_READY.set()
    r.USER_WATCH_THREAD=threading.Thread(target=watch)
    r.USER_WATCH_THREAD.start()
    if not r.USER_WATCH_READY.wait(10) or r.USER_WATCH_ERRORS:
        finish_capture(r)
        raise RuntimeError('early lsd watcher readiness failed')


def finish_capture(controller):
    r=controller
    if not hasattr(r,'USER_WATCH_THREAD'):return
    r.USER_WATCH_STOP.set()
    r.USER_WATCH_THREAD.join(20)
    r.save('early-watcher-completion',dict(alive=r.USER_WATCH_THREAD.is_alive(),errors=r.USER_WATCH_ERRORS))
    if r.USER_WATCH_THREAD.is_alive() or r.USER_WATCH_ERRORS:
        raise RuntimeError('early lsd watcher completion failed: '+repr(r.USER_WATCH_ERRORS))


def capture_prepared(controller, stop):
    # The watcher is already armed before load-original; this bridge uses the
    # same helper-completion stop and cleanup deadline as the prior capture.
    r=controller
    if not hasattr(r,'USER_WATCH_THREAD'):return _capture_prepared(r,stop)
    try:
        while r.USER_WATCH_THREAD.is_alive() and not stop.wait(.1):pass
    finally:finish_capture(r)


def authenticate_birth(pid, birth):
    from pathlib import Path
    raw=(Path('/proc')/str(pid)/'stat').read_text()
    if raw[raw.rindex(')')+2:].split()[19]!=str(birth):
        raise ValueError('attachment process lifetime changed')


def stamp():
    """Paired realtime/monotonic stamp; monotonic_ns compares with the gdb script."""
    import time
    return dict(unix=time.time(),monotonic_ns=time.monotonic_ns())


def _capture_prepared(controller, stop, ready=None):
    import json,time
    from pathlib import Path
    from tools.observe_native_volume_attributes import associate_images,stop_aware_debugger
    from tools.observe_bootstrap_container_result import validate_detach

    r=controller
    # Phase accounting only: no barrier, cadence or bound changes.
    phases=dict(ready=stamp(),scans=0,first_scan=None,last_negative_scan=None,first_match=None,associations=[],
                scope='watcher phases; first_match is the first scan seeing an lsd map, not exec or first mapping')
    watch_started=phases['ready']['unix']
    r.save('lsd-watcher-ready',dict(unix=watch_started,ptrace_attached=False))
    if ready is not None:ready.set()
    deadline=time.monotonic()+420
    while time.monotonic()<deadline and not stop.is_set():
        if phases['first_scan'] is None:phases['first_scan']=stamp()
        for p in r.processes():
            if p['comm']!='mldr':continue
            try:maps=Path('/proc',str(p['pid']),'maps').read_text()
            except FileNotFoundError:continue
            if '/RuntimeRoot/usr/libexec/lsd' not in maps:continue
            if not getattr(r,'USER_CONTAINER',False) and '/CoreServices.framework/CoreServices' not in maps:continue
            if phases['first_match'] is None:phases['first_match']=dict(stamp(),pid=p['pid'],birth=p['start'])
            authenticate_birth(p['pid'],p['start'])
            config=deepcopy(r.USER_CONFIG)
            from tools.observe_native_launchctl_request import memory
            association=dict(begin=stamp());phases['associations'].append(association)
            try:config,associations=associate_images(config,p['pid'],maps,lambda a,n:memory(p['pid'],a,n))
            except ValueError as error:
                association.update(end=stamp(),error=str(error))
                r.save('volume-association-pending',dict(process=p,maps=maps,error=str(error)))
                continue
            association['end']=stamp()
            r.save('volume-image-associations',associations)
            config.update(pid=p['pid'],start_ticks=p['start'],main_image=dict(suffix='/RuntimeRoot/usr/libexec/lsd',sha256=r.sha(r.RT/'usr/libexec/lsd')))
            r.save('selected-original',dict(process=p,maps=maps,image_sha256=r.sha(r.RT/'usr/libexec/lsd')))
            from tools.observe_native_launchctl_request import capture as current_capture
            r.save('volume-current-before',current_capture(p['pid']))
            r.save('volume-config',config)
            renderer=render
            if getattr(r,'USER_CONTAINER',False):
                from tools.observe_native_user_container import render as renderer
            script=r.OUT/'volume.gdb';script.write_text(renderer(config,r.ROOT))
            debugger=r.USER_DEBUGGER
            r.save('volume-attachment-interval',dict(watcher_unix=watch_started,before_attach_unix=time.time(),birth=p['start'],pid=p['pid']))
            authenticate_birth(p['pid'],p['start'])
            phases['debugger_popen']=stamp();r.save('lsd-watcher-phases',phases)
            record=stop_aware_debugger([str(debugger),'-q','-nx','-batch','-p',str(p['pid']),'-ex','thread apply all bt 24','-ex','info registers','-x',str(script)],r.OUT/'observer-stop-request.json',360,r.OUT/'volume.stdout',r.OUT/'volume.stderr',stop)
            phases['debugger_return']=stamp();r.save('lsd-watcher-phases',phases)
            r.save('volume-observer',record)
            text=(r.OUT/'volume.stdout').read_text()
            r.save('volume-detached-tasks',detached_tasks(p['pid'],p['start']))
            try:r.save('volume-current-after',current_capture(p['pid']))
            except (StopIteration,OSError) as error:r.save('volume-current-after-unavailable',dict(error=repr(error),scope='optional passive stack diagnostic'))
            status=Path('/proc',str(p['pid']),'status').read_text()
            result=json.loads(next(line.split('XSIM_REGISTRATION_RESULT ',1)[1] for line in text.splitlines() if line.startswith('XSIM_REGISTRATION_RESULT ')))
            if result['outcome'] in ('fault','bounded'):
                tracer=next(int(line.split()[1]) for line in status.splitlines() if line.startswith('TracerPid:'))
                assert record['exit_code']==0 and not result['error'] and result.get('detach') and tracer==0
                r.save('detach-validation',dict(validated=True,tracer_pid=tracer,outcome=result['outcome'],scope='detach only; registration incomplete'))
            else:r.save('detach-validation',validate_detach(text,record,status))
            if result['outcome']=='bounded':
                try:validate_detach(text,record,status)
                except ValueError as error:r.save('volume-completion-refusal',dict(error=repr(error)))
            return
        phases['scans']+=1;phases['last_negative_scan']=stamp()
        time.sleep(.1)
    r.save('lsd-watcher-phases',phases)
    r.save('missing-attachment',dict(ptrace_attached=False,processes=r.processes(),unix=time.time(),watcher_unix=watch_started))
    raise RuntimeError('original lsd CoreServices not observed')


def detached_tasks(pid,birth):
    """Check every task directly even when an optional passive stack read races."""
    from pathlib import Path
    root=Path('/proc')/str(pid)
    raw=(root/'stat').read_text()
    if raw[raw.rindex(')')+2:].split()[19]!=str(birth):raise ValueError('detach process lifetime changed')
    tasks={p.name:(p/'status').read_text() for p in (root/'task').iterdir()}
    if not tasks:raise ValueError('detach has no tasks')
    for status in tasks.values():
        tracer=next(int(s.split()[1]) for s in status.splitlines() if s.startswith('TracerPid:'))
        if tracer:raise ValueError('task remains traced')
    return dict(pid=pid,birth=str(birth),tasks=tasks,all_tracer_pid_zero=True)
