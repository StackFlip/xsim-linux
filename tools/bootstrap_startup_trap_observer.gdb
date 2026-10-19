set pagination off
set confirm off
set print thread-events off
handle SIG34 SIG35 SIGCHLD SIGUSR1 SIGUSR2 SIGPIPE SIGALRM SIGWINCH nostop noprint pass
handle SIGTRAP stop print nopass
handle SIGSEGV SIGBUS SIGILL SIGABRT stop print pass
handle SIGINT stop print nopass
python
import gdb,json,pathlib,struct,time
state=dict(outcome='incomplete',started_unix_time=time.time(),signals_only=True,
           armed_breakpoint_count=len(gdb.breakpoints() or []),preserves_sigtrap=True,
           trap_observations=[],signal=None)
def capture(command):
    try:return gdb.execute(command,to_string=True)
    except gdb.error as error:return 'GDB capture error: '+str(error)
def frame_chains():
    inferior=gdb.selected_inferior();selected=gdb.selected_thread();result=[]
    for thread in inferior.threads():
        row=dict(thread=list(thread.ptid),frames=[])
        try:
            thread.switch();registers={name:int(gdb.parse_and_eval('$'+name)) for name in ('rip','rsp','rbp')};row['registers']=registers
            fp=registers['rbp']
            for unused in range(32):
                nxt,pc=struct.unpack('<QQ',bytes(inferior.read_memory(fp,16)));row['frames'].append(dict(fp=fp,next_fp=nxt,pc=pc))
                if nxt<=fp or nxt-fp>1048576:break
                fp=nxt
        except Exception as error:row['error']=str(error)
        result.append(row)
    if selected and selected.is_valid():selected.switch()
    return result
def snapshot(signal):
    inferior=gdb.selected_inferior();root=pathlib.Path('/proc')/str(inferior.pid)
    result=dict(signal=signal,unix_time=time.time(),rip=int(gdb.parse_and_eval('$pc')),
                faulting_thread=list(gdb.selected_thread().ptid),maps=(root/'maps').read_text(),
                siginfo=capture('p $_siginfo'),registers=capture('info registers'),
                instruction_bytes=capture('x/32bx $pc-16'),instructions=capture('x/12i $pc-16'),
                final_stacks=capture('thread apply all bt 20'),final_frame_chains=frame_chains())
    result['final_maps']=result['maps'];return result
current_signal=None
def stopped(event):
    global current_signal
    current_signal=getattr(event,'stop_signal',None)
    # GDB reports an unregistered x86 int3 as a plain StopEvent on this
    # version. Read its real Linux siginfo rather than losing the trap.
    if current_signal is None:
        try:
            if int(gdb.parse_and_eval('$_siginfo.si_signo'))==5:current_signal='SIGTRAP'
        except gdb.error:pass
def exited(event):
    state['inferior_exit']=dict(exit_code=getattr(event,'exit_code',None),unix_time=time.time())
gdb.events.stop.connect(stopped);gdb.events.exited.connect(exited)
try:
    print('XSIM_TRAP_OBSERVER_ARMED',flush=True)
    resume='continue'
    while gdb.selected_inferior().pid:
        current_signal=None;command=resume;resume='continue';gdb.execute(command);state['signal']=current_signal
        if not gdb.selected_inferior().pid:break
        if current_signal=='SIGTRAP':
            item=snapshot('SIGTRAP');state['trap_observations'].append(item)
            print('XSIM_TRAP_SNAPSHOT '+json.dumps(item),flush=True)
            # Deliver only the captured application signal explicitly. Keeping
            # GDB's internal breakpoint/step traps at nopass avoids redelivery.
            if len(state['trap_observations'])>=32:
                state.update(outcome='trap-limit-observed',reason='bounded-trap-count');break
            resume='signal SIGTRAP'
            continue
        if current_signal in ('SIGSEGV','SIGBUS','SIGILL','SIGABRT'):
            state.update(snapshot(current_signal));state.update(outcome='fault-observed',reason='original-fault-stop');break
        if current_signal=='SIGINT':
            state.update(snapshot(current_signal));state.update(outcome='stall-observed',reason='bounded-observation-interrupt');break
    if state['outcome']=='incomplete':
        state.update(outcome='trap-exit-observed' if state['trap_observations'] else 'process-exited',reason='process-exited-after-trap' if state['trap_observations'] else 'process-exited-without-trap')
except Exception as error:
    state['reason']='observer-error: '+repr(error)
finally:
    if gdb.selected_inferior().pid:
        # Preserve signal delivery on detach too. A bounded SIGINT is the
        # observer's control signal, so only natural fatal/trap stops are passed.
        if current_signal in ('SIGTRAP','SIGSEGV','SIGBUS','SIGILL','SIGABRT'):
            state['signal_delivery_on_detach']=current_signal
            capture('queue-signal '+current_signal)
        state['detach']=capture('detach')
    gdb.events.stop.disconnect(stopped);gdb.events.exited.disconnect(exited)
    state['elapsed_seconds']=time.time()-state['started_unix_time']
    print('XSIM_FAULT_RESULT '+json.dumps(state),flush=True)
end
