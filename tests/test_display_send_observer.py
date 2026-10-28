import hashlib
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from observe_display_send import Capture, tracers, pending_registration
from run_display_owned_server import identity
ROOT=Path('/mnt/DATA/xsim-linux-cache/display-registration-send-20261028-r1')
FIXTURE=r'''
#define _GNU_SOURCE
#include <sys/uio.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <unistd.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <pthread.h>
static void *worker(void *unused){for(;;)usleep(1000);return unused;}
static volatile sig_atomic_t rt,trap;
static void h(int s){if(s==SIGTRAP)trap++;else rt++;}
int main(int argc,char**argv){
 prctl(PR_SET_PTRACER,PR_SET_PTRACER_ANY);
 signal(SIGRTMIN+1,h);signal(SIGTRAP,h);
 pthread_t workers[3];
 for(int i=0;i<3;i++)if(pthread_create(&workers[i],0,worker,0))return 10;
 puts("READY");fflush(stdout);
 while(access(argv[1],F_OK))usleep(1000);
 int sv[2];char request[56]={38},received[56]={0};
 if(socketpair(AF_UNIX,SOCK_DGRAM,0,sv))return 5;
 struct iovec si={request,sizeof(request)};struct msghdr sh={0};sh.msg_iov=&si;sh.msg_iovlen=1;
 if(sendmsg(sv[0],&sh,0)!=56)return 6;
 struct iovec iv={received,sizeof(received)};struct msghdr mh={0};mh.msg_iov=&iv;mh.msg_iovlen=1;
 if(recvmsg(sv[1],&mh,0)!=56||memcmp(request,received,56))return 7;
 if(send(sv[0],request,sizeof(request),0)!=56)return 8;
 struct mmsghdr mm={0};mm.msg_hdr=mh;
 if(recvmmsg(sv[1],&mm,1,0,0)!=1||mm.msg_len!=56||memcmp(request,received,56))return 9;
 struct mmsghdr sm={0};sm.msg_hdr=sh;
 if(sendmmsg(sv[0],&sm,1,0)!=1||sm.msg_len!=56||recvmsg(sv[1],&mh,0)!=56)return 12;
 if(write(sv[0],request,56)!=56||read(sv[1],received,56)!=56)return 11;
 close(sv[0]);close(sv[1]);
 char src[]="MEASURED_SEND_BYTES",dst[sizeof(src)]={0};
 struct iovec a={dst,sizeof(dst)},b={src,sizeof(src)};
 if(process_vm_readv(getpid(),&a,1,&b,1,0)!=sizeof(src)||memcmp(src,dst,sizeof(src)))return 2;
 memset(dst,0,sizeof(dst));
 if(process_vm_writev(getpid(),&b,1,&a,1,0)!=sizeof(src)||memcmp(src,dst,sizeof(src)))return 3;
 raise(SIGRTMIN+1);raise(SIGTRAP);__asm__("int3");
 if(rt!=1||trap!=2)return 4;
 puts("COUNTS_OK");fflush(stdout);
 while(access(argv[2],F_OK))usleep(1000);
 if(argc>3)raise(SIGSEGV);
 return 0;
}'''
class SendObserver(unittest.TestCase):
 def test_arm_excludes_receive_only(self):
  import json
  with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
   p=Path(tmp)/'sample.json';p.write_text(json.dumps({'outgoing_header':None}))
   self.assertIsNone(pending_registration(tmp))
   p.write_text(json.dumps({'outgoing_header':{'id':1023}}))
   self.assertEqual(pending_registration(tmp),str(p))
 def test_real_copies_signals_fault_exit_detach_echild(self):
  ROOT.mkdir(parents=True,exist_ok=True)
  frozen=ROOT/('fixture-frozen-'+hashlib.sha256(FIXTURE.encode()).hexdigest());frozen.mkdir(exist_ok=True)
  if shutil.which('cc'):
   (frozen/'fixture.c').write_text(FIXTURE)
   subprocess.run(['cc','-pthread','-O0',str(frozen/'fixture.c'),'-o',str(frozen/'fixture')],check=True,capture_output=True)
   (frozen/'sha256').write_text(hashlib.sha256((frozen/'fixture').read_bytes()).hexdigest())
  self.assertEqual((frozen/'fixture.c').read_text(),FIXTURE)
  self.assertEqual(hashlib.sha256((frozen/'fixture').read_bytes()).hexdigest(),(frozen/'sha256').read_text())
  with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
   d=Path(tmp)
   for observed,detach,fault in [(False,False,True),(True,False,True),(True,True,True),(True,False,False)]:
    key=f'{observed}-{detach}-{fault}';gate=d/(key+'-go');end=d/(key+'-end')
    target=subprocess.Popen([str(frozen/'fixture'),str(gate),str(end)]+(['fault']if fault else []),stdout=subprocess.PIPE)
    cap=None
    try:
     self.assertEqual(target.stdout.readline(),b'READY\n')
     if observed:
      cap=Capture(target.pid,identity(target.pid)['birth'],d/key)
      self.assertEqual(len(tracers(target.pid)),4)
     gate.touch();self.assertEqual(target.stdout.readline(),b'COUNTS_OK\n')
     if detach:
      self.assertTrue(cap.close()['echild']);cap=None
      self.assertFalse(any(tracers(target.pid).values()))
     end.touch();target.wait(timeout=10)
     self.assertEqual(target.returncode,-signal.SIGSEGV if fault else 0)
     if cap:self.assertTrue(cap.close()['echild']);cap=None
     if observed:
      raw=(d/key/'copies.log').read_text()
      self.assertIn('read(',raw);self.assertIn('write(',raw);self.assertIn('sendto(',raw);self.assertIn('sendmsg(',raw);self.assertIn('sendmmsg(',raw);self.assertIn('recvmmsg(',raw);self.assertIn('recvmsg(',raw);self.assertIn('iov_len=56',raw);self.assertIn('process_vm_readv(',raw);self.assertIn('process_vm_writev(',raw)
      self.assertIn(''.join('\\x%02x'%c for c in b'MEASURED_SEND_BYTES'),raw)
      self.assertIn('SIGTRAP',raw)
     with self.assertRaises(ChildProcessError):os.waitpid(target.pid,os.WNOHANG)
    finally:
     if cap:cap.close()
     if target.poll()is None:target.kill()
     target.wait();target.stdout.close()


class ArmCancellation(unittest.TestCase):
 def test_can_cancel_before_capture_directory_exists(self):
  from observe_display_send import arm_cancelled
  import tempfile
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp)/'capture'
   self.assertFalse(arm_cancelled(p))
   p.with_suffix('.stop').touch()
   self.assertTrue(arm_cancelled(p))
   self.assertFalse(p.exists())
