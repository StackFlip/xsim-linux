"""Fork, executable and terminal-outcome observation in the host debugger."""
import hashlib
import os
import signal
import subprocess
import json
import time
import traceback
from pathlib import Path


def selected_trampoline(raw):
    return raw.split(b"\0")[0] == b"launchd_sim_trampoline_tank"


def demand_job(raw):
    return b'com.apple.launchd.peruser.1000\0' in raw


class Demand:
    def __init__(self, emit, fork_sites=None, exec_sites=None, rearm_sites=None, config=None):
        import gdb
        self.config=config or {};self.controllers=[];self.handed=set();self.emit=emit;self.parent=gdb.selected_inferior();self.caught=False
        self.terminal={};self.catches=[];self.seen=set();self.fork_sites=fork_sites;self.exec_sites=exec_sites;self.cloned=set();self.transition_requested=None;self.transitions={};self.rearm_sites=rearm_sites
        for cmd in ['set detach-on-fork off','set follow-fork-mode parent','set follow-exec-mode '+('same' if self.config.get('exec_child') else 'new'),'set schedule-multiple on','catch fork','catch vfork','catch exec','catch syscall execve execveat exit exit_group']:
            gdb.execute(cmd,to_string=True)
        if self.config.get('child_syscalls') and not self.config.get('exec_child'):
            allowed={'read','recvfrom','recvmsg','sendmsg','sendto','poll','ppoll','wait4','futex'}
            names=self.config['child_syscalls']
            if not names or any(n not in allowed for n in names):raise ValueError('unsupported child syscall scope')
        if self.config.get('own_syscalls'):
            names=self.config['own_syscalls']
            if any(n not in {'recvmsg','sendmsg','poll','ppoll','read','recvfrom','sendto','futex'} for n in names):raise ValueError('unsupported own syscall scope')
            gdb.execute('catch syscall '+' '.join(names),to_string=True)
        self.catches=list(gdb.breakpoints())
        gdb.events.new_thread.connect(self.new_thread)
        gdb.events.stop.connect(self.stop)
        gdb.events.exited.connect(self.exited)

    def begin_transition(self, child):
        import gdb
        if self.exec_sites:self.exec_sites(child)
        before=set(gdb.breakpoints())
        gdb.execute('catch syscall mmap mprotect munmap',to_string=True)
        added=[b for b in gdb.breakpoints() if b not in before]
        for b in added:gdb.execute('condition %d $_inferior %s %d'%(b.number,'==' if self.config.get('exec_child') else '!=',self.parent.num),to_string=True)
        self.catches.extend(added);self.transitions[child.pid]=added
        self.emit('transition_begin',identity=self.identity(child))

    def handoff(self, child):
        """Detach a stopped child before a separate GDB installs any locations."""
        import gdb
        if child.pid in self.handed:raise RuntimeError('duplicate child handoff')
        self.handed.add(child.pid)
        identity=self.identity(child)
        directory=Path(self.config['directory'])/('exec-child-'+str(child.pid))
        directory.mkdir()
        config={**self.config,'pid':child.pid,'starttime':identity['birth'],
                'directory':str(directory),'exec_child':True,'seconds':min(100,self.config.get('seconds',100))}
        config.pop('fixture_go',None)
        (directory/'config.json').write_text(json.dumps(config,indent=2)+'\n')
        os.kill(child.pid,signal.SIGSTOP)
        # Removing all child sites also removes its return sites. Parent sites
        # remain exclusively in this controller after detach destroys child pspace.
        if self.exec_sites:self.exec_sites(child)
        gdb.execute('inferior %d'%child.num,to_string=True)
        result=gdb.execute('detach',to_string=True)
        gdb.execute('inferior %d'%self.parent.num,to_string=True)
        stdout=(directory/'gdb.stdout').open('w');stderr=(directory/'gdb.stderr').open('w')
        command=['gdb','-q','-nx','-batch','-p',str(identity['pid']),'-x',str(Path(__file__).with_name('observe_filesystem_identity_bootstrap.py'))]
        started=time.monotonic()
        process=subprocess.Popen(command,env={**os.environ,'XSIM_BOOTSTRAP_CONFIG':json.dumps(config)},stdout=stdout,stderr=stderr)
        self.controllers.append((process,directory,command,started,stdout,stderr))
        deadline=time.monotonic()+15
        while not (directory/'armed').exists():
            if process.poll() is not None or time.monotonic()>deadline:raise RuntimeError('exec child controller not armed: '+(directory/'gdb.stderr').read_text())
            time.sleep(.01)
        os.kill(identity['pid'],signal.SIGCONT)
        self.emit('exec_child_handoff',identity=identity,command=command,directory=str(directory),detach=result,parent_pid=self.parent.pid,parent_gdb_pid=os.getpid(),child_gdb_pid=process.pid,locations=[dict(number=b.number,inferior=b.inferior,locations=[dict(address=l.address,thread_groups=list(l.thread_groups)) for l in b.locations]) for b in gdb.breakpoints() if b.type==gdb.BP_BREAKPOINT])

    def child_syscalls(self,child):
        import gdb
        names=self.config.get('child_syscalls')
        if not names or self.config.get('exec_child'):return
        selected=gdb.selected_inferior()
        gdb.execute('inferior %d'%child.num,to_string=True)
        before=set(gdb.breakpoints())
        gdb.execute('catch syscall '+' '.join(names),to_string=True)
        added=[b for b in gdb.breakpoints() if b not in before]
        self.catches.extend(added)
        self.emit('child_syscall_scope',names=names,identity=self.identity(child))
        gdb.execute('inferior %d'%selected.num,to_string=True)

    def new_thread(self,event):
        child=event.inferior_thread.inferior
        if child.pid and child.pid not in self.transitions and child.num!=self.parent.num and child.num not in self.cloned:
            self.cloned.add(child.num)
            if self.fork_sites:self.fork_sites(child)
            self.child_syscalls(child)

    def choose_job(self, raw):
        import gdb
        gdb.execute('set detach-on-fork '+('off' if demand_job(raw) else 'on'),to_string=True)

    def identity(self, inferior):
        p=Path('/proc',str(inferior.pid));raw=(p/'stat').read_text()
        return dict(pid=inferior.pid,birth=raw[raw.rindex(')')+2:].split()[19],stat=raw,status=(p/'status').read_text(),uid_map=(p/'uid_map').read_text(),gid_map=(p/'gid_map').read_text(),cmdline=(p/'cmdline').read_bytes().hex(),exe=str((p/'exe').resolve()),exe_sha256=hashlib.sha256((p/'exe').read_bytes()).hexdigest(),maps=(p/'maps').read_text())

    def stop(self,event):
        started=time.monotonic()
        try:return self.capture_stop(event)
        except BaseException as error:
            import gdb
            thread=gdb.selected_thread();inf=gdb.selected_inferior()
            self.emit('error',callback='demand.stop',error=repr(error),traceback=traceback.format_exc(),
                      inferior=inf.num,pid=inf.pid,stopped_thread=list(thread.ptid) if thread else None,
                      thread_stopped=thread.is_stopped() if thread else None)
            raise
        finally:self.emit("demand_callback_cost",seconds=time.monotonic()-started)

    def capture_stop(self,event):
        import gdb
        inf=gdb.selected_inferior()
        if self.transition_requested:
            child=self.transition_requested;self.transition_requested=None
            self.handoff(child) if not self.config.get('exec_child') else self.begin_transition(child);self.caught=True
            return
        if inf.pid and inf.pid not in self.seen:
            self.seen.add(inf.pid)
            self.emit('demand_identity',identity=self.identity(inf),before_resume=True)
        self.caught=any(b in self.catches for b in getattr(event,'breakpoints',[]))
        if not self.caught:return
        inf=gdb.selected_inferior()
        fields=dict(inferior=inf.num,identity=self.identity(inf),inferiors=[],details=dict(getattr(event,'details',{})))
        for candidate in gdb.inferiors():
            if candidate.pid:
                try:
                    if self.config.get('compact_own_syscalls'):
                        proc=Path('/proc',str(candidate.pid));stat=(proc/'stat').read_text()
                        fields['inferiors'].append(dict(pid=candidate.pid,birth=stat[stat.rindex(')')+2:].split()[19],cmdline=(proc/'cmdline').read_bytes().hex(),exe=os.readlink(proc/'exe')))
                    else:fields['inferiors'].append(self.identity(candidate))
                except OSError as e:fields['inferiors'].append(dict(pid=candidate.pid,error=str(e)))
        fields['registers']={n:int(gdb.parse_and_eval('$'+n)) for n in ['rip','orig_rax','rax','rdi','rsi','rdx','r10','r8','r9']}
        if fields['registers']['orig_rax'] in (59,322):
            address=fields['registers']['rdi' if fields['registers']['orig_rax']==59 else 'rsi']
            try:
                raw=bytearray()
                for i in range(4096):
                    b=bytes(inf.read_memory(address+i,1))[0]
                    if not b:break
                    raw.append(b)
                fields['exec_path_hex']=raw.hex()
            except Exception as e:fields['exec_read_error']=str(e)
        if fields['registers']['orig_rax'] in (46,47):
            try:
                regs=fields['registers'];fd=regs['rdi'];address=regs['rsi']
                fields['socket']=dict(fd=fd,target=os.readlink('/proc/%d/fd/%d'%(inf.pid,fd)),flags=regs['rdx'],header=bytes(inf.read_memory(address,56)).hex(),backtrace='' if self.config.get('compact_own_syscalls') else gdb.execute('bt 16',to_string=True))
                raw=bytes(inf.read_memory(address,56));iov=int.from_bytes(raw[16:24],'little');count=int.from_bytes(raw[24:32],'little')
                fields['socket']['iovecs']=[]
                for i in range(min(count,4)):
                    pair=bytes(inf.read_memory(iov+i*16,16));base=int.from_bytes(pair[:8],'little');size=int.from_bytes(pair[8:],'little')
                    fields['socket']['iovecs'].append(dict(base=base,size=size,bytes=bytes(inf.read_memory(base,min(size,512))).hex()))
            except Exception as error:fields['socket_error']=str(error)
        self.emit('demand_stop',**fields)
        regs=fields['registers']
        if fields['details'].get('reason')=='syscall-entry' and (regs['orig_rax']==231 or
                (regs['orig_rax']==60 and len(inf.threads())==1)):
            self.terminal[inf.num]=fields['identity']
            if self.exec_sites:self.exec_sites(inf,reason='terminal-exit-group' if regs['orig_rax']==231 else 'terminal-last-thread-exit')
        if inf.pid in self.transitions and fields['details'].get('reason')=='syscall-return':
            if self.rearm_sites and self.rearm_sites(inf):
                for b in self.transitions.pop(inf.pid):
                    if b.is_valid():b.delete()

        for candidate in gdb.inferiors():
            if candidate.pid and candidate.pid not in self.transitions and candidate.num!=self.parent.num and candidate.num not in self.cloned:
                self.cloned.add(candidate.num)
                if self.fork_sites:self.fork_sites(candidate)
                self.child_syscalls(candidate)
        if fields['registers']['orig_rax'] in (59,322) and self.exec_sites:
            self.exec_sites(inf)

    def exited(self,event):
        self.emit('demand_exit',inferior=event.inferior.num,exit_code=getattr(event,'exit_code',None),identity=self.terminal.pop(event.inferior.num,None))
        self.caught=True

    def resume_stop(self):
        import gdb
        result=self.caught;self.caught=False
        if not gdb.selected_inferior().pid and self.parent.pid:gdb.execute('inferior %d'%self.parent.num,to_string=True)
        return result and any(i.pid for i in gdb.inferiors())

    def close(self):
        import gdb
        gdb.events.new_thread.disconnect(self.new_thread);gdb.events.stop.disconnect(self.stop);gdb.events.exited.disconnect(self.exited)
        for bp in self.catches:
            if bp.is_valid():bp.delete()
        for process,directory,command,started,stdout,stderr in self.controllers:
            try:code=process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.send_signal(signal.SIGINT)
                try:code=process.wait(timeout=10)
                except subprocess.TimeoutExpired:process.kill();code=process.wait()
            stdout.close();stderr.close()
            (directory/'receipt.json').write_text(json.dumps(dict(command=command,exit_code=code,elapsed_seconds=time.monotonic()-started,stdout_sha256=hashlib.sha256((directory/'gdb.stdout').read_bytes()).hexdigest(),stderr_sha256=hashlib.sha256((directory/'gdb.stderr').read_bytes()).hexdigest()),indent=2)+'\n')
        for inf in gdb.inferiors():
            if inf.pid and inf.num!=self.parent.num:
                gdb.execute('inferior %d'%inf.num,to_string=True)
                self.emit('demand_detach',identity=self.identity(inf),result=gdb.execute('detach',to_string=True))


