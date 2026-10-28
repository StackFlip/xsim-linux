"""Stage one lsd debugger from userContainerURL through its current RPCs."""
from copy import deepcopy
from tools.observe_native_launchctl_reply import configure as transport_config

HELPERS = r'''
user_pending={}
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
        caller=word(r['rsp']),caller_code=opaque(word(r['rsp']),32),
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
    return dict(pending=list(user_pending.values()),backtrace=gdb.execute('thread apply all bt 32',to_string=True))
'''

def configure(original,kernel):
    config=deepcopy(original);transport=transport_config(kernel)
    config['initial']=['user_entry'];config['max_events']=12000
    stages=config['stages']
    for name,source,helper in [('user_rpc_entry','entry','user_enter(r)'),('user_rpc_return','return','user_leave(r)')]:
        stages[name]=dict(transport['stages'][source],image='provider',selected_only=True,capture=dict(transport=helper))
    stages['user_entry']['capture']['backtrace']='user_wait()'
    stages['user_entry']['static_add']=['user_rpc_entry','user_rpc_return','user_path']
    stages['user_outer_return']['capture']['backtrace']='user_wait()'
    stages['user_outer_return']['remove']=['user_path','user_rpc_entry','user_rpc_return']
    stages['user_outer_return']['static_add']=['call']
    return config

def render(config,source_root=None):
    from tools.observe_native_volume_attributes import render as volume_render
    script=volume_render(config,source_root)
    script=script.replace('def memory(a, n):',
        'from tools.observe_native_trampoline import packet\n'+HELPERS+'\ndef memory(a, n):')
    script=script.replace('word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist,',
        'word=word, string=string, opaque=opaque, slide=slide, attrlist=attrlist, user_enter=user_enter, user_leave=user_leave, user_wait=user_wait,')
    script=script.replace("    if gdb.selected_inferior().pid:\n","    if gdb.selected_inferior().pid:\n        state['final_user_wait']=user_wait()\n")
    return script.replace("state['elapsed_seconds']=time.monotonic()-started", "state['user_pending']=list(user_pending.values())\n    state['elapsed_seconds']=time.monotonic()-started")
