set pagination off
set confirm off
set print thread-events off
handle SIG34 SIG35 SIGCHLD SIGUSR1 SIGUSR2 SIGPIPE SIGALRM SIGWINCH nostop noprint pass
handle SIGTRAP nostop noprint nopass
handle SIGSEGV SIGBUS SIGILL SIGABRT stop print pass
python
import gdb, os, pathlib
class Trace(gdb.Breakpoint):
    def stop(self):
        print('XSIM_KERNEL_TRACE ' + self.location + ' argument=' + str(gdb.parse_and_eval('$rdi')), flush=True)
        if self.location in ('dtape_thread_dying','dtape_sync_ipc_thread_dying'):
            print('XSIM_KERNEL_TRACE_THREAD_ID ' + str(gdb.parse_and_eval('((dtape_thread_t *)$rdi)->xnu_thread.thread_id')), flush=True)
        gdb.execute('bt 4')
        return False
for symbol in os.environ.get('XSIM_KERNEL_FAULT_TRACE', '').split(','):
    if symbol:
        Trace(symbol, internal=True)
go = os.environ.get('XSIM_KERNEL_FAULT_GO')
if go:
    pathlib.Path(go).touch()
print('XSIM_KERNEL_FAULT_OBSERVER_READY', flush=True)
try:
    gdb.execute('continue')
except KeyboardInterrupt:
    print('XSIM_KERNEL_FAULT_BOUNDED_INTERRUPT', flush=True)
gdb.execute('info registers')
gdb.execute('thread apply all bt')
gdb.execute('detach')
end