def run_receive():
    """Attach only to the freshly authenticated selected receiving process."""
    import gdb
    c=json.loads(os.environ['XSIM_RECEIVE_CONFIG']);out=Path(c['directory']);inf=gdb.selected_inferior()
    stream=(out/'events.jsonl').open('x')
    def emit(kind,**fields):
        stream.write(json.dumps(dict(kind=kind,unix=time.time(),thread=list(gdb.selected_thread().ptid) if gdb.selected_thread() else None,**fields))+'\n');stream.flush()
    for cmd in ['set pagination off','set confirm off','handle all nostop noprint pass','handle SIGTRAP stop print nopass','handle SIGSEGV SIGBUS SIGILL stop print pass','handle SIGINT stop print nopass']:gdb.execute(cmd,to_string=True)
    d=Demand(emit,config=c);timer=None
    try:
        ident=d.identity(inf)
        if ident['birth']!=c['starttime'] or ident['exe_sha256']!=c['sha256']:raise ValueError('receiving identity changed')
        emit('receive_identity',identity=ident,pid_namespace=os.readlink('/proc/%d/ns/pid'%inf.pid))
        regs={n:int(gdb.parse_and_eval('$'+n)) for n in ['rip','orig_rax','rax','rdi','rsi','rdx','r10','r8','r9']}
        extra={}
        if regs['orig_rax'] in (46,47):
            extra=dict(fd_target=os.readlink('/proc/%d/fd/%d'%(inf.pid,regs['rdi'])),header=bytes(inf.read_memory(regs['rsi'],56)).hex())
        emit('receive_attach',selection_to_attach_seconds=time.time()-c['selected_unix'] if 'selected_unix' in c else None,registers=regs,backtrace=gdb.execute('bt 24',to_string=True),**extra)
        (out/'armed').touch()
        if c.get('fixture_go'):Path(c['fixture_go']).touch()
        timer=subprocess.Popen(['python3',str(Path(__file__).resolve()),'--interrupt',str(os.getpid()),str(c['seconds'])])
        resume='continue'
        while inf.pid:
            gdb.execute(resume)
            if d.resume_stop():resume='continue';continue
            if not inf.pid:break
            sig=int(gdb.parse_and_eval('$_siginfo.si_signo'));emit('signal',signal=sig)
            if sig!=5:break
            resume='signal SIGTRAP'
    except BaseException as error:emit('error',error=repr(error))
    finally:
        if timer:timer.terminate();timer.wait()
        d.close()
        if inf.pid:emit('detach',identity=d.identity(inf),result=gdb.execute('detach',to_string=True))
        stream.close()

if __name__=='__main__':
    import sys
    if len(sys.argv)>1 and sys.argv[1]=='--interrupt':time.sleep(float(sys.argv[3]));os.kill(int(sys.argv[2]),2)
    else:run_receive()
