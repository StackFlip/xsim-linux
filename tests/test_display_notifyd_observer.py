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
from observe_display_notifyd import attach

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

class NotifydObserver(unittest.TestCase):
 def test_signals_fault_normal_detach_and_echild(self):
  root=Path('/mnt/DATA/xsim-linux-cache/display-notifyd-checkin-20261028-r1');root.mkdir(exist_ok=True)
  with tempfile.TemporaryDirectory(dir=root) as tmp:
   d=Path(tmp);(d/'fixture.c').write_text(FIXTURE)
   if shutil.which('cc'):
    subprocess.run(['cc','-pthread',str(d/'fixture.c'),'-o',str(d/'fixture')],check=True,capture_output=True)
   else:
    frozen=Path('/mnt/DATA/xsim-linux-cache/display-memory-warning-staging-20261028-r1/fixture-frozen');self.assertEqual((frozen/'fixture.c').read_text(),FIXTURE)
    self.assertEqual(hashlib.sha256((frozen/'fixture').read_bytes()).hexdigest(),json.loads((frozen/'manifest.json').read_text())['sha256']);shutil.copy2(frozen/'fixture',d/'fixture')
   for observed,detach in ((False,False),(True,False),(True,True),(True,'timeout')):
    for fault in (False,True):
     gate=d/f'gate-{observed}-{detach}-{fault}';out=d/(gate.name+'-out');leaf=d/'memory_warning_simulation';leaf.touch()
     target=subprocess.Popen([str(d/'fixture'),str(gate),str(leaf)]+(['fault'] if fault else []),stdout=subprocess.PIPE)
     if observed:
      observer=subprocess.Popen([sys.executable,'-B','-c', 'import sys;sys.path.insert(0,sys.argv[1]);from observe_display_notifyd import attach;raise SystemExit(attach(int(sys.argv[2]),sys.argv[3],float(sys.argv[4])))',str(Path(__file__).resolve().parents[1]/'tools'),str(target.pid),str(out),'.2' if detach=='timeout' else '10'])
      deadline=time.monotonic()+5
      while not(out/'attached.json').exists() and time.monotonic()<deadline:time.sleep(.01)
      self.assertTrue((out/'attached.json').exists())
      if detach:
       if detach!='timeout':(out.parent/'stop').touch()
       self.assertEqual(observer.wait(timeout=5),0)
       if detach!='timeout':(out.parent/'stop').unlink()
     gate.touch();stdout,_=target.communicate(timeout=10)
     self.assertEqual(target.returncode,-signal.SIGILL if fault else 0);self.assertEqual(stdout,b'COUNTS_OK\n')
     if observed:
      self.assertEqual(observer.wait(timeout=10),0);receipt=json.loads((out/'command.json').read_text());self.assertTrue(receipt['echild']);self.assertEqual(receipt['reaped'],[])
      if not detach:
       self.assertIn(''.join('\\x%02x'%b for b in b'memory_warning_simulation'),(out/'syscalls.log').read_text());self.assertIn('exited with 0' if not fault else 'SIGILL',(out/'syscalls.log').read_text())

class StartupGate(unittest.TestCase):
 def test_exact_actor_and_operation(self):
  from observe_display_notifyd import mach_startup_ready
  self.assertTrue(mach_startup_ready('Received call #38 (dserver_callnum_mach_msg_overwrite) from PID 123 (81), TID 123 (81)',123))
  self.assertFalse(mach_startup_ready('Received call #38 (dserver_callnum_mach_msg_overwrite) from PID 1234 (81)',123))
  self.assertFalse(mach_startup_ready('Received call #39 (dserver_callnum_mach_port_deallocate) from PID 123 (81)',123))

class MappedSelection(unittest.TestCase):
 def test_rewritten_argv_requires_canonical_executable_mapping(self):
  from run_display_ls_client import MainSpec, mapped_main_spec, PendingMain
  from dataclasses import replace
  canonical=Path('/proc/self/exe').resolve()
  executable=[l.split() for l in Path('/proc/self/maps').read_text().splitlines() if 'x' in l.split()[1] and l.split()[-1]==str(canonical)][0]
  spec=MainSpec(str(canonical),'unused','unused',('deliberately-wrong',),'unused',file_offset=int(executable[2],16))
  self.assertEqual(mapped_main_spec(os.getpid(),spec).argv0,(os.fsdecode(Path('/proc/self/cmdline').read_bytes().split(b'\0')[0]),))
  with self.assertRaises(PendingMain):mapped_main_spec(os.getpid(),replace(spec,path='/dev/null'))

class LsdSelection(unittest.TestCase):
 def test_original_lsd_pin_and_uuid(self):
  import struct
  from observe_display_notifyd import lsd_spec
  with tempfile.TemporaryDirectory() as tmp:
   rt=Path(tmp);image=rt/'usr/libexec/lsd';image.parent.mkdir(parents=True)
   data=bytearray(16440);struct.pack_into('<I',data,16400,1)
   struct.pack_into('<II',data,16416,27,24);data[16424:16440]=bytes(range(16))
   image.write_bytes(data);spec=lsd_spec(rt,'loader-pin')
   self.assertEqual(spec.path,str(image));self.assertEqual(spec.uuid,bytes(range(16)).hex())
   self.assertEqual(spec.sha256,'c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1')
   self.assertEqual(spec.loader_sha256,'loader-pin')
   self.assertTrue(spec.argv0[0].endswith('/usr/libexec/lsd'))

