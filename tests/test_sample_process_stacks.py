"""Real GDB qualification: threads, RT signal, breakpoint trap, then fault."""
import json
from pathlib import Path
import signal
import subprocess
import tempfile
import unittest
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.sample_process_stacks import identity, sample

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = r'''
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <sys/prctl.h>
volatile sig_atomic_t rt, trap;
void handler(int s){if(s==SIGTRAP)trap++;else rt++;}
void *worker(void *p){for(;;)usleep(1000);return p;}
int main(int argc,char **argv){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
pthread_t t;pthread_create(&t,0,worker,0);puts("ready");fflush(stdout);
while(access(argv[1],F_OK)) {raise(SIGRTMIN+1);__asm__("int3");usleep(10000);}
printf("signals %d %d\n",rt,trap);fflush(stdout);*(volatile int *)0=1;return 0;}
'''
class StackSamplerTests(unittest.TestCase):
    def test_signals_threads_detach_fault_and_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp);(d/'a.c').write_text(PROGRAM)
            subprocess.run(['cc','-g','-pthread',str(d/'a.c'),'-o',str(d/'a')],check=True,capture_output=True)
            child=subprocess.Popen([str(d/'a'),str(d/'finish')],stdout=subprocess.PIPE,text=True)
            try:
                self.assertEqual(child.stdout.readline().strip(),'ready')
                with self.assertRaisesRegex(RuntimeError,'identity'):sample(child.pid,'0',d/'bad',1,0)
                sample(child.pid,identity(child.pid),d/'out',3,.05)
                for p in (d/'out').glob('sample-*.json'):
                    row=json.loads(p.read_text());self.assertGreaterEqual(len(row['before']),2)
                    self.assertIn('worker',row['stdout']);self.assertEqual(row['exit_code'],0)
                status=Path(f'/proc/{child.pid}/status').read_text()
                self.assertIn('TracerPid:\t0',status)
                (d/'finish').touch();out=child.communicate(timeout=10)[0]
                self.assertEqual(child.returncode,-signal.SIGSEGV)
                values=out.split();self.assertEqual(values[0],'signals')
                self.assertGreater(int(values[1]),0);self.assertGreater(int(values[2]),0)
            finally:
                if child.poll() is None:child.kill();child.wait()
