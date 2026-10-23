set pagination off
set confirm off
set print thread-events off
handle SIG34 SIG35 SIGCHLD SIGUSR1 SIGUSR2 SIGPIPE SIGALRM SIGWINCH nostop noprint pass
handle SIGTRAP nostop noprint nopass
handle SIGSEGV SIGBUS SIGILL SIGABRT stop print pass
python
import gdb, os, pathlib
class Inject(gdb.Breakpoint):
    injected = False
    def stop(self):
        if int(gdb.parse_and_eval('semaphore->port')) == 0:
            return False
        if not self.injected:
            print('XSIM_SEMAPHORE_CONTROLLED_INJECTION before=' + str(gdb.parse_and_eval('wait_result')), flush=True)
            gdb.execute('set var wait_result = -1')
            self.injected = True
            print('XSIM_SEMAPHORE_CONTROLLED_INJECTION after=' + str(gdb.parse_and_eval('wait_result')), flush=True)
        return False
Inject('semaphore_convert_wait_result', internal=True)
go = os.environ.get('XSIM_SEMAPHORE_INJECT_GO')
if go:
    pathlib.Path(go).touch()
print('XSIM_SEMAPHORE_INJECT_READY', flush=True)
try:
    gdb.execute('continue')
except KeyboardInterrupt:
    print('XSIM_SEMAPHORE_INJECT_BOUNDED_INTERRUPT', flush=True)
gdb.execute('info registers')
gdb.execute('thread apply all bt 12')
gdb.execute('detach')
end
