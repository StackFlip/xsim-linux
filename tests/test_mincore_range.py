import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock
from tools.build_mincore_provider import replacement, OLD
ROOT=pathlib.Path(__file__).resolve().parents[1]
class MincoreRangeTests(unittest.TestCase):
 def test_actual_assembly(self):
  # Link the very same assembly against an argument-recording syscall backend.
  c=r'''
#include <assert.h>
#include <stdint.h>
extern long _xsim_mincore_range(void *, unsigned long, unsigned char *);
static int calls; static void *address; static unsigned long length; static int result;
long _linux_syscall(void *p,unsigned long n,unsigned char *v,long a,long b,long c,long nr){assert(nr==27);assert(!a&&!b&&!c);calls++;address=p;length=n;if(!result)v[0]=1;return result;}
int _errno_linux_to_bsd(int x){return x;}
int main(void){unsigned char v[4]={0xa5,0xa5,0xa5,0xa5};
assert(_xsim_mincore_range((void*)0x1234,8,v)==0);assert(address==(void*)0x1000&&length==0x23c&&v[0]==1&&v[1]==0xa5);
assert(_xsim_mincore_range((void*)0x1ffc,8,v)==0);assert(length==4100);
assert(_xsim_mincore_range((void*)0x2000,8,v)==0);assert(length==8);
int n=calls;assert(_xsim_mincore_range((void*)(uintptr_t)-4,8,v)==-22);assert(calls==n);
assert(_xsim_mincore_range((void*)0x1234,0,v)==0);assert(calls==n);
result=-12;assert(_xsim_mincore_range((void*)0x2000,8,v)==-12);
return 0;}
'''
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d);(p/'t.c').write_text(c)
   subprocess.run(['cc',str(p/'t.c'),str(ROOT/'native/mincore_range.S'),'-o',str(p/'t')],check=True,capture_output=True)
   subprocess.run([str(p/'t')],check=True)
 def test_region_size(self):
  self.assertEqual(len(replacement()),len(OLD))
 def test_probe_compiles(self):
  with tempfile.TemporaryDirectory() as d:
   subprocess.run(['clang-19','--target=x86_64-apple-macos11','-ffreestanding','-Wall','-Wextra','-Werror','-c',str(ROOT/'tools/mincore_probe.c'),'-o',d+'/p.o'],check=True,capture_output=True)
 def test_runner_cli(self):
  subprocess.run(['python3','-m','tools.run_mincore_probe','--help'],cwd=ROOT,check=True,capture_output=True)

 def test_gate_retries_then_checks_disk(self):
  from tools.run_mincore_probe import wait_gate
  with tempfile.TemporaryDirectory() as d, \
       mock.patch('tools.run_mincore_probe.subprocess.check_output', return_value='') as ps, \
       mock.patch('tools.run_mincore_probe.os.getloadavg', return_value=(1, 1, 1)), \
       mock.patch('tools.run_mincore_probe.gate', side_effect=[RuntimeError('busy'), None]), \
       mock.patch('tools.run_mincore_probe.time.sleep') as sleep, \
       mock.patch('tools.run_mincore_probe.record') as record:
   wait_gate(pathlib.Path(d))
   self.assertEqual(ps.call_count, 2)
   sleep.assert_called_once_with(30)
   record.return_value.check_returncode.assert_called_once()
 def test_gate_timeout_never_launches(self):
  from tools.run_mincore_probe import wait_gate
  with tempfile.TemporaryDirectory() as d, \
       mock.patch('tools.run_mincore_probe.subprocess.check_output', return_value=''), \
       mock.patch('tools.run_mincore_probe.os.getloadavg', return_value=(7, 7, 7)), \
       mock.patch('tools.run_mincore_probe.record') as record:
   with self.assertRaisesRegex(RuntimeError, 'timed out'):
    wait_gate(pathlib.Path(d), seconds=0)
   record.assert_not_called()
