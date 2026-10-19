"""Actual fault observer must pass ordinary signals before owned attaches."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]


class KernelServerFaultObserverTests(unittest.TestCase):
    def test_signals_trap_and_fault(self):
        container = os.environ.get('XSIM_OBSERVER_TEST_CONTAINER', 'xsim-native')
        prefix = [] if shutil.which('gdb') else ['docker', 'exec', '--user', 'root', container]
        with tempfile.TemporaryDirectory(dir=ROOT/'.cache/large') as directory:
            work = Path(directory).resolve()
            observer = work/'observer.gdb'
            observer.write_bytes((ROOT/'tools/kernel_server_fault_observer.gdb').read_bytes())
            source, binary, ready, go = [work/x for x in ('fixture.c', 'fixture', 'ready', 'go')]
            source.write_text(r'''
#include <signal.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
static void ordinary(int signal) {(void)signal;puts("ordinary");}
__attribute__((noinline)) void trace_marker(void) {puts("trace-marker");}
int main(int argc,char **argv) {
 (void)argc;setbuf(stdout,NULL);prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
 signal(SIGRTMIN+1,ordinary);FILE *f=fopen(argv[1],"w");fprintf(f,"%d",getpid());fclose(f);
 while(access(argv[2],F_OK))usleep(1000);
 raise(SIGRTMIN+1);__asm__ volatile("int3");puts("survived-trap");trace_marker();
 *(volatile int *)0=1;return 0;
}
''')
            subprocess.run(['gcc','-g','-O0','-static',str(source),'-o',str(binary)],check=True)
            target = subprocess.Popen([*prefix,str(binary),str(ready),str(go)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                deadline = time.monotonic()+5
                while not ready.exists() and time.monotonic()<deadline:
                    time.sleep(.01)
                self.assertTrue(ready.exists())
                env = dict(os.environ, XSIM_KERNEL_FAULT_GO=str(go),XSIM_KERNEL_FAULT_TRACE='trace_marker')
                debugger = prefix if not prefix else [*prefix[:2], '--env','XSIM_KERNEL_FAULT_GO='+str(go),'--env','XSIM_KERNEL_FAULT_TRACE=trace_marker', *prefix[2:]]
                result = subprocess.run([*debugger,'gdb','-nx','-q','-batch','-p',ready.read_text(),'-x',str(observer)],env=env,text=True,capture_output=True,timeout=15)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                self.assertIn('received signal SIGSEGV',result.stdout)
                self.assertIn('main',result.stdout)
                self.assertIn('XSIM_KERNEL_TRACE trace_marker',result.stdout)
                stdout, stderr = target.communicate(timeout=5)
                self.assertIn('ordinary',stdout,stderr)
                self.assertIn('survived-trap',stdout,stderr)
            finally:
                if target.poll() is None:
                    if prefix and ready.exists():
                        subprocess.run([*prefix,'kill','-KILL',ready.read_text()],capture_output=True)
                    target.kill();target.communicate()
                target.stdout.close();target.stderr.close()
