import os
import hashlib
import json
import shutil
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from observe_display_client_fault import attach

FIXTURE = r'''
#include <signal.h>
#include <pthread.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <stdio.h>
#include <stdlib.h>
static __thread volatile sig_atomic_t rt, trap;
static void handler(int s) { if(s==SIGTRAP) trap++; else rt++; }
static void *worker(void *p) {
 for(int i=0;i<8;i++){raise(SIGRTMIN+1);raise(SIGTRAP);__asm__ volatile("int3");}
 if(rt!=8 || trap!=16) _exit(91);
 while(!access((char*)p,F_OK)) usleep(1000);
 return 0;
}
int main(int argc,char **argv) {
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);
 signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);
 while(access(argv[1],F_OK)) usleep(1000);
 pthread_t t[4];for(int i=0;i<4;i++)pthread_create(t+i,0,worker,argv[1]);
 usleep(100000);unlink(argv[1]);for(int i=0;i<4;i++)pthread_join(t[i],0);
 puts("COUNTS_OK");fflush(stdout);
 if(argc>2) __asm__ volatile("ud2");
 return 0;
}
'''

class FaultObserver(unittest.TestCase):
 def test_actual_multithreaded_signals_and_natural_fault(self):
  root=Path(__file__).resolve().parents[1]/'.cache/large/display-client-sigill-20261028-r1'
  root.mkdir(exist_ok=True)
  with tempfile.TemporaryDirectory(dir=root) as tmp:
   d=Path(tmp);(d/'fixture.c').write_text(FIXTURE)
   if shutil.which('cc'):
    subprocess.run(['cc','-g','-pthread',str(d/'fixture.c'),'-o',str(d/'fixture')],check=True,capture_output=True)
   else:
    frozen=root/'fixture-frozen'; manifest=json.loads((frozen/'manifest.json').read_text())
    self.assertEqual((frozen/'fixture.c').read_text(),FIXTURE)
    self.assertEqual(hashlib.sha256((frozen/'fixture').read_bytes()).hexdigest(),manifest['sha256'])
    shutil.copy2(frozen/'fixture',d/'fixture')
   for observed in (False,True):
    for fault in (False,True):
     gate=d/'gate'; out=d/f'{observed}-{fault}'
     p=subprocess.Popen([str(d/'fixture'),str(gate)]+(['fault'] if fault else []),stdout=subprocess.PIPE,stderr=subprocess.PIPE)
     if observed:
      import threading
      result=[]
      thread=threading.Thread(target=lambda:result.append(attach(p.pid,out)));thread.start()
      deadline=time.monotonic()+10
      while not(out/'attached.json').exists() and time.monotonic()<deadline:time.sleep(.01)
      self.assertTrue((out/'attached.json').exists())
     gate.touch()
     stdout,stderr=p.communicate(timeout=15)
     if observed:thread.join(15);self.assertEqual(result,[0])
     self.assertEqual(p.returncode,-signal.SIGILL if fault else 0,(stdout,stderr,(out/'stdout').read_text() if observed else ''))
     self.assertEqual(stdout,b'COUNTS_OK\n')
     if observed and fault:
      text=(out/'stdout').read_text();self.assertIn('ud2',text);self.assertIn('$_siginfo',text);self.assertTrue((out/'fault.json').exists())
