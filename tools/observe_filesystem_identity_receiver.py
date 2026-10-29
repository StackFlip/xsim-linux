"""Bounded read-only server copy-in, queue and copy-out identity observer."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def run():
    import gdb
    c=json.loads(os.environ['XSIM_RECEIVER_CONFIG']);out=Path(c['directory'])
    inf=gdb.selected_inferior();proc=Path('/proc',str(inf.pid))
    stat=(proc/'stat').read_text()
    if stat[stat.rindex(')')+2:].split()[19]!=c['starttime']:raise ValueError('server birth changed')
    if hashlib.sha256((proc/'exe').read_bytes()).hexdigest()!=c['sha256']:raise ValueError('server image changed')
    stream=(out/'events.jsonl').open('x');breaks=[];pending={};failures=[];timer=None;events=0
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
        try:identity=dict(stat=(p/'stat').read_text(),cmdline=(p/'cmdline').read_bytes().hex(),maps=(p/'maps').read_text())
        except OSError as e:identity=dict(error=str(e))
        return dict(space=int(space),task=int(t),audit=audit,linux_pid=pid,server_process=int(process),dtape_task=int(dt),process=identity)
    def entry(space,name):
        index=name>>8
        if index>=int(space['is_table_size']):return dict(name=name,index=index,error='outside table')
        e=space['is_table'][index]
        return dict(name=name,index=index,object=int(e['ie_object']),bits=int(e['ie_bits']),generation=int(e['ie_bits'])>>24,name_generation=name&255,right_type=(int(e['ie_bits'])>>16)&31,raw=str(e))
    class BP(gdb.Breakpoint):
        def __init__(self,site,kind,context=None):
            super().__init__(site,internal=True);self.kind=kind;self.context=context;breaks.append(self)
        def stop(self):
            try:
                key=tuple(gdb.selected_thread().ptid)
                if self.context:
                    k,rsp,record=self.context
                    if key!=k or reg('rsp')!=rsp:return False
                    extra={}
                    if self.kind=='send_return':
                        port=ptr(record['port'],'ipc_port');extra['queue_after']=str(port['ip_messages'])
                    emit(self.kind,result=reg('rax'),entry=record,**extra);self.enabled=False;return False
                k=ptr(reg('rsi') if self.kind=='send' else reg('rdi'),'ipc_kmsg');h=k['ikm_header']
                mid=int(h['msgh_id'])
                if mid not in (404,418,504,518):return False
                size=int(h['msgh_size'])
                record=dict(kmsg=int(k),id=mid,header=str(h.dereference()),size=size,bytes=bytes(inf.read_memory(int(h),min(max(size,24),4096))).hex())
                if self.kind in ('copyin','copyout'):
                    space=ptr(reg('rsi'),'ipc_space');record['task']=task(space)
                    if self.kind=='copyin':
                        name=int(h['msgh_remote_port']);record['right']=entry(space,name);pending[int(k)]=record
                    else:record['send_join']=pending.get(int(k))
                else:
                    port=h['msgh_remote_port'].cast(gdb.lookup_type('struct ipc_port').pointer())
                    space=port['data']['receiver'];name=int(port['ip_messages']['data']['port']['receiver_name'])
                    record.update(port=int(port),object=str(port['ip_object']),queue=str(port['ip_messages']),receiver=task(space),receiver_right=entry(space,name),copyin=pending.get(int(k)))
                emit(self.kind,entry=record)
                if True:
                    ret=int.from_bytes(bytes(inf.read_memory(reg('rsp'),8)),'little')
                    BP('*%d'%ret,self.kind+'_return',(key,reg('rsp')+8,record))
                if events>=500:raise RuntimeError('event ceiling')
            except Exception as e:failures.append(str(e));emit('error',error=str(e));return True
            return False
    for cmd in ['set pagination off','set confirm off','set print thread-events off','handle all nostop noprint pass','handle SIGTRAP stop print nopass','handle SIGSEGV SIGBUS SIGILL stop print pass','handle SIGINT stop print nopass']:gdb.execute(cmd,to_string=True)
    try:
        for kind,name in [('copyin','ipc_kmsg_copyin'),('send','ipc_mqueue_send'),('copyout','ipc_kmsg_copyout')]:
            address=int(gdb.parse_and_eval('&'+name));emit('site',name=name,address=address,bytes=bytes(inf.read_memory(address,16)).hex());BP('*%d'%address,kind)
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
        if inf.pid:emit('detach',result=gdb.execute('detach',to_string=True))
        stream.close()

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--interrupt':time.sleep(float(sys.argv[3]));os.kill(int(sys.argv[2]),2)
    else:run()
