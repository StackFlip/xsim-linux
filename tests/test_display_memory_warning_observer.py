import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from observe_display_memory_warning import attach

FIXTURE=r'''
#include <signal.h>
#include <pthread.h>
#include <unistd.h>
#include <sys/prctl.h>
#include <stdio.h>
#include <fcntl.h>
static __thread volatile sig_atomic_t rt,trap;
static void handler(int s){if(s==SIGTRAP)trap++;else rt++;}
static void *worker(void*p){for(int i=0;i<8;i++){raise(SIGRTMIN+1);raise(SIGTRAP);__asm__ volatile("int3");}if(rt!=8||trap!=16)_exit(91);return 0;}
int main(int argc,char**argv){prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);signal(SIGRTMIN+1,handler);signal(SIGTRAP,handler);while(access(argv[1],F_OK))usleep(1000);pthread_t t[4];for(int i=0;i<4;i++)pthread_create(t+i,0,worker,0);for(int i=0;i<4;i++)pthread_join(t[i],0);int fd=open(argv[2],O_RDONLY);if(fd<0)return 92;usleep(100000);close(fd);puts("COUNTS_OK");fflush(stdout);if(argc>3)__asm__ volatile("ud2");return 0;}
'''

class MemoryObserver(unittest.TestCase):
 def test_signals_fault_normal_detach_and_echild(self):
  root=Path('/mnt/DATA/xsim-linux-cache/display-memory-warning-staging-20261028-r1');root.mkdir(exist_ok=True)
  with tempfile.TemporaryDirectory(dir=root) as tmp:
   d=Path(tmp);(d/'fixture.c').write_text(FIXTURE)
   if shutil.which('cc'):
    subprocess.run(['cc','-pthread',str(d/'fixture.c'),'-o',str(d/'fixture')],check=True,capture_output=True)
   else:
    frozen=root/'fixture-frozen';self.assertEqual((frozen/'fixture.c').read_text(),FIXTURE)
    self.assertEqual(hashlib.sha256((frozen/'fixture').read_bytes()).hexdigest(),json.loads((frozen/'manifest.json').read_text())['sha256']);shutil.copy2(frozen/'fixture',d/'fixture')
   for observed,detach in ((False,False),(True,False),(True,True)):
    for fault in (False,True):
     gate=d/f'gate-{observed}-{detach}-{fault}';out=d/(gate.name+'-out');leaf=d/'memory_warning_simulation';leaf.touch()
     target=subprocess.Popen([str(d/'fixture'),str(gate),str(leaf)]+(['fault'] if fault else []),stdout=subprocess.PIPE)
     if observed:
      observer=subprocess.Popen([sys.executable,'-B','-c', 'import sys;sys.path.insert(0,sys.argv[1]);from observe_display_memory_warning import attach;raise SystemExit(attach(int(sys.argv[2]),sys.argv[3],float(sys.argv[4])))',str(Path(__file__).resolve().parents[1]/'tools'),str(target.pid),str(out),'.2' if detach else '10'])
      deadline=time.monotonic()+5
      while not(out/'attached.json').exists() and time.monotonic()<deadline:time.sleep(.01)
      self.assertTrue((out/'attached.json').exists())
      if detach:self.assertEqual(observer.wait(timeout=5),0)
     gate.touch();stdout,_=target.communicate(timeout=10)
     self.assertEqual(target.returncode,-signal.SIGILL if fault else 0);self.assertEqual(stdout,b'COUNTS_OK\n')
     if observed:
      self.assertEqual(observer.wait(timeout=10),0);receipt=json.loads((out/'command.json').read_text());self.assertTrue(receipt['echild']);self.assertEqual(receipt['reaped'],[])
      if not detach:
       self.assertIn('memory_warning_simulation',(out/'syscalls.log').read_text());self.assertTrue((out/'opened-objects.json').exists())

class Staging(unittest.TestCase):
 def test_missing_transaction_restores_parent_times(self):
  from run_display_ls_client import memory_warning_transaction
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/display-memory-warning-staging-20261028-r1') as tmp:
   d=Path(tmp);data=d/'data';data.mkdir();out=d/'out';out.mkdir();before=data.stat()
   memory_warning_transaction(data,out)
   leaf=data/'var/run/memory_warning_simulation';self.assertEqual(leaf.read_bytes(),b'');self.assertEqual(leaf.stat().st_mode&0o777,0o644)
   memory_warning_transaction(data,out,restore=True)
   self.assertFalse((data/'var').exists());self.assertEqual(data.stat().st_mtime_ns,before.st_mtime_ns)
 def test_existing_bytes_and_metadata_retained(self):
  from run_display_ls_client import memory_warning_transaction
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/display-memory-warning-staging-20261028-r1') as tmp:
   d=Path(tmp);data=d/'data';leaf=data/'var/run/memory_warning_simulation';leaf.parent.mkdir(parents=True);leaf.write_bytes(b'prior');leaf.chmod(0o600);out=d/'out';out.mkdir();before=leaf.stat()
   memory_warning_transaction(data,out);memory_warning_transaction(data,out,restore=True)
   after=leaf.stat();self.assertEqual((after.st_mode,after.st_uid,after.st_gid,after.st_mtime_ns,after.st_atime_ns),(before.st_mode,before.st_uid,before.st_gid,before.st_mtime_ns,before.st_atime_ns));self.assertEqual(leaf.read_bytes(),b'prior')

class LateReadiness(unittest.TestCase):
 def test_foundation_marker_gate(self):
  from observe_display_memory_warning import registration_loading_ready
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache/display-memory-warning-staging-20261028-r1') as tmp:
   target=str(Path(tmp)/'client');self.assertFalse(registration_loading_ready(target))
   log=Path(tmp)/'client-main.log';log.write_bytes(b'client_main_enter\n');self.assertFalse(registration_loading_ready(target))
   log.write_bytes(b'foundation_load_return=0x123 error=none\n');self.assertTrue(registration_loading_ready('/Volumes/SystemRoot'+target))
