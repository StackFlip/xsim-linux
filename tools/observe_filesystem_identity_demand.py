"""Fork, executable and terminal-outcome observation in the host debugger."""
import hashlib
from pathlib import Path


def demand_job(raw):
    return b'com.apple.launchd.peruser.1000\0' in raw


class Demand:
    def __init__(self, emit, fork_sites=None, exec_sites=None, rearm_sites=None):
        import gdb
        self.emit=emit;self.parent=gdb.selected_inferior();self.caught=False
        self.catches=[];self.seen=set();self.fork_sites=fork_sites;self.exec_sites=exec_sites;self.cloned=set();self.transition_requested=None;self.transitions={};self.rearm_sites=rearm_sites
        for cmd in ['set detach-on-fork off','set follow-fork-mode parent','set follow-exec-mode new','set schedule-multiple on','catch fork','catch vfork','catch exec','catch syscall execve execveat exit exit_group']:
            gdb.execute(cmd,to_string=True)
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
        for b in added:gdb.execute('condition %d $_inferior != %d'%(b.number,self.parent.num),to_string=True)
        self.catches.extend(added);self.transitions[child.pid]=added
        self.emit('transition_begin',identity=self.identity(child))

    def new_thread(self,event):
        child=event.inferior_thread.inferior
        if child.pid and child.pid not in self.transitions and child.num!=self.parent.num and child.num not in self.cloned:
            self.cloned.add(child.num)
            if self.fork_sites:self.fork_sites(child)

    def choose_job(self, raw):
        import gdb
        gdb.execute('set detach-on-fork '+('off' if demand_job(raw) else 'on'),to_string=True)

    def identity(self, inferior):
        p=Path('/proc',str(inferior.pid));raw=(p/'stat').read_text()
        return dict(pid=inferior.pid,birth=raw[raw.rindex(')')+2:].split()[19],stat=raw,status=(p/'status').read_text(),uid_map=(p/'uid_map').read_text(),gid_map=(p/'gid_map').read_text(),cmdline=(p/'cmdline').read_bytes().hex(),exe=str((p/'exe').resolve()),exe_sha256=hashlib.sha256((p/'exe').read_bytes()).hexdigest(),maps=(p/'maps').read_text())

    def stop(self,event):
        import gdb
        inf=gdb.selected_inferior()
        if self.transition_requested:
            child=self.transition_requested;self.transition_requested=None
            self.begin_transition(child);self.caught=True
            return
        if inf.pid and inf.pid not in self.seen:
            self.seen.add(inf.pid)
            self.emit('demand_identity',identity=self.identity(inf),before_resume=True)
        self.caught=any(b in self.catches for b in getattr(event,'breakpoints',[]))
        if not self.caught:return
        inf=gdb.selected_inferior()
        fields=dict(inferiors=[],details=dict(getattr(event,'details',{})))
        for candidate in gdb.inferiors():
            if candidate.pid:
                try:fields['inferiors'].append(self.identity(candidate))
                except OSError as e:fields['inferiors'].append(dict(pid=candidate.pid,error=str(e)))
        fields['registers']={n:int(gdb.parse_and_eval('$'+n)) for n in ['rip','orig_rax','rax','rdi','rsi','rdx']}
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
        self.emit('demand_stop',**fields)
        if inf.pid in self.transitions and fields['details'].get('reason')=='syscall-return':
            if self.rearm_sites and self.rearm_sites(inf):
                for b in self.transitions.pop(inf.pid):
                    if b.is_valid():b.delete()

        for candidate in gdb.inferiors():
            if candidate.pid and candidate.pid not in self.transitions and candidate.num!=self.parent.num and candidate.num not in self.cloned:
                self.cloned.add(candidate.num)
                if self.fork_sites:self.fork_sites(candidate)
        if fields['registers']['orig_rax'] in (59,322) and self.exec_sites:
            self.exec_sites(inf)

    def exited(self,event):
        self.emit('demand_exit',inferior=event.inferior.num,exit_code=getattr(event,'exit_code',None))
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
        for inf in gdb.inferiors():
            if inf.pid and inf.num!=self.parent.num:
                gdb.execute('inferior %d'%inf.num,to_string=True)
                self.emit('demand_detach',identity=self.identity(inf),result=gdb.execute('detach',to_string=True))
