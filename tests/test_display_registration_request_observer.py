import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from observe_display_registration_request import header, read_memory, sample
from run_display_owned_server import identity
from test_display_memory_warning_observer import FIXTURE as BASE_FIXTURE
FIXTURE=BASE_FIXTURE.replace('int main(int argc,char**argv){','static unsigned msg[6]={0x1513,24,123,456,0,789};\nint main(int argc,char**argv){printf("%p\\n",(void*)msg);fflush(stdout);')
ROOT=Path('/mnt/DATA/xsim-linux-cache/display-registration-request-20261028-r1')

class PassiveRequest(unittest.TestCase):
 def _reap_fixture(self, target):
  if target.poll() is None: target.kill()
  target.wait(timeout=10)
  if target.stdout is not None: target.stdout.close()

 def test_signal_counts_natural_fault_and_no_helper(self):
  ROOT.mkdir(exist_ok=True)
  with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
   d=Path(tmp);(d/'fixture.c').write_text(FIXTURE)
   if shutil.which('cc'):
    subprocess.run(['cc','-pthread',str(d/'fixture.c'),'-o',str(d/'fixture')],check=True,capture_output=True)
   else:
    frozen=ROOT/'fixture-frozen';self.assertEqual((frozen/'fixture.c').read_text(),FIXTURE)
    self.assertEqual(hashlib.sha256((frozen/'fixture').read_bytes()).hexdigest(),json.loads((frozen/'manifest.json').read_text())['sha256']);shutil.copy2(frozen/'fixture',d/'fixture')
   for observed in (False,True):
    for fault in (False,True):
     gate=d/f'gate-{observed}-{fault}';leaf=d/'memory_warning_simulation';leaf.touch()
     target=subprocess.Popen([str(d/'fixture'),str(gate),str(leaf)]+(['fault'] if fault else []),stdout=subprocess.PIPE)
     self.addCleanup(self._reap_fixture,target)
     address=int(target.stdout.readline(),16)
     if observed:
      row=sample(target.pid,identity(target.pid)['birth'],address,24)
      self.assertEqual(row['header'],dict(bits=0x1513,size=24,remote=123,local=456,voucher=0,id=789))
      self.assertNotIn(identity(target.pid)['state'],('T','t','Z','X'))
      with self.assertRaises(ValueError):sample(target.pid,'wrong-birth',address,24)
     gate.touch();stdout,_=target.communicate(timeout=10)
     self.assertEqual(stdout,b'COUNTS_OK\n');self.assertEqual(target.returncode,-signal.SIGILL if fault else 0)
     with self.assertRaises(ChildProcessError):os.waitpid(target.pid,os.WNOHANG)
 def test_memory_bounds(self):
  for size in (0,65537):
   with self.assertRaises(ValueError):read_memory(os.getpid(),1,size)
