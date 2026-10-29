"""Exercise the capture against real host signals and a real fault before Apple."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ParentObserverTests(unittest.TestCase):
    def test_snapshot_only_detaches_without_consuming_signals(self):
        self.qualify(snapshot_only=True)

    def test_all_threads_signal_delivery_and_fault(self):
        self.qualify(snapshot_only=False)

    def qualify(self, snapshot_only):
        with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as d:
            root = Path(d)
            source = root/'fixture.c'
            source.write_text(r'''
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <unistd.h>
volatile sig_atomic_t count;
void h(int s){count++;}
void *worker(void *p){while(1)usleep(1000);return 0;}
int main(int argc,char **argv){
prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY,0,0,0);
signal(SIGRTMIN+1,h);signal(SIGTRAP,h);
pthread_t t;pthread_create(&t,0,worker,0);
FILE *f=fopen(argv[1],"w");fputs("ready",f);fclose(f);
while(access(argv[2],F_OK))usleep(1000);
raise(SIGRTMIN+1);__asm__ volatile("int3");
printf("handled=%d\n",count);fflush(stdout);
*(volatile int*)0=1;return 0;}
''')
            binary=root/'fixture';ready=root/'ready';go=root/'go'
            subprocess.run(['gcc','-g','-O0','-fno-omit-frame-pointer','-pthread',str(source),'-o',str(binary)],check=True,capture_output=True)
            p=subprocess.Popen([str(binary),str(ready),str(go)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                end=time.monotonic()+5
                while not ready.exists() and time.monotonic()<end:time.sleep(.01)
                self.assertTrue(ready.exists())
                raw=Path('/proc',str(p.pid),'stat').read_text()
                config=dict(starttime=raw[raw.rindex(')')+2:].split()[19],image=str(binary),sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),fixture_go=str(go),seconds=0 if snapshot_only else 8)
                result=subprocess.run(['gdb','-q','-nx','-batch','-p',str(p.pid),'-x',str(ROOT/'tools/observe_filesystem_identity_parent.py')],env={**os.environ,'XSIM_PARENT_CONFIG':json.dumps(config)},capture_output=True,text=True,timeout=20)
                self.assertEqual(result.returncode,0,result.stderr)
                row=json.loads(next(l.split(' ',1)[1] for l in result.stdout.splitlines() if l.startswith('XSIM_PARENT_RESULT ')))
                self.assertNotIn('error',row)
                self.assertEqual(row['signals'],[] if snapshot_only else ['SIGTRAP','SIGSEGV'],result.stdout)
                self.assertGreaterEqual(len(row['snapshots'][0]['threads']),2)
                self.assertIn('detached',row['detach'].lower())
                if snapshot_only:
                    go.touch()
                out,err=p.communicate(timeout=5)
                self.assertEqual(p.returncode,-11,err)
                self.assertIn(b'handled=2',out)
            finally:
                if p.poll() is None:p.kill();p.wait()
