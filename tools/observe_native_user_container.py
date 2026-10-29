"""Stage one lsd debugger from userContainerURL through its current RPCs."""
from copy import deepcopy
from tools.observe_native_launchctl_reply import configure as transport_config

HELPERS = r'''
user_pending={}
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
def user_enter(r):
    key=user_key()
    entry=dict(lifetime=key,options=r['rsi'],send_size=r['rdx'],receive_size=r['rcx'],
        receive_port=r['r8'],receive_address=word(r['rsp']+16) or r['rdi'],
        caller=word(r['rsp']),caller_code=opaque(word(r['rsp']),32),entry_rsp=r['rsp'],frames=user_frames(),frame_pointers=user_chain(r),
        packet=packet(memory,r['rdi'],r['rdx']) if r['rsi'] & 1 else None,
        backtrace=gdb.execute('bt 32',to_string=True))
    user_pending[key]=entry
    return entry
def user_leave(r):
    entry=user_pending.pop(user_key(),None)
    return dict(entry=entry,raw_result=r['rax'],
        response=packet(memory,entry['receive_address'],entry['receive_size'])
            if entry and r['rax']==0 and entry['options'] & 2 else None,
        backtrace=gdb.execute('bt 32',to_string=True))
def user_wait():
    return dict(tasks=user_tasks(),frames=user_frames(),pending=list(user_pending.values()),backtrace=gdb.execute('thread apply all bt 32',to_string=True))
'''

def configure(original,kernel):
    config=deepcopy(original);transport=transport_config(kernel)
    config['initial']=['user_entry'];config['max_events']=12000
    stages=config['stages']
    for name,source,helper in [('user_rpc_entry','entry','user_enter(r)'),('user_rpc_return','return','user_leave(r)')]:
        stages[name]=dict(transport['stages'][source],image='provider',selected_only=True,capture=dict(transport=helper))
    for name,source in [('readiness_rpc_entry','user_rpc_entry'),('readiness_rpc_return','user_rpc_return')]:
        stages[name]=deepcopy(stages[source]);stages[name]['selected_only']=False
    stages['user_entry'].setdefault('remove',[]).extend(['readiness_rpc_entry','readiness_rpc_return'])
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
    return result

def render(config,source_root=None):
    from tools.observe_native_volume_attributes import render as volume_render
    script=volume_render(config,source_root)
    script=script.replace('def memory(a, n):',
        'from tools.observe_native_trampoline import packet\n'+HELPERS+'\ndef memory(a, n):')
    script=script.replace('word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist,',
        'word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist, user_enter=user_enter, user_leave=user_leave, user_wait=user_wait, user_key=user_key,')
    script=script.replace("    if gdb.selected_inferior().pid:\n","    if gdb.selected_inferior().pid:\n        state['final_user_wait']=user_wait()\n        state['end_unix']=time.time()\n        state['end_maps']=pathlib.Path('/proc/%d/maps'%pid).read_text()\n")
    script=script.replace("row = dict(kind=kind, unix_time=", "row = dict(lifetime=user_key(), kind=kind, unix_time=")
    return script.replace("state['elapsed_seconds']=time.monotonic()-started", "state['user_pending']=list(user_pending.values())\n    state['elapsed_seconds']=time.monotonic()-started")
