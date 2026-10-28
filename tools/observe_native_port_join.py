"""Read server IPC objects at qualified all-stop boundaries; never call the inferior."""
import hashlib
import json
import subprocess
from pathlib import Path
from tools.observe_native_trampoline import render as trampoline_render

SERVER_SHA='b8940fae0ffc5d261b76994967769cb6a342d1286ddbc139faeac158a73ee406'

def snapshot(kind,first,second):
    import gdb
    def ptr(address,name):return gdb.Value(address).cast(gdb.lookup_type(name).pointer())
    def audit(task):return str(task['audit_token'])
    def memory(a,n):return bytes(gdb.selected_inferior().read_memory(a,n))
    k=ptr(first if kind=='copyin' else second,'struct ipc_kmsg')
    h=k['ikm_header'];mid=int(h['msgh_id'])
    if mid not in (704,705,1023):return None
    result=dict(kind=kind,kmsg=int(k),header=str(h.dereference()),header_bytes=memory(int(h),min(int(h['msgh_size']),4096)).hex())
    if kind=='copyin':
        space=ptr(second,'struct ipc_space');name=int(h['msgh_remote_port']);index=name>>8
        result.update(space=int(space),sender_audit=audit(space['is_task']),name=name,table_size=int(space['is_table_size']))
        if index<int(space['is_table_size']):result['entry']=str(space['is_table'][index])
        return result
    port=h['msgh_remote_port'].cast(gdb.lookup_type('struct ipc_port').pointer())
    space=port['data']['receiver'];task=space['is_task'];q=port['ip_messages'];name=int(q['data']['port']['receiver_name'])
    result.update(port=int(port),object=str(port['ip_object']),queue=int(q.address),queue_state=str(q),receiver_space=int(space),receiver_audit=audit(task),receiver_name=name,receiver_entry=str(space['is_table'][name>>8]))
    threads=[];head=task['threads'];node=head['next'];offset=int(ptr(0,'struct thread')['task_threads'].address)
    result['receiver_thread_list_uninitialized']=not bool(int(node))
    for _ in range(64):
        if not int(node) or int(node)==int(head.address):break
        th=ptr(int(node)-offset,'struct thread')
        threads.append(dict(address=int(th),waitq=int(th['waitq']),wait_event=int(th['wait_event']),saved=str(th['saved']),wait_links=str(th['wait_links'])))
        node=th['task_threads']['next']
    result['receiver_threads']=threads
    return result

def render(config,source_root=None):
    s=trampoline_render(config,source_root)
    s=s.replace('def memory(a, n):','from tools.observe_native_port_join import snapshot\ndef memory(a, n):')
    return s.replace('word=word, string=string,','join=snapshot, word=word, string=string,')

def configure(image):
    image_sha=hashlib.sha256(image.read_bytes()).hexdigest()
    symbols=({'ipc_kmsg_copyin':0x188fa0,'ipc_mqueue_send':0x18d620} if image_sha==SERVER_SHA else
             {row.split()[2]:int(row.split()[0],16) for row in subprocess.check_output(['nm',str(image)],text=True).splitlines() if len(row.split())==3})
    stages={kind:dict(vm=symbols[name],once=False,capture=dict(state="join(%r,rdi,rsi)"%kind)) for kind,name in [('copyin','ipc_kmsg_copyin'),('send','ipc_mqueue_send')]}
    return dict(image=str(image),sha256=hashlib.sha256(image.read_bytes()).hexdigest(),text_vm=0,fat_offset=0,initial=list(stages),stages=stages,max_events=1000)