class LsdJobSelection(unittest.TestCase):
 def test_exact_job_and_proxy(self):
  from observe_display_notifyd import lsd_job_argv
  self.assertTrue(lsd_job_argv(b'xpcproxy_sim\0com.apple.lsd\0'))
  self.assertTrue(lsd_job_argv(b'/overlay/xpcproxy_sim\0com.apple.lsd\0\0'))
  for value in (b'xpcproxy_sim\0com.apple.lsd.mapdb\0',b'xpcproxy_sim\0com.apple.notifyd\0',b'other\0com.apple.lsd\0',b'xpcproxy_sim'):
   self.assertFalse(lsd_job_argv(value))


class PassiveHandoff(unittest.TestCase):
 def test_requires_same_authenticated_lifetime(self):
  from observe_display_notifyd import passive_auth_ready
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'capture.json'
   self.assertFalse(passive_auth_ready(p,42,'new'))
   p.write_text(json.dumps(dict(records=[dict(pid=42,birth='old')])))
   self.assertFalse(passive_auth_ready(p,42,'new'))
   p.write_text(json.dumps(dict(records=[dict(pid=42,birth='new')])))
   self.assertTrue(passive_auth_ready(p,42,'new'))


class ContainerSelection(unittest.TestCase):
 def test_passive_manager_generation(self):
  from observe_display_notifyd import passive_auth_ready
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'summary.json'
   p.write_text(json.dumps(dict(authenticated={'42-new':dict(pid=42,birth='new')})))
   self.assertTrue(passive_auth_ready(p,42,'new'))
   self.assertFalse(passive_auth_ready(p,42,'old'))
 def test_exact_original_manager_spec(self):
  import struct
  from observe_display_notifyd import container_spec
  with tempfile.TemporaryDirectory() as tmp:
   rt=Path(tmp);p=rt/'usr/libexec/containermanagerd_system';p.parent.mkdir(parents=True)
   data=bytearray(16440);struct.pack_into('<I',data,16400,1);struct.pack_into('<II',data,16416,27,24);data[16424:16440]=bytes(range(16));p.write_bytes(data)
   spec=container_spec(rt,'loader')
   self.assertEqual(spec.sha256,hashlib.sha256(data).hexdigest());self.assertEqual(spec.uuid,bytes(range(16)).hex())
   self.assertEqual(spec.loader_sha256,'loader');self.assertTrue(spec.argv0[0].endswith('/containermanagerd_system'))

 def test_exact_original_preferences_spec(self):
  import struct
  from observe_display_notifyd import container_spec
  with tempfile.TemporaryDirectory() as tmp:
   rt=Path(tmp);p=rt/'usr/sbin/cfprefsd';p.parent.mkdir(parents=True)
   data=bytearray(16440);struct.pack_into('<I',data,16400,1);struct.pack_into('<II',data,16416,27,24);data[16424:16440]=bytes(range(16));p.write_bytes(data)
   spec=container_spec(rt,'loader','usr/sbin/cfprefsd')
   self.assertEqual(spec.sha256,hashlib.sha256(data).hexdigest())
   self.assertEqual(spec.uuid,bytes(range(16)).hex())
   self.assertTrue(spec.argv0[0].endswith('/usr/sbin/cfprefsd'))
   self.assertIn('cfprefsd',spec.argv0)

class SpringBoardCaptureBudget(unittest.TestCase):
 def test_one_attachment_even_when_two_authenticated_generations_are_present(self):
  for refusal in (False,True):
   with self.subTest(refusal=refusal):self.capture(refusal)
 def capture(self,refusal):
  from unittest.mock import patch,Mock
  import observe_display_notifyd as watcher
  import run_display_ls_client as client
  from tools import observe_display_container_error as error
  with tempfile.TemporaryDirectory(dir='/mnt/DATA/xsim-linux-cache') as tmp:
   out=Path(tmp)/'capture';child=subprocess.Popen(['sleep','10'])
   try:
    roots=Mock();roots.iterdir.return_value=[Path('/proc')/str(os.getpid()),Path('/proc')/str(child.pid)]
    path=lambda value:roots if value=='/proc' else Path(value)
    spec=Mock();spec.argv0=['/original/SpringBoard'];spec.loader_sha256='loader'
    with patch.object(watcher,'Path',side_effect=path),patch.object(watcher,'identity',side_effect=lambda pid:dict(pid=pid,birth=str(pid))),patch.object(watcher,'container_spec',return_value=spec),patch.object(watcher,'passive_auth_ready',return_value=True),patch.object(client,'digest_file',return_value='hash'),patch.object(client,'mapped_main_spec',return_value=spec),patch.object(client,'authenticate',side_effect=lambda pid,*a:dict(pid=pid,birth=str(pid))),patch.object(client,'executed_environment',return_value={}),patch.object(error,'config',return_value={}),patch.object(error,'dependencies_mapped',return_value=True),patch.object(error,'attach',return_value=0,side_effect=RuntimeError('controlled attachment refusal') if refusal else None) as attach,patch.object(sys,'argv',['observer','--service','springboard','--container-error','--output',str(out)]):
     watcher.main()
    attach.assert_called_once();self.assertEqual(attach.call_args.args[0],os.getpid());self.assertTrue((out/'stop').exists());self.assertEqual(len(json.loads((out/'receipt.json').read_text())['lifetimes']),1)
   finally:child.terminate();child.wait()
